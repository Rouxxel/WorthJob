/**
 * WorthJob API client used by every extension page.
 *
 * - Resolves the backend base URL per request (storage override or default).
 * - Attaches `Authorization: Bearer <token>` when a token is available (Phase 1).
 * - Applies a timeout and maps every failure to an ApiError with a stable code,
 *   mirroring the backend's `{ error_code, message }` error shape.
 */

/** Default request timeout in milliseconds. */
export const DEFAULT_TIMEOUT_MS = 15000;

/** Error raised for any failed API call. */
export class ApiError extends Error {
  /**
   * @param {number} status HTTP status (0 when the request never reached the server).
   * @param {string} code Stable error code (backend `error_code`, or TIMEOUT / NETWORK_ERROR / INVALID_RESPONSE).
   * @param {string} message Safe, user-facing message.
   */
  constructor(status, code, message) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
}

const FALLBACK_MESSAGES = {
  TIMEOUT: 'WorthJob is taking longer than usual to respond. Please try again in a minute.',
  NETWORK_ERROR: 'We can\u2019t reach WorthJob right now. Check your internet connection and try again.',
  INVALID_RESPONSE: 'Something went wrong on our side. Please try again in a few minutes.',
};

/**
 * Create an API client.
 * @param {object} options
 * @param {() => Promise<string>} options.getBaseUrl Resolves the backend base URL.
 * @param {() => Promise<string | null | undefined>} [options.getToken] Resolves the auth token.
 * @param {typeof fetch} [options.fetchImpl] fetch implementation (injectable for tests).
 * @param {number} [options.timeoutMs] Request timeout.
 * @param {() => void} [options.onUnauthorized] Called on HTTP 401 (for example to log out).
 */
export function createApiClient({
  getBaseUrl,
  getToken = async () => null,
  fetchImpl = (...args) => globalThis.fetch(...args),
  timeoutMs = DEFAULT_TIMEOUT_MS,
  onUnauthorized = () => {},
}) {
  /**
   * Perform a request and return the parsed JSON body (null for 204 / empty bodies).
   * @param {string} method HTTP method.
   * @param {string} path Path starting with '/'.
   * @param {{ body?: unknown }} [options]
   */
  async function request(method, path, { body, timeout = timeoutMs } = {}) {
    const baseUrl = await getBaseUrl();
    const token = await getToken();
    const headers = { Accept: 'application/json' };
    const isForm = typeof FormData !== 'undefined' && body instanceof FormData;
    // FormData sets its own multipart boundary; JSON bodies are serialized here
    if (body !== undefined && !isForm) headers['Content-Type'] = 'application/json';
    if (token) headers.Authorization = `Bearer ${token}`;

    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeout);
    let response;
    try {
      response = await fetchImpl(`${baseUrl}${path}`, {
        method,
        headers,
        body: body === undefined || isForm ? body : JSON.stringify(body),
        signal: controller.signal,
        credentials: 'omit',
      });
    } catch (error) {
      const code = error && error.name === 'AbortError' ? 'TIMEOUT' : 'NETWORK_ERROR';
      throw new ApiError(0, code, FALLBACK_MESSAGES[code]);
    } finally {
      clearTimeout(timer);
    }

    const text = await response.text();
    let data = null;
    if (text) {
      try {
        data = JSON.parse(text);
      } catch {
        if (response.ok) throw new ApiError(response.status, 'INVALID_RESPONSE', FALLBACK_MESSAGES.INVALID_RESPONSE);
      }
    }

    if (!response.ok) {
      if (response.status === 401) onUnauthorized();
      const code = (data && typeof data.error_code === 'string' && data.error_code) || `HTTP_${response.status}`;
      const message =
        (data && typeof data.message === 'string' && data.message) || `Request failed (HTTP ${response.status}).`;
      throw new ApiError(response.status, code, message);
    }
    return data;
  }

  return {
    request,
    get: (path) => request('GET', path),
    post: (path, body) => request('POST', path, { body }),
    put: (path, body) => request('PUT', path, { body }),
    delete: (path) => request('DELETE', path),
    /** Multipart upload (for example the CV); allows up to 60 s. */
    upload: (path, formData) => request('POST', path, { body: formData, timeout: 60000 }),
  };
}
