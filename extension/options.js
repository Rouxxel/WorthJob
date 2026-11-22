/**
 * WorthJob settings: profile summary, links to edit the profile, preferences and
 * CV (onboarding steps), and CV deletion. History and account deletion arrive in Phase 9.
 */

import { createApiClient } from './lib/api.js';
import { createAuth } from './lib/auth.js';
import { getBackendBaseUrl } from './lib/config.js';
import { completenessHint } from './lib/profile.js';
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
