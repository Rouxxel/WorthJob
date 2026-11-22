/**
 * Sign-in state for the extension (ADR-005).
 *
 * The access token, its expiry and a cached copy of the user are kept in
 * chrome.storage.local (never chrome.storage.sync). Expired tokens are
 * treated as signed out and removed.
 */

import { STORAGE_KEYS } from './config.js';

/** Treat tokens expiring within this window as already expired (ms). */
export const EXPIRY_MARGIN_MS = 30 * 1000;

const AUTH_KEYS = [
  STORAGE_KEYS.authToken,
  STORAGE_KEYS.authExpiresAt,
  STORAGE_KEYS.authUser,
  STORAGE_KEYS.currentInvestigationId,
];

/**
 * Create the auth helper.
 * @param {object} options
 * @param {{ post(path: string, body: unknown): Promise<any>, get(path: string): Promise<any> }} options.api API client (lib/api.js).
 * @param {{ get(key: string): Promise<unknown>, set(key: string, value: unknown): Promise<void>, remove(keys: string|string[]): Promise<void> }} options.storage Storage adapter (lib/storage.js).
 * @param {() => number} [options.now] Clock in ms (injectable for tests).
 */
export function createAuth({ api, storage, now = () => Date.now() }) {
  async function save(response) {
    await storage.set(STORAGE_KEYS.authToken, response.access_token);
    await storage.set(STORAGE_KEYS.authExpiresAt, now() + response.expires_in * 1000);
    await storage.set(STORAGE_KEYS.authUser, response.user);
    return response.user;
  }

  /** Remove every auth key (sign out locally). */
  async function logout() {
    await storage.remove(AUTH_KEYS);
  }

  /** @returns {Promise<string | null>} A valid token, or null when signed out or expired. */
  async function getToken() {
    const token = await storage.get(STORAGE_KEYS.authToken);
    const expiresAt = Number(await storage.get(STORAGE_KEYS.authExpiresAt));
    if (!token) return null;
    if (!Number.isFinite(expiresAt) || expiresAt - EXPIRY_MARGIN_MS <= now()) {
      await logout();
      return null;
    }
    return token;
  }

  return {
    getToken,
    logout,

    /** @returns {Promise<object | null>} The cached user when a valid token exists. */
    async getUser() {
      return (await getToken()) ? (await storage.get(STORAGE_KEYS.authUser)) || null : null;
    },

    /** Sign in and store the session. */
    async login({ email, password }) {
      return save(await api.post('/auth/login', { email: email.trim(), password }));
    },

    /** Create an account (auto sign-in) and store the session. */
    async register({ email, password, displayName }) {
      const body = { email: email.trim(), password };
      if (displayName && displayName.trim()) body.display_name = displayName.trim();
      return save(await api.post('/auth/register', body));
    },

    /** Refresh the cached user from GET /users/me (401 is handled by the API client). */
    async refreshUser() {
      const user = await api.get('/users/me');
      await storage.set(STORAGE_KEYS.authUser, user);
      return user;
    },
  };
}
