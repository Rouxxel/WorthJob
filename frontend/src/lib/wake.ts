/**
 * Silent wake-up ping for the WorthJob API.
 *
 * The API runs on a free hosting tier that sleeps when idle and takes up to a minute to wake.
 * When someone starts installing the extension, a background `GET /health` gets the server
 * starting, so it's awake by the time they sign up. The request uses `no-cors` (the reply isn't
 * read, so the API's CORS rules don't need to allow this site), sends no cookies or credentials,
 * and any failure is ignored. Nothing is shown to the visitor.
 */

export const API_BASE_URL: string = (import.meta.env.VITE_API_BASE_URL ?? 'https://worthjob.onrender.com').replace(/\/+$/, '');

export function wakeBackend(fetchImpl: typeof fetch = (...args) => fetch(...args)): void {
  if (!API_BASE_URL) return;
  try {
    void fetchImpl(`${API_BASE_URL}/health`, {
      method: 'GET',
      mode: 'no-cors',
      cache: 'no-store',
      credentials: 'omit',
      keepalive: true,
    }).catch(() => undefined);
  } catch {
    // Silent by design
  }
}
