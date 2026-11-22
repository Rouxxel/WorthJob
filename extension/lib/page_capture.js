/**
 * "Analyze this page" (GAPS G-120): read the job ad from the tab the user already has open.
 *
 * Many job boards (InfoJobs, StepStone, …) block server-side readers with JavaScript checks.
 * The user's own browser has already passed them, so the extension reads the visible text of
 * that one tab, only when the user asks (toolbar icon, side-panel button or right-click menu),
 * using `activeTab` + `scripting`. Nothing is read in the background, there are no content
 * scripts, and no access to other sites.
 *
 * No chrome.* calls at import time (unit-tested with tests/mocks/chrome.js).
 */

/** Sites whose terms forbid extensions reading their pages (mirrors backend retrieval.manual_only_domains). */
export const MANUAL_ONLY_DOMAINS = ['linkedin.com'];
/** Backend limit for job_description (config manual_description_max_chars). */
export const MAX_CAPTURE_CHARS = 30000;
export const MIN_CAPTURE_CHARS = 200;

/** True when the URL's site doesn't allow page capture (the user must paste instead). */
export function isManualOnlyUrl(url, domains = MANUAL_ONLY_DOMAINS) {
  let host = '';
  try {
    host = new URL(url).hostname.toLowerCase();
  } catch {
    return false;
  }
  return domains.some((d) => host === d || host.endsWith(`.${d}`));
}

/**
 * Runs INSIDE the job page (injected with chrome.scripting.executeScript). It must be
 * self-contained: no imports, no closures. It only reads text; it never changes the page.
 * Structured JobPosting data (JSON-LD) comes first, then the main visible text.
 */
export function extractJobPageContent() {
  const parts = [];
  const strip = (html) => String(html || '').replace(/<[^>]*>/g, ' ').replace(/&nbsp;/g, ' ').replace(/\s+/g, ' ').trim();
  for (const node of document.querySelectorAll('script[type="application/ld+json"]')) {
    let data;
    try {
      data = JSON.parse(node.textContent || '');
    } catch {
      continue;
    }
    const items = [].concat(data, (data && data['@graph']) || []);
    for (const item of items) {
      if (!item || !String(item['@type'] || '').includes('JobPosting')) continue;
      const org = item.hiringOrganization && (item.hiringOrganization.name || item.hiringOrganization);
      const place = item.jobLocation && [].concat(item.jobLocation)[0];
      const address = place && place.address;
      parts.push(
        [
          item.title,
          typeof org === 'string' ? org : '',
          address && [address.addressLocality, address.addressCountry && (address.addressCountry.name || address.addressCountry)].filter(Boolean).join(', '),
          item.employmentType ? `Employment type: ${[].concat(item.employmentType).join(', ')}` : '',
          item.datePosted ? `Posted: ${item.datePosted}` : '',
          item.validThrough ? `Closes: ${item.validThrough}` : '',
          strip(item.description),
        ]
          .filter(Boolean)
          .join('\n'),
      );
    }
  }
  // A full structured description is the ad itself: send only that (no menus, banners or
  // "related jobs"), which keeps the LLM input small. Otherwise use the main visible text.
  const structured = parts.join('\n\n');
  if (structured.length >= 400) return { url: location.href, title: document.title || '', text: structured.slice(0, 30000) };
  const main = document.querySelector('main, article, [role="main"]') || document.body;
  const visible = ((main && main.innerText) || '').replace(/\n{3,}/g, '\n\n').trim();
  if (visible) parts.push(visible);
  return { url: location.href, title: document.title || '', text: parts.join('\n\n').slice(0, 30000) };
}

/**
 * Capture the active tab's job ad.
 *
 * @param {typeof chrome} chromeApi
 * @returns {Promise<{ ok: true, url: string, title: string, text: string } | { ok: false, code: string, message: string }>}
 */
export async function captureActiveTab(chromeApi) {
  const [tab] = await chromeApi.tabs.query({ active: true, lastFocusedWindow: true });
  if (!tab || tab.id === undefined) return fail('NO_TAB', 'Open the job advertisement in a tab first.');
  if (tab.url && !/^https?:/i.test(tab.url)) return fail('NOT_A_WEB_PAGE', 'Open the job advertisement (a web page) in this tab first.');
  if (tab.url && isManualOnlyUrl(tab.url)) return manualOnly();
  let result;
  try {
    [result] = await chromeApi.scripting.executeScript({ target: { tabId: tab.id }, func: extractJobPageContent });
  } catch {
    return fail(
      'NO_ACCESS',
      'WorthJob can only read a page you open it on. On the job ad, click the WorthJob toolbar icon (or right-click the page → "Analyze this job with WorthJob"), then try again.',
    );
  }
  const page = result && result.result;
  if (!page || !/^https?:/i.test(page.url || '')) return fail('NOT_A_WEB_PAGE', 'Open the job advertisement (a web page) in this tab first.');
  if (isManualOnlyUrl(page.url)) return manualOnly();
  const text = String(page.text || '').slice(0, MAX_CAPTURE_CHARS);
  if (text.length < MIN_CAPTURE_CHARS) {
    return fail('TOO_LITTLE_TEXT', "This page doesn't show enough job text yet. Open the full advertisement (not a search results list) and try again.");
  }
  return { ok: true, url: page.url, title: String(page.title || ''), text };
}

function fail(code, message) {
  return { ok: false, code, message };
}

function manualOnly() {
  return fail('MANUAL_ONLY', "This site's terms don't allow extensions to read its pages. Copy the job description and paste it instead.");
}
