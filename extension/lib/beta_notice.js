/**
 * Dismissible beta notice: the banner can be hidden for good, the "Beta" badge always stays.
 *
 * The banner starts hidden in the HTML and is shown here unless the user dismissed it before,
 * so there's no flash on pages where it was dismissed. The choice lives in local extension
 * storage (STORAGE_KEYS.betaNoticeDismissed) and applies to every WorthJob page.
 */
import { STORAGE_KEYS } from './config.js';

/**
 * Show the page's beta banner unless dismissed, and wire its dismiss button.
 * @param {Document} doc Page document.
 * @param {{ get(key: string): Promise<unknown>, set(key: string, value: unknown): Promise<void> }} storage
 * @returns {Promise<boolean>} Whether the banner is visible.
 */
export async function initBetaNotice(doc, storage) {
  const banner = doc.querySelector('.beta-banner');
  if (!banner) return false;
  if (await storage.get(STORAGE_KEYS.betaNoticeDismissed)) {
    banner.hidden = true;
    return false;
  }
  banner.hidden = false;
  banner.querySelector('.beta-dismiss')?.addEventListener('click', async () => {
    banner.hidden = true;
    await storage.set(STORAGE_KEYS.betaNoticeDismissed, true);
  });
  return true;
}
