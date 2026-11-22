// WorthJob service worker (ES module).
import { isManualOnlyUrl, extractJobPageContent, MAX_CAPTURE_CHARS } from './lib/page_capture.js';

const MENU_ID = 'worthjob-analyze-page';
const PENDING_KEY = 'pendingPageCapture';

// Open the side panel when the user clicks the extension icon.
chrome.sidePanel
  .setPanelBehavior({ openPanelOnActionClick: true })
  .catch(function (err) {
    console.error('sidePanel.setPanelBehavior:', err);
  });

// Clean up storage keys left by earlier builds (kept in sync with lib/config.js LEGACY_STORAGE_KEYS).
chrome.runtime.onInstalled.addListener(function (details) {
  chrome.storage.local.remove(['clickCount']).catch(function (err) {
    console.error('storage cleanup:', err);
  });
  if (details && details.reason === 'install') recordInstall();
  registerContextMenu();
});

// (Re)create the right-click entry whenever the service worker starts, not only on install:
// Chrome can restart the worker or keep menus from an older build, which hid the entry.
function registerContextMenu() {
  chrome.contextMenus.removeAll(() => {
    chrome.contextMenus.create(
      { id: MENU_ID, title: 'Analyze this job with WorthJob', contexts: ['page', 'selection', 'link'] },
      () => void chrome.runtime.lastError,
    );
  });
}
registerContextMenu();
chrome.runtime.onStartup.addListener(registerContextMenu);

// Right-click "Analyze this job with WorthJob": the click grants activeTab for this tab only.
// Open the side panel first (it must happen within the user gesture), then read the page and
// hand the capture to the side panel, which starts the analysis.
chrome.contextMenus.onClicked.addListener((info, tab) => {
  if (info.menuItemId !== MENU_ID || !tab || tab.id === undefined) return;
  chrome.sidePanel.open({ tabId: tab.id }).catch((err) => console.warn('sidePanel.open:', err && err.message));
  capturePage(tab);
});

async function capturePage(tab) {
  let pending;
  if (tab.url && isManualOnlyUrl(tab.url)) {
    pending = { error: "This site's terms don't allow extensions to read its pages. Copy the job description and paste it instead." };
  } else {
    try {
      const [result] = await chrome.scripting.executeScript({ target: { tabId: tab.id }, func: extractJobPageContent });
      const page = result && result.result;
      pending = page && /^https?:/i.test(page.url || '') && !isManualOnlyUrl(page.url)
        ? { url: page.url, title: page.title, text: String(page.text || '').slice(0, MAX_CAPTURE_CHARS) }
        : { error: "This page can't be analysed. Open the job advertisement and try again." };
    } catch (err) {
      pending = { error: "WorthJob couldn't read this page. Open the job advertisement and try again." };
    }
  }
  await chrome.storage.local.set({ [PENDING_KEY]: { ...pending, at: Date.now() } });
}

// Anonymous install event (PRD 18): a random id, no personal data; best effort only.
async function recordInstall() {
  try {
    const stored = await chrome.storage.local.get(['installId', 'backendBaseUrl']);
    const installId = stored.installId || crypto.randomUUID();
    await chrome.storage.local.set({ installId });
    const base = stored.backendBaseUrl || 'http://localhost:8000';
    await fetch(`${base}/analytics/events`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'omit',
      body: JSON.stringify({
        event_name: 'extension_installed',
        anonymous_install_id: installId,
        properties: { version: chrome.runtime.getManifest().version },
      }),
    });
  } catch (err) {
    console.warn('install event not sent:', err && err.message);
  }
}
