/**
 * WorthJob report page (opened in a tab as report.html?id=<investigation id>).
 * Loads GET /reports/{id} with the stored token and renders it safely.
 */

import { createApiClient } from './lib/api.js';
import { createAuth } from './lib/auth.js';
import { getBackendBaseUrl } from './lib/config.js';
import { el, renderReport } from './lib/render.js';
import { createStorage } from './lib/storage.js';

const storage = createStorage();
let auth;
const api = createApiClient({
  getBaseUrl: () => getBackendBaseUrl(storage),
  getToken: () => auth.getToken(),
  onUnauthorized: () => auth.logout(),
});
auth = createAuth({ api, storage });

const container = document.getElementById('report');
const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function showMessage(text) {
  container.replaceChildren(el(document, 'p', { className: 'status error', text }));
}

async function load() {
  const id = new URLSearchParams(window.location.search).get('id') || '';
  if (!UUID_RE.test(id)) return showMessage('This report link is not valid.');
  if (!(await auth.getToken())) return showMessage('Please sign in from the WorthJob side panel, then open the report again.');
  try {
    const report = await api.get(`/reports/${id}`);
    renderReport(document, container, report);
    document.title = `WorthJob: ${report.job?.title || report.job?.domain || 'report'}`;
  } catch (error) {
    showMessage(error.message || 'Could not load this report.');
  }
}

load();
