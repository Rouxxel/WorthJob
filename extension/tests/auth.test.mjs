import assert from 'node:assert/strict';
import { test } from 'node:test';

import { EXPIRY_MARGIN_MS, createAuth } from '../lib/auth.js';
import { STORAGE_KEYS } from '../lib/config.js';
import { createStorage } from '../lib/storage.js';
import { createStorageArea } from './mocks/chrome.js';

const USER = { id: 'u1', email: 'person@company.co.uk', display_name: 'Ada' };

function setup({ now = 1_000_000, responses = {} } = {}) {
  const calls = [];
  const area = createStorageArea();
  const api = {
    async post(path, body) {
      calls.push({ method: 'POST', path, body });
      return responses[path] ?? { access_token: 'tok', expires_in: 3600, user: USER };
    },
    async get(path) {
      calls.push({ method: 'GET', path });
      return responses[path] ?? USER;
    },
  };
  let clock = now;
  const auth = createAuth({ api, storage: createStorage(area), now: () => clock });
  return { auth, area, calls, advance: (ms) => (clock += ms) };
}

test('login stores token, expiry and user', async () => {
  const { auth, area, calls } = setup();
  const user = await auth.login({ email: '  person@company.co.uk ', password: 'pw' });
  assert.deepEqual(user, USER);
  assert.deepEqual(calls[0], { method: 'POST', path: '/auth/login', body: { email: 'person@company.co.uk', password: 'pw' } });
  assert.equal(area.data[STORAGE_KEYS.authToken], 'tok');
  assert.equal(area.data[STORAGE_KEYS.authExpiresAt], 1_000_000 + 3600 * 1000);
  assert.equal(await auth.getToken(), 'tok');
  assert.deepEqual(await auth.getUser(), USER);
});

test('register sends display_name only when provided', async () => {
  const { auth, calls } = setup();
  await auth.register({ email: 'a@b.co', password: 'pw', displayName: '  Ada ' });
  await auth.register({ email: 'c@d.co', password: 'pw', displayName: '   ' });
  assert.deepEqual(calls[0].body, { email: 'a@b.co', password: 'pw', display_name: 'Ada' });
  assert.deepEqual(calls[1].body, { email: 'c@d.co', password: 'pw' });
  assert.equal(calls[0].path, '/auth/register');
});

test('expired tokens are treated as signed out and removed', async () => {
  const { auth, area, advance } = setup();
  await auth.login({ email: 'a@b.co', password: 'pw' });
  advance(3600 * 1000 - EXPIRY_MARGIN_MS + 1);
  assert.equal(await auth.getToken(), null);
  assert.equal(await auth.getUser(), null);
  assert.equal(area.data[STORAGE_KEYS.authToken], undefined);
});

test('missing or corrupt expiry means signed out', async () => {
  const { auth, area } = setup();
  assert.equal(await auth.getToken(), null);
  area.data[STORAGE_KEYS.authToken] = 'tok';
  area.data[STORAGE_KEYS.authExpiresAt] = 'garbage';
  assert.equal(await auth.getToken(), null);
});

test('logout removes every auth key but keeps other settings', async () => {
  const { auth, area } = setup();
  area.data[STORAGE_KEYS.backendBaseUrl] = 'http://127.0.0.1:8000';
  await auth.login({ email: 'a@b.co', password: 'pw' });
  await auth.logout();
  assert.deepEqual(Object.keys(area.data), [STORAGE_KEYS.backendBaseUrl]);
});

test('refreshUser updates the cached user from /users/me', async () => {
  const fresh = { ...USER, display_name: 'Ada L.' };
  const { auth, area, calls } = setup({ responses: { '/users/me': fresh } });
  await auth.login({ email: 'a@b.co', password: 'pw' });
  assert.deepEqual(await auth.refreshUser(), fresh);
  assert.equal(calls.at(-1).path, '/users/me');
  assert.deepEqual(area.data[STORAGE_KEYS.authUser], fresh);
});
