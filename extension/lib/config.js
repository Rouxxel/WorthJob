/**
 * WorthJob extension configuration.
 *
 * The backend base URL defaults to the local API. For development it can be
 * overridden at runtime (no rebuild) by setting `backendBaseUrl` in
 * chrome.storage.local from the side panel DevTools console:
 *
 *   chrome.storage.local.set({ backendBaseUrl: 'http://127.0.0.1:8000' })
 *
 * Release builds rewrite DEFAULT_BACKEND_BASE_URL via `npm run package -- --backend <url>`.
 * The extension never holds Supabase, Gemini or Tavily credentials.
 */

/** Default backend origin (rewritten by scripts/package.mjs for other environments). */
export const DEFAULT_BACKEND_BASE_URL = 'http://localhost:8000';

/** Keys used in chrome.storage.local (documented in documentation/EXTENSION.md). */
export const STORAGE_KEYS = Object.freeze({
  backendBaseUrl: 'backendBaseUrl',
  authToken: 'authToken',
  authExpiresAt: 'authExpiresAt',
  authUser: 'authUser',
  currentInvestigationId: 'currentInvestigationId',
  betaNoticeDismissed: 'betaNoticeDismissed',
});

/** Storage keys left behind by earlier builds that are removed on install/update. */
export const LEGACY_STORAGE_KEYS = Object.freeze(['clickCount']);

/**
 * Normalize a base URL: trims whitespace, requires http(s), drops path/query and trailing slash.
 * @param {unknown} value Candidate URL.
 * @returns {string} The normalized origin, or '' when the value is not a valid http(s) URL.
 */
export function normalizeBaseUrl(value) {
  if (typeof value !== 'string' || value.trim() === '') return '';
  let url;
  try {
    url = new URL(value.trim());
  } catch {
    return '';
  }
  if (url.protocol !== 'http:' && url.protocol !== 'https:') return '';
  if (url.username || url.password) return '';
  return url.origin;
}

/**
 * Resolve the backend base URL: a valid storage override wins, otherwise the default.
 * @param {{ get(key: string): Promise<unknown> }} storage Storage adapter (see lib/storage.js).
 * @returns {Promise<string>} Base URL without trailing slash.
 */
export async function getBackendBaseUrl(storage) {
  const override = normalizeBaseUrl(await storage.get(STORAGE_KEYS.backendBaseUrl));
  return override || DEFAULT_BACKEND_BASE_URL;
}
