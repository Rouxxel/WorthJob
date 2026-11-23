/**
 * WorthJob settings: profile summary, links to edit the profile, preferences and
 * CV (onboarding steps), and CV deletion. History and account deletion arrive in Phase 9.
 */

import { createApiClient } from './lib/api.js';
import { createAuth } from './lib/auth.js';
import { DEFAULT_BACKEND_BASE_URL, getBackendBaseUrl, STORAGE_KEYS } from './lib/config.js';
import { backendPresets, presetFor, validateBackendChoice } from './lib/devmode.js';
import { completenessHint } from './lib/profile.js';
import { isUpgrade, keyActivity, mcpClientConfig, mcpUsageText, planSummary, UPGRADE_COMING_SOON } from './lib/plan.js';
import { el, labelText } from './lib/render.js';
import { createStorage } from './lib/storage.js';
import { initBetaNotice } from './lib/beta_notice.js';
import { friendlyMessage, setAdminMode } from './lib/errors.js';
import { startSilentHealthPing } from './lib/health_ping.js';

const storage = createStorage();
// Wakes the backend when the page opens; the logo click pings too (no visible feedback)
startSilentHealthPing(document, { getBaseUrl: () => getBackendBaseUrl(storage) });
initBetaNotice(document, storage);
let auth;
const api = createApiClient({
  getBaseUrl: () => getBackendBaseUrl(storage),
  getToken: () => auth.getToken(),
  onUnauthorized: () => auth.logout(),
});
auth = createAuth({ api, storage });

const $ = (id) => document.getElementById(id);
const openStep = (step) => {
  window.location.href = chrome.runtime.getURL(`onboarding.html?step=${encodeURIComponent(step)}`);
};

function describeCv(cv) {
  if (!cv) return 'No CV uploaded.';
  if (cv.status === 'parsed') return `CV: ${cv.original_filename} (analysed).`;
  if (cv.status === 'failed') return `CV: ${cv.original_filename}. ${cv.parse_error || 'Analysis failed.'}`;
  return `CV: ${cv.original_filename} (analysing…).`;
}

async function load() {
  const user = await auth.getUser();
  setAdminMode(user?.is_admin);
  await loadDevMode(user);
  if (!user) return;
  $('accountInfo').textContent = `Signed in as ${user.email}`;
  loadPlan();
  $('profileCard').hidden = false;
  $('dataCard').hidden = false;
  try {
    const profile = await api.get('/profile');
    $('cvInfo').textContent = describeCv(profile.cv);
    $('completeness').textContent = completenessHint(profile.completeness) || 'Your profile is complete.';
    $('deleteCv').disabled = !profile.cv;
  } catch (error) {
    $('completeness').textContent = friendlyMessage(error, 'Could not load your profile.');
  }
}

async function loadHistory() {
  try {
    const page = await api.get('/reports?limit=50');
    $('historyCard').hidden = false;
    $('historyEmpty').hidden = page.items.length > 0;
    $('historyList').replaceChildren(
      ...page.items.map((item) => {
        const date = new Date(item.created_at).toLocaleDateString();
        const label = item.status === 'completed' ? labelText(item.label) : item.status.replace(/_/g, ' ');
        const open = el(document, 'button', { className: 'btn btn-link', text: `${item.title || item.domain} · ${label} · ${date}`, attrs: { type: 'button' } });
        open.disabled = item.status !== 'completed';
        open.addEventListener('click', () => {
          window.location.href = chrome.runtime.getURL(`report.html?id=${encodeURIComponent(item.investigation_id)}`);
        });
        const remove = el(document, 'button', { className: 'chip-action', text: 'Delete', attrs: { type: 'button', 'aria-label': `Delete report ${item.title || item.domain}` } });
        remove.addEventListener('click', async () => {
          if (!window.confirm('Delete this report? It will be permanently removed within 7 days.')) return;
          try {
            await api.delete(`/reports/${item.investigation_id}`);
            await loadHistory();
          } catch (error) {
            window.alert(friendlyMessage(error, 'Could not delete the report.'));
          }
        });
        return el(document, 'li', {}, [open, remove]);
      }),
    );
  } catch {
    $('historyCard').hidden = true;
  }
}

