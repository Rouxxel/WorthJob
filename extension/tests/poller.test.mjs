import assert from 'node:assert/strict';
import { test } from 'node:test';

import { createPoller } from '../lib/poller.js';

/** Fake timer that runs callbacks immediately and records requested delays. */
function fakeTimers() {
  const delays = [];
  return {
    delays,
    setTimer: (fn, ms) => {
      delays.push(ms);
      queueMicrotask(fn);
      return delays.length;
    },
    clearTimer: () => {},
  };
}

function sequence(...items) {
  let i = 0;
  return async () => {
    const item = items[Math.min(i, items.length - 1)];
    i += 1;
    if (item instanceof Error) throw item;
    return item;
  };
}

function apiError(status, code) {
  return Object.assign(new Error(code), { status, code });
}

test('polls with backoff until a terminal status', async () => {
  const timers = fakeTimers();
  const updates = [];
  const poller = createPoller({
    fetchStatus: sequence(
      { status: 'queued' },
      { status: 'fetching' },
      { status: 'analyzing' },
      { status: 'scoring' },
      { status: 'completed', report_id: 'r1' },
    ),
    onUpdate: (s) => updates.push(s.status),
    ...timers,
  });
  const final = await poller.start('inv-1');
  assert.equal(final.status, 'completed');
  assert.deepEqual(updates, ['queued', 'fetching', 'analyzing', 'scoring', 'completed']);
  assert.deepEqual(timers.delays, [2000, 3000, 4500, 5000]);
});

test('failed and needs_manual_input are terminal', async () => {
  for (const status of ['failed', 'needs_manual_input']) {
    const poller = createPoller({ fetchStatus: sequence({ status }), ...fakeTimers() });
    assert.equal((await poller.start('x')).status, status);
  }
});

test('transient errors are retried, then give up', async () => {
  const timers = fakeTimers();
  const ok = createPoller({
    fetchStatus: sequence(apiError(0, 'NETWORK_ERROR'), apiError(503, 'SERVICE_UNAVAILABLE'), { status: 'completed' }),
    ...timers,
  });
  assert.equal((await ok.start('x')).status, 'completed');

  const failing = createPoller({ fetchStatus: sequence(apiError(0, 'TIMEOUT')), maxErrors: 2, ...fakeTimers() });
  await assert.rejects(failing.start('x'), { code: 'TIMEOUT' });
});

test('non-retryable errors stop immediately', async () => {
  let calls = 0;
  const poller = createPoller({
    fetchStatus: async () => {
      calls += 1;
      throw apiError(404, 'INVESTIGATION_NOT_FOUND');
    },
    ...fakeTimers(),
  });
  await assert.rejects(poller.start('x'), { code: 'INVESTIGATION_NOT_FOUND' });
  assert.equal(calls, 1);
});

test('stop() and restarting cancel the previous poll', async () => {
  let resolveFetch;
  const poller = createPoller({
    fetchStatus: () => new Promise((resolve) => (resolveFetch = resolve)),
    ...fakeTimers(),
  });
  const first = poller.start('a');
  poller.stop();
  resolveFetch({ status: 'queued' });
  assert.equal(await first, null);
});
