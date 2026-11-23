/**
 * User-facing error messages.
 *
 * Regular users get plain-language messages. Backend messages that are already written for users
 * (sign-in, CV, plan limits, paste-the-description...) pass through, and technical or unexpected
 * failures are replaced. Admins (ADMIN_EMAILS) see the same message plus the technical details:
 * error code, HTTP status and the original message. Pure, no chrome.* at import time.
 */

let adminMode = false;

/** Turn admin details on or off (call with the signed-in user's `is_admin`). */
export function setAdminMode(isAdmin) {
  adminMode = Boolean(isAdmin);
}

export function isAdminMode() {
  return adminMode;
}

const SERVER_PROBLEM = 'Something went wrong on our side. Please try again in a few minutes.';
const SESSION_ENDED = 'Your session has ended. Please sign in again.';

/** Codes whose backend message is already written for users. */
export const FRIENDLY_CODES = new Set([
  'AUTH_EMAIL_TAKEN',
  'AUTH_INVALID_CREDENTIALS',
  'AUTH_INVALID_EMAIL',
  'AUTH_WEAK_PASSWORD',
  'AUTH_REQUIRED',
  'AUTH_TOKEN_EXPIRED',
  'BAD_REQUEST',
  'URL_INVALID',
  'CV_EMPTY',
  'CV_ENCRYPTED',
  'CV_INVALID_TYPE',
  'CV_NOT_FOUND',
  'CV_TOO_LARGE',
  'CV_TOO_MANY_PAGES',
  'CV_UNREADABLE',
  'ANALYZE_QUOTA_EXCEEDED',
  'PAGE_CAPTURE_NOT_ALLOWED',
  'STORAGE_UNAVAILABLE',
  'REPORT_NOT_READY',
  'MCP_PLAN_REQUIRED',
  'API_KEY_LIMIT',
  'API_KEY_NOT_FOUND',
  'API_KEYS_UNAVAILABLE',
  'MCP_QUOTA_EXCEEDED',
  'MCP_CONCURRENCY_LIMIT',
]);

/** Plain-language replacements for technical or unexpected failures. */
export const PLAIN_MESSAGES = {
  NETWORK_ERROR:
    'We can\u2019t reach WorthJob right now. Check your internet connection and try again. If WorthJob hasn\u2019t been used for a while, it can take up to a minute to wake up.',
  TIMEOUT: 'WorthJob is taking longer than usual to respond. Please try again in a minute.',
  INVALID_RESPONSE: SERVER_PROBLEM,
  INTERNAL_ERROR: SERVER_PROBLEM,
  SERVICE_UNAVAILABLE: SERVER_PROBLEM,
  DB_UNAVAILABLE: SERVER_PROBLEM,
  RATE_LIMITED: 'You\u2019re going a little fast. Please wait a moment and try again.',
  AUTH_INVALID_TOKEN: SESSION_ENDED,
  UNAUTHORIZED: SESSION_ENDED,
  FORBIDDEN: 'You don\u2019t have access to this.',
  NOT_FOUND: 'We couldn\u2019t find this. It may have been deleted.',
  INVESTIGATION_NOT_FOUND: 'We couldn\u2019t find this analysis. It may have been deleted.',
  URL_BLOCKED: 'This link can\u2019t be analysed. Open the job ad and use \u201cAnalyze this page\u201d, or paste the description instead.',
  MANUAL_INPUT_NOT_EXPECTED: 'This analysis doesn\u2019t need a description any more. Reopen the side panel to see where it\u2019s at.',
  VALIDATION_ERROR: 'Some of the details couldn\u2019t be accepted. Please check them and try again.',
  PAYLOAD_TOO_LARGE: 'That\u2019s too large to upload.',
  UNSUPPORTED_MEDIA_TYPE: 'That file type isn\u2019t supported. Please upload a PDF.',
};

function adminDetail(base, code, status, original) {
  const parts = [code || 'ERROR'];
  if (status) parts.push(`HTTP ${status}`);
  if (original && original !== base) parts.push(original);
  return `${base} [${parts.join(' \u00b7 ')}]`;
}

/**
 * The message to show for a failed request or action.
 * @param {unknown} error An ApiError ({ status, code, message }) or any thrown value.
 * @param {string} [fallback] What to say when the failure isn't recognised (context-specific).
 * @param {{ admin?: boolean }} [options] Defaults to the current admin mode.
 * @returns {string}
 */
export function friendlyMessage(error, fallback = 'Something went wrong. Please try again.', { admin = adminMode } = {}) {
  const code = error && typeof error.code === 'string' ? error.code : '';
  const status = error && typeof error.status === 'number' ? error.status : 0;
  const original = error && typeof error.message === 'string' ? error.message : '';
  let base = fallback;
  if (PLAIN_MESSAGES[code]) base = PLAIN_MESSAGES[code];
  else if (FRIENDLY_CODES.has(code) && original) base = original;
  else if (status >= 500 || /^HTTP_5\d\d$/.test(code)) base = SERVER_PROBLEM;
  else if (status === 429) base = PLAIN_MESSAGES.RATE_LIMITED;
  return admin ? adminDetail(base, code, status, original) : base;
}

/**
 * The message for an investigation that failed or needs input (GET /jobs/{id}/status).
 * @param {{ error_code?: string, error_message_public?: string }} status
 * @param {string} fallback
 */
export function friendlyStatusMessage(status, fallback, { admin = adminMode } = {}) {
  const code = (status && status.error_code) || '';
  // Pipeline messages are written for users; only the private-network block is technical
  const base = (code === 'URL_BLOCKED' && PLAIN_MESSAGES.URL_BLOCKED) || (status && status.error_message_public) || fallback;
  return admin && code ? `${base} [${code}]` : base;
}
