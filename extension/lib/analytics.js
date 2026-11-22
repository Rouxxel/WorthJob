/**
 * Best-effort client analytics (PRD §18): allowlisted events only, never personal data.
 * Failures are swallowed; analytics must never break the UI.
 */

export const CLIENT_EVENTS = new Set(['extension_installed', 'report_viewed', 'report_shared']);
export const INSTALL_ID_KEY = 'installId';

/**
 * Send a client event.
 * @param {{ post(path: string, body: unknown): Promise<unknown> }} api
 * @param {string} eventName One of CLIENT_EVENTS.
 * @param {{ installId?: string, properties?: Record<string, string|number|boolean|null> }} [options]
 * @returns {Promise<boolean>} Whether the event was accepted.
 */
export async function trackEvent(api, eventName, { installId, properties } = {}) {
  if (!CLIENT_EVENTS.has(eventName)) return false;
  const body = { event_name: eventName, properties: properties || {} };
  if (installId) body.anonymous_install_id = installId;
  try {
    await api.post('/analytics/events', body);
    return true;
  } catch {
    return false;
  }
}
