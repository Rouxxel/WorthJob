/**
 * Client-side check for pasted job URLs. The backend performs the
 * authoritative validation and normalization (and, from Phase 3, SSRF checks).
 */

/**
 * @param {string} value Pasted text.
 * @returns {{ ok: true, url: string } | { ok: false, message: string }}
 */
export function checkJobUrl(value) {
  const text = (value || '').trim();
  if (!text) return { ok: false, message: 'Paste the link to a job advertisement.' };
  let url;
  try {
    url = new URL(text);
  } catch {
    return { ok: false, message: 'This doesn\u2019t look like a web address (it should start with https://).' };
  }
  if (url.protocol !== 'http:' && url.protocol !== 'https:') {
    return { ok: false, message: 'Only http:// and https:// job links are supported.' };
  }
  if (url.username || url.password) {
    return { ok: false, message: 'Links containing a username or password are not supported.' };
  }
  return { ok: true, url: text };
}
