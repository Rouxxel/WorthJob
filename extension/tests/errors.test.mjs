import assert from 'node:assert/strict';
import { test } from 'node:test';

import { friendlyMessage, friendlyStatusMessage, isAdminMode, setAdminMode } from '../lib/errors.js';

const err = (status, code, message) => ({ status, code, message });

test('technical failures become plain language for regular users', () => {
  assert.match(friendlyMessage(err(0, 'NETWORK_ERROR', 'Could not reach the WorthJob server. Is it running?')), /can’t reach WorthJob right now/);
  assert.equal(friendlyMessage(err(500, 'INTERNAL_ERROR', 'An unexpected error occurred.')), 'Something went wrong on our side. Please try again in a few minutes.');
  assert.equal(friendlyMessage(err(502, 'HTTP_502', 'Request failed (HTTP 502).')), 'Something went wrong on our side. Please try again in a few minutes.');
  assert.equal(friendlyMessage(err(503, 'DB_UNAVAILABLE', 'The database is not available.')), 'Something went wrong on our side. Please try again in a few minutes.');
  assert.equal(friendlyMessage(err(401, 'AUTH_INVALID_TOKEN', 'Invalid authentication token.')), 'Your session has ended. Please sign in again.');
  assert.match(friendlyMessage(err(400, 'URL_BLOCKED', 'local or private network, or a non-standard port')), /Analyze this page/);
  assert.match(friendlyMessage(err(422, 'VALIDATION_ERROR', 'The request is invalid.')), /couldn’t be accepted/);
  assert.match(friendlyMessage(err(429, 'SOMETHING_NEW', 'x')), /going a little fast/);
});

test('user-ready backend messages pass through; unknown codes use the context fallback', () => {
  assert.equal(friendlyMessage(err(409, 'AUTH_EMAIL_TAKEN', 'An account with this email already exists.')), 'An account with this email already exists.');
  assert.equal(friendlyMessage(err(400, 'CV_ENCRYPTED', 'This PDF is password-protected.')), 'This PDF is password-protected.');
  assert.equal(friendlyMessage(err(400, 'SOMETHING_NEW', 'internal detail'), 'Could not delete the report.'), 'Could not delete the report.');
  assert.equal(friendlyMessage(new TypeError('x is undefined'), 'Upload failed.'), 'Upload failed.');
  assert.equal(friendlyMessage(undefined), 'Something went wrong. Please try again.');
});

test('admins also see code, HTTP status and the original message', () => {
  setAdminMode(true);
  assert.equal(isAdminMode(), true);
  assert.equal(
    friendlyMessage(err(500, 'INTERNAL_ERROR', 'An unexpected error occurred.')),
    'Something went wrong on our side. Please try again in a few minutes. [INTERNAL_ERROR · HTTP 500 · An unexpected error occurred.]',
  );
  assert.equal(friendlyMessage(err(409, 'AUTH_EMAIL_TAKEN', 'An account with this email already exists.')), 'An account with this email already exists. [AUTH_EMAIL_TAKEN · HTTP 409]');
  assert.equal(friendlyMessage(new TypeError('x is undefined'), 'Upload failed.'), 'Upload failed. [ERROR · x is undefined]');
  setAdminMode(false);
  assert.equal(friendlyMessage(err(500, 'INTERNAL_ERROR', 'x')), 'Something went wrong on our side. Please try again in a few minutes.');
});

test('analysis status messages', () => {
  assert.match(friendlyStatusMessage({ error_code: 'URL_BLOCKED', error_message_public: 'points to a private or local network' }, ''), /Analyze this page/);
  assert.equal(friendlyStatusMessage({ error_code: 'RETRIEVAL_BLOCKED', error_message_public: 'Paste the job description to continue.' }, ''), 'Paste the job description to continue.');
  assert.equal(friendlyStatusMessage({}, 'We couldn’t read this page.'), 'We couldn’t read this page.');
  assert.equal(friendlyStatusMessage({ error_code: 'TIMEOUT', error_message_public: 'The analysis took too long. Please try again.' }, ''), 'The analysis took too long. Please try again.');
  assert.equal(friendlyStatusMessage({ error_code: 'TIMEOUT', error_message_public: 'The analysis took too long. Please try again.' }, '', { admin: true }), 'The analysis took too long. Please try again. [TIMEOUT]');
});
