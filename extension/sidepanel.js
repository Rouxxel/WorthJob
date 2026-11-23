/**
 * WorthJob side panel.
 *
 * Phase 2: sign in / create account, then paste a job URL → Analyze → live
 * progress → "Report ready" → open the report in a tab. The current
 * investigation id is kept in storage so polling resumes when the panel is
 * reopened. A 401 from any API call signs the user out locally.
 * All server text is rendered with textContent (no HTML parsing).
 */

import { createApiClient } from './lib/api.js';
import { createAuth } from './lib/auth.js';
import { DEFAULT_BACKEND_BASE_URL, STORAGE_KEYS, getBackendBaseUrl } from './lib/config.js';
import { createPoller } from './lib/poller.js';
import { captureActiveTab } from './lib/page_capture.js';
import { planSummary } from './lib/plan.js';
import { completenessHint } from './lib/profile.js';
import { el, labelText, renderSidePanelResults, reportSummary, sidePanelResults } from './lib/render.js';
import { createStorage } from './lib/storage.js';
import { initBetaNotice } from './lib/beta_notice.js';
import { friendlyMessage, friendlyStatusMessage, setAdminMode } from './lib/errors.js';
import { startSilentHealthPing } from './lib/health_ping.js';
import { checkJobUrl } from './lib/url.js';

const storage = createStorage();
// Wakes the backend when the page opens; the logo click pings too (no visible feedback)
startSilentHealthPing(document, { getBaseUrl: () => getBackendBaseUrl(storage) });
initBetaNotice(document, storage);
let auth;
const api = createApiClient({
  getBaseUrl: () => getBackendBaseUrl(storage),
  getToken: () => auth.getToken(),
  onUnauthorized: () => {
    poller.stop();
    auth.logout().then(() => render(null, 'Your session ended. Please sign in again.'));
  },
});
auth = createAuth({ api, storage });

const $ = (id) => document.getElementById(id);
const els = {
  authView: $('authView'),
  homeView: $('homeView'),
  logoutBtn: $('logoutBtn'),
  tabLogin: $('tabLogin'),
  tabRegister: $('tabRegister'),
  authForm: $('authForm'),
  nameField: $('nameField'),
  displayName: $('displayName'),
  email: $('email'),
  password: $('password'),
  passwordHint: $('passwordHint'),
  authSubmit: $('authSubmit'),
  authStatus: $('authStatus'),
  userName: $('userName'),
  userEmail: $('userEmail'),
  analyzeForm: $('analyzeForm'),
  planLine: $('planLine'),
  devBadgeLine: $('devBadgeLine'),
  devBadge: $('devBadge'),
  planUsage: $('planUsage'),
  upgradeBtn: $('upgradeBtn'),
  analyzePageBtn: $('analyzePageBtn'),
  analyzePageStatus: $('analyzePageStatus'),
  jobUrl: $('jobUrl'),
  analyzeBtn: $('analyzeBtn'),
  analyzeStatus: $('analyzeStatus'),
  progressCard: $('progressCard'),
  progressBar: $('progressBar'),
  progressFill: $('progressFill'),
  progressText: $('progressText'),
  manualCard: $('manualCard'),
  manualReason: $('manualReason'),
  manualForm: $('manualForm'),
  manualText: $('manualText'),
  manualCount: $('manualCount'),
  manualBtn: $('manualBtn'),
  manualStatus: $('manualStatus'),
  profileHint: $('profileHint'),
  profileHintText: $('profileHintText'),
  completeProfileBtn: $('completeProfileBtn'),
  resultCard: $('resultCard'),
  resultTitle: $('resultTitle'),
  resultText: $('resultText'),
  openReportBtn: $('openReportBtn'),
  settingsLink: $('settingsLink'),
  recentCard: $('recentCard'),
  recentList: $('recentList'),
  backendUrl: $('backendUrl'),
  resultScores: $('resultScores'),
  resultHint: $('resultHint'),
  diagnostics: $('diagnostics'),
  checkBtn: $('checkBtn'),
  checkStatus: $('checkStatus'),
};

let mode = 'login';
let reportId = null;
let waitingId = null;

const poller = createPoller({
  fetchStatus: (id) => api.get(`/jobs/${id}/status`),
  onUpdate: showProgress,
});

