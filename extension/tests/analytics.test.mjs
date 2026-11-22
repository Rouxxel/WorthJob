import assert from 'node:assert/strict';
import { test } from 'node:test';

import { trackEvent } from '../lib/analytics.js';

test('trackEvent sends allowlisted events only and never throws', async () => {
  const calls = [];
  const api = { post: async (path, body) => calls.push([path, body]) };
  assert.equal(await trackEvent(api, 'report_viewed'), true);
  assert.equal(await trackEvent(api, 'extension_installed', { installId: 'abc', properties: { version: '1' } }), true);
  assert.equal(await trackEvent(api, 'account_created'), false);
  assert.deepEqual(calls, [
    ['/analytics/events', { event_name: 'report_viewed', properties: {} }],
    ['/analytics/events', { event_name: 'extension_installed', properties: { version: '1' }, anonymous_install_id: 'abc' }],
  ]);
  const failing = { post: async () => { throw new Error('offline'); } };
  assert.equal(await trackEvent(failing, 'report_viewed'), false);
});
