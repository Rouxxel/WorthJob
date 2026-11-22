import assert from 'node:assert/strict';
import { test } from 'node:test';

import { attachSilentHealthPing, createSilentHealthPing, PING_TARGETS } from '../lib/health_ping.js';

test('sends GET /health to the active backend, throttled, and never throws', async () => {
  const calls = [];
  let clock = 0;
  const ping = createSilentHealthPing({
    getBaseUrl: async () => 'https://worthjob.onrender.com',
    fetchImpl: async (url, init) => {
      calls.push([url, init]);
      throw new Error('offline');
    },
    now: () => clock,
  });
  assert.equal(await ping(), true);
  assert.deepEqual(calls[0], ['https://worthjob.onrender.com/health', { method: 'GET', cache: 'no-store', credentials: 'omit', keepalive: true }]);
  clock = 1000;
  assert.equal(await ping(), false, 'throttled within 5 s');
  clock = 6000;
  assert.equal(await ping(), true);
  assert.equal(calls.length, 2);
});

test('attaches click listeners to the header logo and name only', () => {
  const listeners = [];
  const doc = {
    querySelectorAll(selector) {
      assert.equal(selector, PING_TARGETS);
      return [1, 2].map(() => ({ addEventListener: (type, fn) => listeners.push([type, fn]) }));
    },
  };
  let pinged = 0;
  attachSilentHealthPing(doc, async () => {
    pinged += 1;
    return true;
  });
  assert.equal(listeners.length, 2);
  listeners.forEach(([type, fn]) => {
    assert.equal(type, 'click');
    fn();
  });
  assert.equal(pinged, 2);
});