function setStatus(el, text, kind) {
  el.textContent = text || '';
  el.className = 'status' + (kind ? ' ' + kind : '');
}

function setMode(next) {
  mode = next;
  const register = mode === 'register';
  els.tabLogin.classList.toggle('active', !register);
  els.tabRegister.classList.toggle('active', register);
  els.tabLogin.setAttribute('aria-selected', String(!register));
  els.tabRegister.setAttribute('aria-selected', String(register));
  els.nameField.hidden = !register;
  els.passwordHint.hidden = !register;
  els.password.autocomplete = register ? 'new-password' : 'current-password';
  els.authSubmit.textContent = register ? 'Create account' : 'Sign in';
  setStatus(els.authStatus, '');
}

function render(user, message) {
  const signedIn = Boolean(user);
  els.authView.hidden = signedIn;
  els.homeView.hidden = !signedIn;
  els.logoutBtn.hidden = !signedIn;
  els.diagnostics.hidden = !user?.is_admin;
  setAdminMode(user?.is_admin);
  if (signedIn) {
    els.userName.textContent = user.display_name || user.email.split('@')[0];
    els.userEmail.textContent = user.email;
    showPlan(user.plan);
    refreshProfileHint();
    refreshRecent();
  } else {
    els.profileHint.hidden = true;
    els.password.value = '';
    els.progressCard.hidden = true;
    els.resultCard.hidden = true;
    els.manualCard.hidden = true;
    setStatus(els.authStatus, message || '', message ? 'error' : '');
  }
}

function showProgress(status) {
  const pct = Math.max(0, Math.min(100, Number(status.progress_pct) || 0));
  els.progressCard.hidden = status.status === 'completed' || status.status === 'failed';
  els.progressFill.style.width = `${pct}%`;
  els.progressBar.setAttribute('aria-valuenow', String(pct));
  els.progressText.textContent = status.stage_label || status.status;
}

const openOnboarding = (step) =>
  chrome.tabs.create({ url: chrome.runtime.getURL(step ? `onboarding.html?step=${step}` : 'onboarding.html') });

const openReport = (id) =>
  chrome.tabs.create({ url: chrome.runtime.getURL(`report.html?id=${encodeURIComponent(id)}`) });

function showPlan(plan) {
  const summary = planSummary(plan);
  els.planLine.hidden = !summary.usage;
  els.planUsage.textContent = summary.usage;
  els.planUsage.classList.toggle('exhausted', summary.exhausted);
  els.upgradeBtn.hidden = !summary.upgrade;
  els.upgradeBtn.textContent = summary.upgrade ? 'Upgrade' : '';
  els.upgradeBtn.title = summary.upgrade || '';
}

async function refreshPlan() {
  try {
    showPlan((await api.get('/users/me')).plan);
  } catch {
    // keep the last known usage
  }
}

async function refreshRecent() {
  try {
    const page = await api.get('/reports?limit=5');
    els.recentCard.hidden = page.items.length === 0;
    els.recentList.replaceChildren(
      ...page.items.map((item) => {
        const title = item.title || item.domain;
        const label = item.status === 'completed' ? labelText(item.label) : item.status.replace(/_/g, ' ');
        const button = el(document, 'button', { className: 'btn btn-link', text: `${title} · ${label}`, attrs: { type: 'button' } });
        button.disabled = item.status !== 'completed';
        button.addEventListener('click', () => openReport(item.investigation_id));
        return el(document, 'li', {}, [button]);
      }),
    );
  } catch {
    els.recentCard.hidden = true;
  }
}

async function refreshProfileHint() {
  try {
    const profile = await api.get('/profile');
    const hint = completenessHint(profile.completeness);
    els.profileHint.hidden = !hint;
    els.profileHintText.textContent = hint || '';
  } catch {
    els.profileHint.hidden = true;
  }
}

