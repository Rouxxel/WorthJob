/**
 * WorthJob side panel.
 *
 * Phase 0: shows the product shell and a connection diagnostic that calls
 * GET /health. Sign-in, URL analysis and reports are added in later phases.
 * All text from the server is rendered with textContent (never innerHTML).
 */

import { createApiClient } from './lib/api.js';
import { getBackendBaseUrl } from './lib/config.js';
import { createStorage } from './lib/storage.js';

const storage = createStorage();
const api = createApiClient({ getBaseUrl: () => getBackendBaseUrl(storage) });

const els = {
  backendUrl: document.getElementById('backendUrl'),
  checkBtn: document.getElementById('checkBtn'),
  checkStatus: document.getElementById('checkStatus'),
};

function setStatus(text, kind) {
  els.checkStatus.textContent = text;
  els.checkStatus.className = 'status' + (kind ? ' ' + kind : '');
}

async function checkConnection() {
  els.checkBtn.disabled = true;
  setStatus('Checking…');
  try {
    const health = await api.get('/health');
    const db = health.db === 'ok' ? 'database ok' : `database ${health.db}`;
    setStatus(`Connected · ${db} · v${health.version}`, health.status === 'ok' ? 'success' : 'error');
  } catch (error) {
    setStatus(error.message || 'Request failed', 'error');
  } finally {
    els.checkBtn.disabled = false;
  }
}

getBackendBaseUrl(storage).then((url) => {
  els.backendUrl.textContent = url;
});
els.checkBtn.addEventListener('click', checkConnection);
