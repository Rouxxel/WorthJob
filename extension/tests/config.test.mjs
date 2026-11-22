import assert from 'node:assert/strict';
import { test } from 'node:test';

import {
  DEFAULT_BACKEND_BASE_URL,
  LEGACY_STORAGE_KEYS,
  STORAGE_KEYS,
  getBackendBaseUrl,
  normalizeBaseUrl,
} from '../lib/config.js';
import { createStorage } from '../lib/storage.js';
import { createStorageArea } from './mocks/chrome.js';

test('normalizeBaseUrl keeps only valid http(s) origins', () => {
  assert.equal(normalizeBaseUrl('http://127.0.0.1:8000/'), 'http://127.0.0.1:8000');
  assert.equal(normalizeBaseUrl('  https://api.example.com/some/path?x=1 '), 'https://api.example.com');
  assert.equal(normalizeBaseUrl('ftp://example.com'), '');
  assert.equal(normalizeBaseUrl('javascript:alert(1)'), '');
  assert.equal(normalizeBaseUrl('http://user:pw@example.com'), '');
  assert.equal(normalizeBaseUrl('not a url'), '');
  assert.equal(normalizeBaseUrl(''), '');
  assert.equal(normalizeBaseUrl(42), '');
});

test('getBackendBaseUrl falls back to the default', async () => {
  const storage = createStorage(createStorageArea());
  assert.equal(await getBackendBaseUrl(storage), DEFAULT_BACKEND_BASE_URL);
});

test('getBackendBaseUrl uses a valid storage override', async () => {
  const storage = createStorage(createStorageArea({ [STORAGE_KEYS.backendBaseUrl]: 'http://127.0.0.1:9000/' }));
  assert.equal(await getBackendBaseUrl(storage), 'http://127.0.0.1:9000');
});

test('getBackendBaseUrl ignores an invalid override', async () => {
  const storage = createStorage(createStorageArea({ [STORAGE_KEYS.backendBaseUrl]: 'file:///etc/passwd' }));
  assert.equal(await getBackendBaseUrl(storage), DEFAULT_BACKEND_BASE_URL);
});

test('storage adapter set/get/remove and legacy keys', async () => {
  const area = createStorageArea({ clickCount: 3 });
  const storage = createStorage(area);
  await storage.set('a', 1);
  assert.equal(await storage.get('a'), 1);
  await storage.remove(LEGACY_STORAGE_KEYS);
  assert.equal(await storage.get('clickCount'), undefined);
  assert.throws(() => createStorage(null), /not available/);
});
