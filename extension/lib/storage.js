/**
 * Small promise-based wrapper around chrome.storage.local.
 *
 * Kept separate so lib/ modules can be unit tested in Node with a mock area
 * (tests/mocks/chrome.js) instead of the real chrome.* APIs.
 */

/**
 * Create a storage adapter.
 * @param {chrome.storage.StorageArea} [area] Storage area; defaults to chrome.storage.local.
 * @returns {{ get(key: string): Promise<unknown>, set(key: string, value: unknown): Promise<void>, remove(keys: string | string[]): Promise<void> }}
 */
export function createStorage(area = globalThis.chrome?.storage?.local) {
  if (!area) throw new Error('chrome.storage.local is not available');
  return {
    async get(key) {
      const result = await area.get(key);
      return result ? result[key] : undefined;
    },
    async set(key, value) {
      await area.set({ [key]: value });
    },
    async remove(keys) {
      await area.remove(keys);
    },
  };
}
