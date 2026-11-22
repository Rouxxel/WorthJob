// WorthJob service worker.

// Open the side panel when the user clicks the extension icon.
chrome.sidePanel
  .setPanelBehavior({ openPanelOnActionClick: true })
  .catch(function (err) {
    console.error('sidePanel.setPanelBehavior:', err);
  });

// Clean up storage keys left by earlier builds (kept in sync with lib/config.js LEGACY_STORAGE_KEYS).
chrome.runtime.onInstalled.addListener(function () {
  chrome.storage.local.remove(['clickCount']).catch(function (err) {
    console.error('storage cleanup:', err);
  });
});
