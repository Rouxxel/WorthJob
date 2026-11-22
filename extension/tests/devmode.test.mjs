import assert from 'node:assert/strict';
import { test } from 'node:test';

import { backendPresets, isPermittedBackend, presetFor, validateBackendChoice } from '../lib/devmode.js';

const RELEASE_HOSTS = ['https://worthjob-api.onrender.com/*', 'http://localhost:8000/*', 'http://127.0.0.1:8000/*'];

test('presets: deployed plus local, without duplicating local in a local build', () => {
  assert.deepEqual(backendPresets('https://worthjob-api.onrender.com').map((p) => p.id), ['deployed', 'local']);
  assert.deepEqual(backendPresets('http://localhost:8000').map((p) => p.id), ['deployed']);
  assert.equal(presetFor('http://localhost:8000', 'https://worthjob-api.onrender.com'), 'local');
  assert.equal(presetFor('https://worthjob-api.onrender.com', 'https://worthjob-api.onrender.com'), 'deployed');
  assert.equal(presetFor('http://127.0.0.1:8000', 'https://worthjob-api.onrender.com'), 'custom');
});

test('only hosts in the manifest host_permissions can be chosen', () => {
  assert.equal(isPermittedBackend('http://127.0.0.1:8000', RELEASE_HOSTS), true);
  assert.equal(isPermittedBackend('https://worthjob-api.onrender.com/', RELEASE_HOSTS), true);
  assert.equal(isPermittedBackend('https://evil.example', RELEASE_HOSTS), false);
  assert.deepEqual(validateBackendChoice('http://localhost:8000/', RELEASE_HOSTS), { ok: true, url: 'http://localhost:8000' });
  const blocked = validateBackendChoice('https://other.example', RELEASE_HOSTS);
  assert.equal(blocked.ok, false);
  assert.match(blocked.message, /can only reach: https:\/\/worthjob-api\.onrender\.com/);
  assert.equal(validateBackendChoice('not a url', RELEASE_HOSTS).ok, false);
});
