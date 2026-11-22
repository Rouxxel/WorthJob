/**
 * WorthJob report page (opened in a tab as report.html?id=<investigation id>).
 * Loads GET /reports/{id} with the stored token and renders it safely.
 */

import { createApiClient } from './lib/api.js';
import { createAuth } from './lib/auth.js';
import { getBackendBaseUrl } from './lib/config.js';
import { el, renderReport } from './lib/render.js';
import { createStorage } from './lib/storage.js';
import { friendlyMessage, setAdminMode } from './lib/errors.js';
import { trackEvent } from './lib/analytics.js';

const storage = createStorage();
let auth;
const api = createApiClient({
  getBaseUrl: () => getBackendBaseUrl(storage),
  getToken: () => auth.getToken(),
  onUnauthorized: () => auth.logout(),
});
auth = createAuth({ api, storage });
auth.getUser().then((user) => setAdminMode(user?.is_admin)).catch(() => {});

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
    container.appendChild(feedbackWidget(id));
    trackEvent(api, 'report_viewed');
    document.title = `WorthJob: ${report.job?.title || report.job?.domain || 'report'}`;
  } catch (error) {
    showMessage(friendlyMessage(error, 'Could not load this report.'));
  }
}

load();

/** Feedback widget (PRD 18): useful? changed decision? inaccurate finding? */
function feedbackWidget(id) {
  const state = { useful: null, changed_decision: null, inaccurate_finding: false };
  const statusEl = el(document, 'p', { className: 'status', attrs: { 'aria-live': 'polite' } });
  const choice = (question, key) => {
    const group = el(document, 'div', { className: 'chips', attrs: { role: 'group', 'aria-label': question } });
    for (const [text, value] of [['Yes', true], ['No', false]]) {
      const button = el(document, 'button', { className: 'chip', text, attrs: { type: 'button', 'aria-pressed': 'false' } });
      button.addEventListener('click', () => {
        state[key] = value;
        for (const b of group.children) b.setAttribute('aria-pressed', String(b === button));
        for (const b of group.children) b.classList.toggle('selected', b === button);
      });
      group.appendChild(button);
    }
    return el(document, 'div', {}, [el(document, 'p', { className: 'question', text: question }), group]);
  };
  const inaccurate = el(document, 'input', { attrs: { type: 'checkbox', id: 'inaccurate' } });
  inaccurate.addEventListener('change', () => {
    state.inaccurate_finding = inaccurate.checked;
  });
  const comment = el(document, 'textarea', {
    attrs: { id: 'feedbackComment', rows: '3', maxlength: '500', placeholder: 'What was wrong or missing? (optional)' },
  });
  const send = el(document, 'button', { className: 'btn btn-primary', text: 'Send feedback', attrs: { type: 'button' } });
  send.addEventListener('click', async () => {
    if (state.useful === null) {
      statusEl.textContent = 'Please say whether the report was useful.';
      return;
    }
    send.disabled = true;
    try {
      await api.post(`/reports/${id}/feedback`, { ...state, comment: comment.value.trim() || null });
      statusEl.textContent = 'Thanks for your feedback!';
    } catch (error) {
      statusEl.textContent = friendlyMessage(error, 'Could not send feedback.');
      send.disabled = false;
    }
  });
  return el(document, 'section', { className: 'card feedback' }, [
    el(document, 'h2', { text: 'Was this report helpful?' }),
    choice('Was this report useful?', 'useful'),
    choice('Did it change your decision about applying?', 'changed_decision'),
    el(document, 'label', { className: 'check', attrs: { for: 'inaccurate' } }, [inaccurate, el(document, 'span', { text: 'Something in this report was inaccurate' })]),
    el(document, 'label', { className: 'muted small', text: 'Comments (optional)', attrs: { for: 'feedbackComment' } }),
    comment,
    send,
    statusEl,
  ]);
}
