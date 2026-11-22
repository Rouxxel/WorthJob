// WorthJob service worker.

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
});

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
