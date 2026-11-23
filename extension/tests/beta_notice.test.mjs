import { test } from 'node:test';
import assert from 'node:assert/strict';
import { initBetaNotice } from '../lib/beta_notice.js';

function page() {
  const listeners = {};
  const button = { addEventListener: (type, fn) => { listeners[type] = fn; } };
  const banner = { hidden: true, querySelector: () => button };
  const doc = { querySelector: (sel) => (sel === '.beta-banner' ? banner : null) };
  return { doc, banner, click: () => listeners.click() };
}

function memoryStorage(initial = {}) {
  const data = { ...initial };
  return { data, get: async (k) => data[k], set: async (k, v) => { data[k] = v; } };
}

test('beta banner shows until dismissed, and stays hidden afterwards', async () => {
  const storage = memoryStorage();
  const first = page();
  assert.equal(await initBetaNotice(first.doc, storage), true);
  assert.equal(first.banner.hidden, false);
  await first.click();
  assert.equal(first.banner.hidden, true);
  assert.equal(storage.data.betaNoticeDismissed, true);

  const later = page();
  assert.equal(await initBetaNotice(later.doc, storage), false);
  assert.equal(later.banner.hidden, true);
});

test('pages without a banner are a no-op', async () => {
  assert.equal(await initBetaNotice({ querySelector: () => null }, memoryStorage()), false);
});
