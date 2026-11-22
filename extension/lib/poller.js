/**
 * Investigation status polling with backoff (plan Phase 2).
 *
 * Polls every `initialMs` (2 s), growing by `factor` up to `maxMs` (5 s), and
 * stops at a terminal status. Transient errors (network, timeouts, 429, 5xx)
 * are retried with the same backoff, up to `maxErrors` in a row; other
 * errors (401, 404) stop polling immediately.
 */

/** Statuses after which polling stops. */
export const TERMINAL_STATUSES = new Set(['completed', 'failed', 'needs_manual_input']);

const RETRYABLE = new Set(['NETWORK_ERROR', 'TIMEOUT', 'RATE_LIMITED']);

/**
 * Create a poller.
 * @param {object} options
 * @param {(id: string) => Promise<object>} options.fetchStatus Returns the status payload.
 * @param {(status: object) => void} [options.onUpdate] Called with every status received.
 * @param {number} [options.initialMs]
 * @param {number} [options.maxMs]
 * @param {number} [options.factor]
 * @param {number} [options.maxErrors] Consecutive transient errors tolerated.
 * @param {(fn: () => void, ms: number) => unknown} [options.setTimer] Injectable timer (tests).
 * @param {(handle: unknown) => void} [options.clearTimer]
 */
export function createPoller({
  fetchStatus,
  onUpdate = () => {},
  initialMs = 2000,
  maxMs = 5000,
  factor = 1.5,
  maxErrors = 5,
  setTimer = (fn, ms) => setTimeout(fn, ms),
  clearTimer = (handle) => clearTimeout(handle),
}) {
  let timer = null;
  let generation = 0;

  function stop() {
    generation += 1;
    if (timer !== null) clearTimer(timer);
    timer = null;
  }

  /**
   * Poll an investigation until it reaches a terminal status.
   * Starting a new poll cancels the previous one.
   * @param {string} investigationId
   * @returns {Promise<object | null>} The terminal status, or null when stopped.
   */
  function start(investigationId) {
    stop();
    const run = generation;
    let delay = initialMs;
    let errors = 0;

    return new Promise((resolve, reject) => {
      const tick = async () => {
        if (run !== generation) return resolve(null);
        try {
          const status = await fetchStatus(investigationId);
          if (run !== generation) return resolve(null);
          errors = 0;
          onUpdate(status);
          if (TERMINAL_STATUSES.has(status.status)) {
            timer = null;
            return resolve(status);
          }
        } catch (error) {
          if (run !== generation) return resolve(null);
          const retryable = RETRYABLE.has(error.code) || (error.status >= 500 && error.status < 600);
          errors += 1;
          if (!retryable || errors > maxErrors) {
            timer = null;
            return reject(error);
          }
        }
        timer = setTimer(tick, delay);
        delay = Math.min(Math.round(delay * factor), maxMs);
      };
      tick();
    });
  }

  return { start, stop };
}
