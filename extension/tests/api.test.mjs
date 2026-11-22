import assert from 'node:assert/strict';
import { test } from 'node:test';

import { ApiError, createApiClient } from '../lib/api.js';

function jsonResponse(status, body) {
  return new Response(body === undefined ? '' : JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

function client(fetchImpl, extra = {}) {
  return createApiClient({ getBaseUrl: async () => 'http://api.test', fetchImpl, ...extra });
}

test('GET returns parsed JSON and builds the URL', async () => {
  let seen;
  const api = client(async (url, init) => {
    seen = { url, init };
    return jsonResponse(200, { status: 'ok' });
  });
  assert.deepEqual(await api.get('/health'), { status: 'ok' });
  assert.equal(seen.url, 'http://api.test/health');
  assert.equal(seen.init.method, 'GET');
  assert.equal(seen.init.credentials, 'omit');
  assert.equal(seen.init.headers.Authorization, undefined);
});

test('token is sent as Bearer and JSON bodies are serialized', async () => {
  let seen;
  const api = client(
    async (url, init) => {
      seen = init;
      return jsonResponse(201, { id: 1 });
    },
    { getToken: async () => 'tok123' },
  );
  await api.post('/things', { a: 1 });
  assert.equal(seen.headers.Authorization, 'Bearer tok123');
  assert.equal(seen.headers['Content-Type'], 'application/json');
  assert.equal(seen.body, '{"a":1}');
});

test('backend error shape maps to ApiError', async () => {
  const api = client(async () => jsonResponse(409, { error_code: 'AUTH_EMAIL_TAKEN', message: 'Taken.' }));
  await assert.rejects(api.post('/auth/register', {}), (error) => {
    assert.ok(error instanceof ApiError);
    assert.equal(error.status, 409);
    assert.equal(error.code, 'AUTH_EMAIL_TAKEN');
    assert.equal(error.message, 'Taken.');
    return true;
  });
});

test('non-JSON error falls back to HTTP_<status>', async () => {
  const api = client(async () => new Response('<html>bad gateway</html>', { status: 502 }));
  await assert.rejects(api.get('/x'), { code: 'HTTP_502', status: 502 });
});

test('invalid JSON on success is INVALID_RESPONSE', async () => {
  const api = client(async () => new Response('not json', { status: 200 }));
  await assert.rejects(api.get('/x'), { code: 'INVALID_RESPONSE' });
});

test('empty body returns null (e.g. 204)', async () => {
  const api = client(async () => new Response(null, { status: 204 }));
  assert.equal(await api.delete('/x'), null);
});

test('401 triggers onUnauthorized', async () => {
  let called = false;
  const api = client(async () => jsonResponse(401, { error_code: 'UNAUTHORIZED', message: 'Sign in.' }), {
    onUnauthorized: () => {
      called = true;
    },
  });
  await assert.rejects(api.get('/users/me'), { code: 'UNAUTHORIZED' });
  assert.equal(called, true);
});

test('network failure maps to NETWORK_ERROR', async () => {
  const api = client(async () => {
    throw new TypeError('Failed to fetch');
  });
  await assert.rejects(api.get('/health'), { code: 'NETWORK_ERROR', status: 0 });
});

test('timeout aborts and maps to TIMEOUT', async () => {
  const api = client(
    (url, init) =>
      new Promise((resolve, reject) => {
        init.signal.addEventListener('abort', () => {
          const error = new Error('aborted');
          error.name = 'AbortError';
          reject(error);
        });
      }),
    { timeoutMs: 20 },
  );
  await assert.rejects(api.get('/slow'), { code: 'TIMEOUT' });
});

test('put sends the method', async () => {
  let method;
  const api = client(async (url, init) => {
    method = init.method;
    return jsonResponse(200, {});
  });
  await api.put('/profile', { x: 1 });
  assert.equal(method, 'PUT');
});
