/**
 * "Add to Chrome" behaviour.
 *
 * Chrome no longer lets websites install extensions directly (inline install was removed in
 * 2018, and off-store .crx files are blocked on Windows/macOS). So:
 *   - once the Chrome Web Store listing is approved, set VITE_CHROME_WEB_STORE_URL and the
 *     button opens the listing (one-click "Add to Chrome" there);
 *   - until then, the button downloads the zip and shows the "Load unpacked" steps;
 *   - non-Chromium browsers are sent to the Chrome download page;
 *   - phones and tablets are told it's a desktop extension.
 */

export const CHROME_WEB_STORE_URL: string = import.meta.env.VITE_CHROME_WEB_STORE_URL ?? '';
export const DOWNLOAD_URL = '/downloads/worthjob-extension.zip';
export const GET_CHROME_URL = 'https://www.google.com/chrome/';

export type BrowserKind = 'chromium' | 'other' | 'mobile';

interface UADataBrand {
  brand: string;
}
interface NavigatorWithUAData extends Navigator {
  userAgentData?: { brands?: UADataBrand[]; mobile?: boolean };
}

/** Classify the visitor's browser (Chrome, Edge, Brave, Opera, Vivaldi count as Chromium). */
export function detectBrowser(nav: Navigator = navigator): BrowserKind {
  const data = (nav as NavigatorWithUAData).userAgentData;
  const ua = nav.userAgent || '';
  const mobile = data?.mobile ?? /Android|iPhone|iPad|iPod|Mobile/i.test(ua);
  if (mobile) return 'mobile';
  if (data?.brands?.some((b) => /Chromium|Google Chrome/i.test(b.brand))) return 'chromium';
  // Firefox can't install Chrome extensions; Safari has no "Chrome/" token in its user agent
  if (/Firefox|FxiOS/i.test(ua)) return 'other';
  return /Chrome\/\d+/i.test(ua) ? 'chromium' : 'other';
}

export type InstallAction =
  | { kind: 'store'; url: string }
  | { kind: 'download'; url: string }
  | { kind: 'get-chrome'; url: string }
  | { kind: 'desktop-only' };

/** What clicking "Add to Chrome" should do for this visitor. */
export function installAction(browser: BrowserKind, storeUrl: string = CHROME_WEB_STORE_URL): InstallAction {
  if (browser === 'mobile') return { kind: 'desktop-only' };
  if (browser === 'other') return { kind: 'get-chrome', url: GET_CHROME_URL };
  if (storeUrl) return { kind: 'store', url: storeUrl };
  return { kind: 'download', url: DOWNLOAD_URL };
}