const deleteConfirmed = () => $('deleteConfirm').value.trim().toUpperCase() === 'DELETE';
const syncDeleteButton = () => {
  $('deleteAccount').disabled = !deleteConfirmed();
};
// Browsers may autofill this box; clear it and re-check so the button state is never stale
$('deleteConfirm').value = '';
for (const event of ['input', 'change', 'keyup']) $('deleteConfirm').addEventListener(event, syncDeleteButton);
syncDeleteButton();
$('deleteAccount').addEventListener('click', async () => {
  const statusEl = $('dataStatus');
  if (!deleteConfirmed()) return;
  try {
    await api.request('DELETE', '/users/me', { body: { confirm: 'DELETE' } });
    await auth.logout();
    statusEl.textContent = 'Your account and all your data were deleted.';
    statusEl.className = 'status success';
    for (const id of ['profileCard', 'historyCard', 'planCard']) $(id).hidden = true;
    $('accountInfo').textContent = 'Not signed in.';
  } catch (error) {
    statusEl.textContent = friendlyMessage(error, 'Could not delete your account.');
    statusEl.className = 'status error';
  }
});

async function loadPlan() {
  try {
    const me = await api.get('/users/me');
    const plan = me.plan;
    if (!plan) return;
    $('planCard').hidden = false;
    $('planUsageText').textContent = planSummary(plan).usage;
    for (const card of document.querySelectorAll('.plan-option')) card.classList.toggle('current', card.dataset.plan === plan.id);
    for (const button of document.querySelectorAll('.upgrade-btn')) button.hidden = !isUpgrade(plan.id, button.dataset.target);
    if (window.location.hash === '#plan') $('planCard').scrollIntoView({ block: 'start' });
    await loadMcp(plan);
  } catch {
    $('planCard').hidden = true;
  }
}

// ---- API & MCP access (plans with MCP; admins) --------------------------------------------
function setMcpStatus(text, kind = '') {
  $('mcpStatus').textContent = text;
  $('mcpStatus').className = `status${kind ? ' ' + kind : ''}`;
}

async function loadMcp(plan) {
  $('mcpCard').hidden = !plan.mcp_access;
  if (!plan.mcp_access) return;
  const base = await getBackendBaseUrl(storage);
  $('mcpSnippet').textContent = mcpClientConfig(base);
  try {
    const [usage, keys] = await Promise.all([api.get('/api-keys/usage'), api.get('/api-keys')]);
    $('mcpUsage').textContent = mcpUsageText(usage);
    renderMcpKeys(keys);
  } catch (error) {
    setMcpStatus(friendlyMessage(error, 'Could not load your API keys.'), 'error');
  }
}

function renderMcpKeys(keys) {
  const active = keys.filter((key) => key.active);
  if (!active.length) {
    $('mcpKeys').replaceChildren(el(document, 'li', { className: 'muted small', text: 'No active keys yet.' }));
    return;
  }
  $('mcpKeys').replaceChildren(
    ...active.map((key) => {
      const revoke = el(document, 'button', { className: 'btn btn-secondary btn-small', text: 'Revoke', attrs: { type: 'button' } });
      revoke.addEventListener('click', async () => {
        if (!window.confirm(`Revoke “${key.name}”? Anything using this key will stop working immediately.`)) return;
        try {
          await api.delete(`/api-keys/${key.id}`);
          setMcpStatus('Key revoked.', 'success');
          renderMcpKeys(await api.get('/api-keys'));
        } catch (error) {
          setMcpStatus(friendlyMessage(error, 'Could not revoke the key.'), 'error');
        }
      });
      return el(document, 'li', { className: 'mcp-key' }, [
        el(document, 'div', {}, [
          el(document, 'strong', { text: key.name }),
          el(document, 'span', { className: 'muted small', text: ` ${key.prefix}… · ${keyActivity(key)}` }),
        ]),
        revoke,
      ]);
    }),
  );
}

$('mcpKeyForm').addEventListener('submit', async (event) => {
  event.preventDefault();
  const name = $('mcpKeyName').value.trim();
  if (!name) return;
  $('mcpCreate').disabled = true;
  try {
    const created = await api.post('/api-keys', { name });
    $('mcpSecret').textContent = created.secret;
    $('mcpNewKey').hidden = false;
    $('mcpKeyName').value = '';
    setMcpStatus('Key created. Copy it now: it won\u2019t be shown again.', 'success');
    renderMcpKeys(await api.get('/api-keys'));
  } catch (error) {
    setMcpStatus(friendlyMessage(error, 'Could not create the key.'), 'error');
  } finally {
    $('mcpCreate').disabled = false;
  }
});

$('mcpCopy').addEventListener('click', async () => {
  try {
    await navigator.clipboard.writeText($('mcpSecret').textContent);
    setMcpStatus('Key copied to the clipboard.', 'success');
  } catch {
    setMcpStatus('Select the key and copy it manually.', 'error');
  }
});

for (const button of document.querySelectorAll('.upgrade-btn')) {
  button.addEventListener('click', () => {
    const status = $('planStatus');
    status.textContent = UPGRADE_COMING_SOON;
    status.className = 'status success';
  });
}

