/**
 * Developer mode (admins only, Settings): switch the backend the extension talks to.
 *
 * The extension can only reach hosts listed in its manifest `host_permissions`
 * (the deployed API plus localhost / 127.0.0.1:8000 in release builds), so custom URLs
 * are validated against that list. Pure helpers, no chrome.* at import time.
 */

import { DEFAULT_BACKEND_BASE_URL, normalizeBaseUrl } from './config.js';

export const LOCAL_BACKEND_URL = 'http://localhost:8000';

/** The selectable backends. */
export function backendPresets(defaultUrl = DEFAULT_BACKEND_BASE_URL) {
  const presets = [{ id: 'deployed', label: 'Deployed', url: defaultUrl }];
  if (defaultUrl !== LOCAL_BACKEND_URL) presets.push({ id: 'local', label: 'Local (this computer)', url: LOCAL_BACKEND_URL });
  return presets;
}

/** Which preset (or "custom") an active URL corresponds to. */
export function presetFor(url, defaultUrl = DEFAULT_BACKEND_BASE_URL) {
  return backendPresets(defaultUrl).find((p) => p.url === url)?.id || 'custom';
}

/** True when the URL's origin is covered by one of the manifest host permissions. */
export function isPermittedBackend(url, hostPermissions = []) {
  const normalized = normalizeBaseUrl(url);
  if (!normalized) return false;
  return hostPermissions.some((pattern) => {
    const base = String(pattern).replace(/\/\*$/, '');
    return normalized === base || normalized.startsWith(`${base}/`);
  });
}

/**
 * Validate a backend URL chosen in Developer mode.
 * @returns {{ ok: true, url: string } | { ok: false, message: string }}
 */
export function validateBackendChoice(url, hostPermissions = []) {
  const normalized = normalizeBaseUrl(url);
  if (!normalized) return { ok: false, message: 'Enter a full address such as http://localhost:8000 (https for anything that isn’t local).' };
  if (!isPermittedBackend(normalized, hostPermissions)) {
    const allowed = hostPermissions.map((p) => String(p).replace(/\/\*$/, '')).join(', ');
    return { ok: false, message: `This build can only reach: ${allowed}. Rebuild the extension to add another host.` };
  }
  return { ok: true, url: normalized };
}
