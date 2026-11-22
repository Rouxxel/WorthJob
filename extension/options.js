/**
 * WorthJob settings page (placeholder in Phase 2; profile, CV and preferences arrive in Phase 6).
 */

import { createApiClient } from './lib/api.js';
import { createAuth } from './lib/auth.js';
import { getBackendBaseUrl } from './lib/config.js';
import { createStorage } from './lib/storage.js';

const storage = createStorage();
const api = createApiClient({ getBaseUrl: () => getBackendBaseUrl(storage) });
const auth = createAuth({ api, storage });

auth.getUser().then((user) => {
  if (user) document.getElementById('accountInfo').textContent = `Signed in as ${user.email}`;
});
