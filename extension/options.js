/**
 * WorthJob settings: profile summary, links to edit the profile, preferences and
 * CV (onboarding steps), and CV deletion. History and account deletion arrive in Phase 9.
 */

import { createApiClient } from './lib/api.js';
import { createAuth } from './lib/auth.js';
import { getBackendBaseUrl } from './lib/config.js';
import { completenessHint } from './lib/profile.js';
import { planSummary, priceText, UPGRADE_COMING_SOON } from './lib/plan.js';
import { el, labelText } from './lib/render.js';
import { createStorage } from './lib/storage.js';

const storage = createStorage();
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
    $('completeness').textContent = error.message || 'Could not load your profile.';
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
            window.alert(error.message || 'Could not delete the report.');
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
    statusEl.textContent = error.message || 'Could not delete your account.';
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
    $('planFree').classList.toggle('current', plan.id === 'free');
    $('planPlus').classList.toggle('current', plan.id === 'plus');
    if (plan.upgrade_price_eur_month) $('plusPrice').firstChild.textContent = priceText(plan.upgrade_price_eur_month).replace('/month', '');
    $('upgradePlus').hidden = plan.id === 'plus';
    if (window.location.hash === '#plan') $('planCard').scrollIntoView({ block: 'start' });
  } catch {
    $('planCard').hidden = true;
  }
}

$('upgradePlus').addEventListener('click', () => {
  const status = $('planStatus');
  status.textContent = UPGRADE_COMING_SOON;
  status.className = 'status success';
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
    statusEl.textContent = error.message || 'Could not delete your CV.';
    statusEl.className = 'status error';
  }
});

load();
loadHistory();