async function finish(status) {
  els.analyzeBtn.disabled = false;
  els.progressCard.hidden = true;
  if (!status) return;
  if (status.status === 'needs_manual_input') {
    // Keep the id stored: reopening the panel shows this step again
    waitingId = status.investigation_id;
    els.manualReason.textContent = friendlyStatusMessage(status, 'We couldn’t read this page.');
    els.manualCard.hidden = false;
    els.resultCard.hidden = true;
    els.manualText.focus();
    return;
  }
  await storage.remove(STORAGE_KEYS.currentInvestigationId);
  refreshRecent();
  refreshPlan();
  if (status.status === 'completed') {
    reportId = status.report_id;
    els.resultTitle.textContent = 'Report ready';
    els.resultText.textContent = 'Open the report to see what WorthJob found.';
    els.resultText.hidden = false;
    els.resultScores.replaceChildren();
    els.resultHint.hidden = true;
    try {
      const report = await api.get(`/reports/${reportId}`);
      const summary = reportSummary(report);
      els.resultTitle.textContent = summary.confidence ? `${summary.label} (confidence: ${summary.confidence})` : summary.label;
      els.resultScores.replaceChildren(renderSidePanelResults(document, sidePanelResults(report)));
      els.resultText.textContent = summary.topConcern ? `Top concern: ${summary.topConcern}` : '';
      els.resultText.hidden = !summary.topConcern;
      els.resultHint.hidden = false;
    } catch {
      // The full report is still one click away
    }
    els.openReportBtn.hidden = false;
    els.resultCard.hidden = false;
  } else {
    reportId = null;
    els.resultTitle.textContent = status.status === 'failed' ? 'Analysis failed' : 'More information needed';
    els.resultText.textContent = friendlyStatusMessage(status, status.stage_label || '');
    els.resultText.hidden = false;
    els.resultScores.replaceChildren();
    els.resultHint.hidden = true;
    els.openReportBtn.hidden = true;
    els.resultCard.hidden = false;
  }
}

async function follow(investigationId) {
  els.analyzeBtn.disabled = true;
  els.resultCard.hidden = true;
  els.manualCard.hidden = true;
  els.progressCard.hidden = false;
  try {
    await finish(await poller.start(investigationId));
  } catch (error) {
    els.analyzeBtn.disabled = false;
    els.progressCard.hidden = true;
    if (error.status === 404) await storage.remove(STORAGE_KEYS.currentInvestigationId);
    if (error.status !== 401) setStatus(els.analyzeStatus, friendlyMessage(error, 'Could not check progress.'), 'error');
  }
}

async function startAnalysis(body, statusEl) {
  els.analyzeBtn.disabled = true;
  els.analyzePageBtn.disabled = true;
  setStatus(statusEl, 'Starting…');
  try {
    const created = await api.post('/jobs/analyze', body);
    await storage.set(STORAGE_KEYS.currentInvestigationId, created.investigation_id);
    setStatus(statusEl, '');
    els.jobUrl.value = '';
    showProgress({ status: 'queued', progress_pct: 0, stage_label: 'Queued' });
    await follow(created.investigation_id);
  } catch (error) {
    if (error.status !== 401) setStatus(statusEl, friendlyMessage(error, 'Could not start the analysis.'), 'error');
  } finally {
    els.analyzeBtn.disabled = false;
    els.analyzePageBtn.disabled = false;
  }
}

async function onAnalyze(event) {
  event.preventDefault();
  const check = checkJobUrl(els.jobUrl.value);
  if (!check.ok) return setStatus(els.analyzeStatus, check.message, 'error');
  await startAnalysis({ url: check.url }, els.analyzeStatus);
}

/** "Analyze this page": read the ad from the current tab (activeTab) and analyse that text. */
async function onAnalyzePage() {
  setStatus(els.analyzePageStatus, 'Reading the page…');
  const capture = await captureActiveTab(chrome);
  if (!capture.ok) return setStatus(els.analyzePageStatus, capture.message, 'error');
  await startAnalysis({ url: capture.url, job_description: capture.text, description_source: 'page' }, els.analyzePageStatus);
}

const PENDING_CAPTURE_KEY = 'pendingPageCapture';

/** A capture made from the right-click menu (background.js): start it once, if fresh. */
async function consumePendingCapture() {
  const pending = await storage.get(PENDING_CAPTURE_KEY);
  if (!pending) return;
  await storage.remove(PENDING_CAPTURE_KEY);
  if (Date.now() - (pending.at || 0) > 2 * 60 * 1000) return;
  if (pending.error) return setStatus(els.analyzePageStatus, pending.error, 'error');
  if (!(await auth.getToken())) return setStatus(els.analyzePageStatus, 'Sign in first, then try again.', 'error');
  await startAnalysis({ url: pending.url, job_description: pending.text, description_source: 'page' }, els.analyzePageStatus);
}

