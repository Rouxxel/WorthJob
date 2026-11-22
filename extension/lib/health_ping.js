/**
 * Silent backend health check: clicking the header logo or name sends GET /health with no
 * visual feedback (useful to wake a sleeping host such as Render's free tier before analysing).
 * Throttled so repeated clicks don't flood the API. Pure, no chrome.* at import time.
 */

export const PING_MIN_INTERVAL_MS = 5000;
export const PING_TARGETS = '.header-logo, .header-text';

/**
 * @param {{ getBaseUrl: () => Promise<string>, fetchImpl?: typeof fetch, now?: () => number, minIntervalMs?: number }} options
 * @returns {() => Promise<boolean>} Resolves true when a request was sent, false when throttled.
 */
export function createSilentHealthPing({ getBaseUrl, fetchImpl = (...args) => fetch(...args), now = () => Date.now(), minIntervalMs = PING_MIN_INTERVAL_MS }) {
  let last = -Infinity;
  return async function ping() {
    if (now() - last < minIntervalMs) return false;
    last = now();
    try {
      const base = await getBaseUrl();
      await fetchImpl(`${base}/health`, { method: 'GET', cache: 'no-store', credentials: 'omit', keepalive: true });
    } catch {
      // Silent by design: no UI, no error surface
    }
    return true;
  };
}

/** Attach the ping to the header logo and name/slogan of a page. */
export function attachSilentHealthPing(doc, ping) {
  for (const el of doc.querySelectorAll(PING_TARGETS)) {
    el.addEventListener('click', () => {
      void ping();
    });
  }
}