// ---- Developer mode (admins only) ---------------------------------------------------------
let devChoice = 'deployed';

async function loadDevMode(user) {
  const active = await getBackendBaseUrl(storage);
  const overridden = active !== DEFAULT_BACKEND_BASE_URL;
  // Visible to admins, and whenever a non-default backend is active (so you can always switch back)
  $('devCard').hidden = !(user?.is_admin || overridden);
  if ($('devCard').hidden) return;
  $('devActive').textContent = active;
  devChoice = presetFor(active);
  if (devChoice === 'custom') $('devCustomUrl').value = active;
  if (overridden) $('devDetails').open = true;
  const options = [...backendPresets(), { id: 'custom', label: 'Custom URL', url: '' }];
  $('devOptions').replaceChildren(
    ...options.map((option) => {
      const input = el(document, 'input', { attrs: { type: 'radio', name: 'devBackend', value: option.id, id: `dev-${option.id}` } });
      input.checked = option.id === devChoice;
      input.addEventListener('change', () => {
        devChoice = option.id;
        $('devCustomUrl').disabled = option.id !== 'custom';
      });
      return el(document, 'label', { className: 'dev-option', attrs: { for: `dev-${option.id}` } }, [
        input,
        el(document, 'span', { text: option.label }),
        option.url ? el(document, 'code', { className: 'muted small', text: option.url }) : null,
      ]);
    }),
  );
  $('devCustomUrl').disabled = devChoice !== 'custom';
  const manifest = chrome.runtime.getManifest();
  $('devInfo').textContent = `Extension ${manifest.version} · ID ${chrome.runtime.id} · reachable hosts: ${(manifest.host_permissions || []).join(', ')}`;
}

function chosenBackendUrl() {
  if (devChoice === 'custom') return $('devCustomUrl').value.trim();
  return backendPresets().find((p) => p.id === devChoice)?.url || DEFAULT_BACKEND_BASE_URL;
}

function setDevStatus(text, kind = '') {
  $('devStatus').textContent = text;
  $('devStatus').className = `status${kind ? ' ' + kind : ''}`;
}

$('devApply').addEventListener('click', async () => {
  const check = validateBackendChoice(chosenBackendUrl(), chrome.runtime.getManifest().host_permissions || []);
  if (!check.ok) return setDevStatus(check.message, 'error');
  const current = await getBackendBaseUrl(storage);
  if (check.url === current) return setDevStatus('Already using this backend.');
  if (check.url === DEFAULT_BACKEND_BASE_URL) await storage.remove(STORAGE_KEYS.backendBaseUrl);
  else await storage.set(STORAGE_KEYS.backendBaseUrl, check.url);
  await storage.remove(STORAGE_KEYS.currentInvestigationId);
  await auth.logout();
  setDevStatus(`Switched to ${check.url}. Sign in again from the side panel (accounts are separate per backend).`, 'success');
  window.setTimeout(() => window.location.reload(), 1500);
});

$('devCheck').addEventListener('click', async () => {
  const check = validateBackendChoice(chosenBackendUrl(), chrome.runtime.getManifest().host_permissions || []);
  if (!check.ok) return setDevStatus(check.message, 'error');
  setDevStatus(`Checking ${check.url}…`);
  try {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 8000);
    const response = await fetch(`${check.url}/health`, { credentials: 'omit', signal: controller.signal });
    clearTimeout(timer);
    const health = await response.json();
    const kind = health.status === 'ok' ? 'success' : 'error';
    setDevStatus(`${check.url}: ${health.status} · database ${health.db} · version ${health.version}`, kind);
  } catch {
    setDevStatus(`${check.url} isn't reachable. Is the API running there?`, 'error');
  }
});

$('devDocs').addEventListener('click', () => {
  const check = validateBackendChoice(chosenBackendUrl(), chrome.runtime.getManifest().host_permissions || []);
  if (!check.ok) return setDevStatus(check.message, 'error');
  window.open(`${check.url}/docs`, '_blank', 'noopener');
});

$('editProfile').addEventListener('click', () => openStep('profile'));
$('editPreferences').addEventListener('click', () => openStep('preferences'));
$('replaceCv').addEventListener('click', () => openStep('cv'));
$('deleteCv').addEventListener('click', async () => {
  const statusEl = $('dataStatus');
  if (!window.confirm('Delete your CV and the profile extracted from it? This cannot be undone.')) return;
  try {
    await api.delete('/profile/cv');
    statusEl.textContent = 'Your CV and extracted profile were deleted.';
    statusEl.className = 'status success';
    await load();
  } catch (error) {
    statusEl.textContent = friendlyMessage(error, 'Could not delete your CV.');
    statusEl.className = 'status error';
  }
});

load();
loadHistory();