async function onManualSubmit(event) {
  event.preventDefault();
  const text = els.manualText.value.trim();
  if (!text) return setStatus(els.manualStatus, 'Paste the job advertisement text first.', 'error');
  if (!waitingId) return;
  els.manualBtn.disabled = true;
  setStatus(els.manualStatus, 'Sending…');
  try {
    await api.post(`/jobs/${waitingId}/manual-input`, { job_description: text });
    setStatus(els.manualStatus, '');
    els.manualText.value = '';
    els.manualCount.textContent = '0';
    await follow(waitingId);
  } catch (error) {
    if (error.status !== 401) setStatus(els.manualStatus, friendlyMessage(error, 'Could not continue the analysis.'), 'error');
  } finally {
    els.manualBtn.disabled = false;
  }
}

async function onSubmitAuth(event) {
  event.preventDefault();
  const email = els.email.value.trim();
  const password = els.password.value;
  if (!email || !password) return setStatus(els.authStatus, 'Please enter your email and password.', 'error');
  els.authSubmit.disabled = true;
  setStatus(els.authStatus, mode === 'register' ? 'Creating your account…' : 'Signing in…');
  try {
    const user =
      mode === 'register'
        ? await auth.register({ email, password, displayName: els.displayName.value })
        : await auth.login({ email, password });
    render(user);
    // First sign-in after registration: start onboarding (privacy, CV, preferences)
    if (mode === 'register') openOnboarding();
  } catch (error) {
    setStatus(els.authStatus, friendlyMessage(error, 'Something went wrong.'), 'error');
  } finally {
    els.authSubmit.disabled = false;
    els.password.value = '';
  }
}

async function checkConnection() {
  els.checkBtn.disabled = true;
  setStatus(els.checkStatus, 'Checking…');
  try {
    const health = await api.get('/health');
    const db = health.db === 'ok' ? 'database ok' : `database ${health.db}`;
    setStatus(els.checkStatus, `Connected · ${db} · v${health.version}`, health.status === 'ok' ? 'success' : 'error');
  } catch (error) {
    setStatus(els.checkStatus, friendlyMessage(error, 'Request failed'), 'error');
  } finally {
    els.checkBtn.disabled = false;
  }
}

async function init() {
  const backend = await getBackendBaseUrl(storage);
  els.backendUrl.textContent = backend;
  els.devBadgeLine.hidden = backend === DEFAULT_BACKEND_BASE_URL;
  els.devBadge.textContent = `Developer mode · ${backend}`;
  const cached = await auth.getUser();
  render(cached);
  if (!cached) return;
  auth.refreshUser().then((user) => render(user)).catch(() => {});
  const pending = await storage.get(STORAGE_KEYS.currentInvestigationId);
  if (pending) follow(String(pending));
  else consumePendingCapture();
}

els.tabLogin.addEventListener('click', () => setMode('login'));
els.tabRegister.addEventListener('click', () => setMode('register'));
els.authForm.addEventListener('submit', onSubmitAuth);
els.analyzeForm.addEventListener('submit', onAnalyze);
els.analyzePageBtn.addEventListener('click', onAnalyzePage);
els.upgradeBtn.addEventListener('click', () => {
  window.open(chrome.runtime.getURL('options.html#plan'), '_blank');
});
chrome.storage.onChanged.addListener((changes, area) => {
  if (area === 'local' && changes[PENDING_CAPTURE_KEY]?.newValue) consumePendingCapture();
});
els.manualForm.addEventListener('submit', onManualSubmit);
els.manualText.addEventListener('input', () => {
  els.manualCount.textContent = els.manualText.value.length.toLocaleString();
});
els.openReportBtn.addEventListener('click', () => {
  if (reportId) openReport(reportId);
});
els.completeProfileBtn.addEventListener('click', () => openOnboarding());
els.settingsLink.addEventListener('click', (event) => {
  event.preventDefault();
  chrome.runtime.openOptionsPage();
});
els.logoutBtn.addEventListener('click', async () => {
  poller.stop();
  await storage.remove(STORAGE_KEYS.currentInvestigationId);
  await auth.logout();
  render(null);
});
els.checkBtn.addEventListener('click', checkConnection);
init();
