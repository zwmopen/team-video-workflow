const RECORD_PREFIX = "pull:";
const REQUESTED_PREFIX = "idx:pull:v1:requested:";
const EXPIRY_PREFIX = "idx:pull:v1:expiry:";
const MIGRATION_KEY = "idx:pull:v1:migration";
const MIGRATION_LIMIT = 128;
const INDEX_PAGE = 64;

function timedKey(prefix, at, recordKey) {
  return prefix + String(Math.trunc(at)).padStart(16, "0") + ":" + recordKey;
}

/** Keep rows and projections in the same storage transaction. */
export class CatalogPullIndex {
  /** @param {DurableObjectStorage} storage */
  constructor(storage) {
    this.storage = storage;
    this.ready = false;
  }

  async put(key, value) {
    return this.storage.transaction(async (txn) => {
      const previous = await txn.get(key);
      await this.removeProjection(txn, key, previous);
      await txn.put(key, value);
      await this.project(txn, key, value);
    });
  }

  async delete(keys) {
    return this.storage.transaction(async (txn) => {
      for (const key of keys) {
        if (key.startsWith(RECORD_PREFIX)) {
          await this.removeProjection(txn, key, await txn.get(key));
        }
      }
      return txn.delete(keys);
    });
  }

  async removeProjection(txn, key, pull) {
    if (!pull || !Number.isSafeInteger(pull.expiresAt)) return;
    const keys = [timedKey(EXPIRY_PREFIX, pull.expiresAt, key)];
    if (pull.status === "requested") keys.push(timedKey(REQUESTED_PREFIX, pull.expiresAt, key));
    await txn.delete(keys);
  }

  async project(txn, key, pull) {
    if (!pull || !Number.isSafeInteger(pull.expiresAt) || !["requested", "ready"].includes(pull.status)) return;
    const entries = { [timedKey(EXPIRY_PREFIX, pull.expiresAt, key)]: key };
    if (pull.status === "requested") entries[timedKey(REQUESTED_PREFIX, pull.expiresAt, key)] = pull;
    await txn.put(entries);
  }

  async migratePage() {
    if (this.ready) return { ready: true, completed: false };
    const result = await this.storage.transaction(async (txn) => {
      /** @type {{ready?: boolean, cursor?: string} | undefined} */
      const state = await txn.get(MIGRATION_KEY);
      if (state?.ready) return { ready: true, completed: false };
      const rows = await txn.list({ prefix: RECORD_PREFIX, limit: MIGRATION_LIMIT,
        ...(state?.cursor ? { startAfter: state.cursor } : {}) });
      let cursor = state?.cursor;
      for (const [key, pull] of rows) {
        await this.project(txn, key, pull);
        cursor = key;
      }
      const ready = rows.size < MIGRATION_LIMIT;
      await txn.put(MIGRATION_KEY, ready ? { ready } : { cursor });
      return { ready, completed: ready };
    });
    this.ready = result.ready;
    return result;
  }

  async pending(now) {
    // Original creation and expiry use one fixed TTL. Expiry ordering therefore
    // preserves FIFO and the range excludes expired entries without reading them.
    const rows = await this.storage.list({
      prefix: REQUESTED_PREFIX,
      start: timedKey(REQUESTED_PREFIX, now + 1, ""),
      limit: INDEX_PAGE,
    });
    return [...rows.values()];
  }

  async due(now) {
    /** @type {Map<string, string>} */
    const rows = await this.storage.list({ prefix: EXPIRY_PREFIX,
      end: timedKey(EXPIRY_PREFIX, now + 1, ""), limit: INDEX_PAGE });
    return [...rows.entries()];
  }

  async nextExpiry() {
    const rows = await this.storage.list({ prefix: EXPIRY_PREFIX, limit: 1 });
    const key = rows.keys().next().value;
    return key === undefined ? null : Number(key.slice(EXPIRY_PREFIX.length, EXPIRY_PREFIX.length + 16));
  }
}
