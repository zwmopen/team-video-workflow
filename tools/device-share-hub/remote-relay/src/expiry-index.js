const EXPIRY_PAGE = 64;
const MIGRATION_LIMIT = 128;

function padTs(ts) {
  return String(Math.max(0, Math.trunc(Number(ts) || 0))).padStart(16, "0");
}

function invTs(ts) {
  return String(Math.max(0, Number.MAX_SAFE_INTEGER - Math.trunc(Number(ts) || 0))).padStart(16, "0");
}

/**
 * Bounded expiry index for challenge:/session:/presence: records so alarm() never
 * scans full historical prefixes.
 */
export class TimedExpiryIndex {
  /** @param {DurableObjectStorage} storage @param {string} recordPrefix @param {string} indexPrefix @param {(v: any) => number} getExpiryFn */
  constructor(storage, recordPrefix, indexPrefix, getExpiryFn) {
    this.storage = storage;
    this.recordPrefix = recordPrefix;
    this.indexPrefix = indexPrefix;
    this.expiryPrefix = `${indexPrefix}exp:`;
    this.migrationKey = `${indexPrefix}migration`;
    this.getExpiry = getExpiryFn;
    this.ready = false;
  }

  expiryKey(at, recordKey) {
    return `${this.expiryPrefix}${padTs(at)}:${recordKey}`;
  }

  async put(key, value) {
    return this.storage.transaction(async (txn) => {
      const prev = await txn.get(key);
      if (prev) {
        const oldAt = this.getExpiry(prev);
        if (Number.isFinite(oldAt)) await txn.delete(this.expiryKey(oldAt, key));
      }
      await txn.put(key, value);
      const nextAt = this.getExpiry(value);
      if (Number.isFinite(nextAt)) {
        await txn.put(this.expiryKey(nextAt, key), key);
      }
    });
  }

  async delete(keys) {
    const batch = Array.isArray(keys) ? keys : [keys];
    if (!batch.length) return;
    return this.storage.transaction(async (txn) => {
      const delKeys = [...batch];
      for (const key of batch) {
        const prev = await txn.get(key);
        if (prev) {
          const oldAt = this.getExpiry(prev);
          if (Number.isFinite(oldAt)) delKeys.push(this.expiryKey(oldAt, key));
        }
      }
      await txn.delete(delKeys);
    });
  }

  async migratePage(now) {
    if (this.ready) return true;
    this.ready = await this.storage.transaction(async (txn) => {
      /** @type {{ready?: boolean, cursor?: string} | undefined} */
      const state = await txn.get(this.migrationKey);
      if (state?.ready) return true;
      const rows = await txn.list({
        prefix: this.recordPrefix,
        limit: MIGRATION_LIMIT,
        ...(state?.cursor ? { startAfter: state.cursor } : {}),
      });
      let cursor = state?.cursor;
      const puts = {};
      for (const [key, val] of rows) {
        const at = this.getExpiry(val);
        if (Number.isFinite(at) && at > 0) {
          puts[this.expiryKey(at, key)] = key;
        }
        cursor = key;
      }
      if (Object.keys(puts).length) await txn.put(puts);
      const ready = rows.size < MIGRATION_LIMIT;
      await txn.put(this.migrationKey, ready ? { ready: true } : { cursor });
      return ready;
    });
    return this.ready;
  }

  async due(now) {
    /** @type {Map<string, string>} */
    const rows = await this.storage.list({
      prefix: this.expiryPrefix,
      end: this.expiryKey(now + 1, ""),
      limit: EXPIRY_PAGE,
    });
    return [...rows.entries()];
  }

  async nextExpiry() {
    const rows = await this.storage.list({ prefix: this.expiryPrefix, limit: 1 });
    const first = rows.keys().next().value;
    if (first === undefined) return null;
    return Number(first.slice(this.expiryPrefix.length, this.expiryPrefix.length + 16));
  }
}

/**
 * Bounded index for transfer: records (per-device inbox/outbox projections + expiry).
 */
export class TransferIndex {
  /** @param {DurableObjectStorage} storage */
  constructor(storage) {
    this.storage = storage;
    this.recordPrefix = "transfer:";
    this.expiryPrefix = "idx:tx:v1:exp:";
    this.inboxPrefix = "idx:tx:v1:inbox:";
    this.outboxPrefix = "idx:tx:v1:outbox:";
    this.migrationKey = "idx:tx:v1:migration";
    this.ready = false;
  }

  expiryKey(at, recordKey) {
    return `${this.expiryPrefix}${padTs(at)}:${recordKey}`;
  }

  inboxKey(deviceId, createdAt, recordKey) {
    return `${this.inboxPrefix}${deviceId}:${invTs(createdAt)}:${recordKey}`;
  }

  outboxKey(deviceId, createdAt, recordKey) {
    return `${this.outboxPrefix}${deviceId}:${invTs(createdAt)}:${recordKey}`;
  }

  async removeProjection(txn, key, tx) {
    if (!tx) return;
    const dels = [];
    if (Number.isFinite(tx.expiresAt)) dels.push(this.expiryKey(tx.expiresAt, key));
    if (tx.recipientDeviceId && Number.isFinite(tx.createdAt)) {
      dels.push(this.inboxKey(tx.recipientDeviceId, tx.createdAt, key));
    }
    if (tx.senderDeviceId && Number.isFinite(tx.createdAt)) {
      dels.push(this.outboxKey(tx.senderDeviceId, tx.createdAt, key));
    }
    if (dels.length) await txn.delete(dels);
  }

  async project(txn, key, tx) {
    if (!tx) return;
    const puts = {};
    if (
      Number.isFinite(tx.expiresAt) &&
      !["completed", "cancelled", "expired"].includes(tx.status)
    ) {
      puts[this.expiryKey(tx.expiresAt, key)] = key;
    }
    if (tx.status === "ready" && tx.recipientDeviceId && Number.isFinite(tx.createdAt)) {
      puts[this.inboxKey(tx.recipientDeviceId, tx.createdAt, key)] = tx;
    }
    if (
      ["uploading", "ready", "completed", "cancelled", "expired"].includes(tx.status) &&
      tx.senderDeviceId &&
      Number.isFinite(tx.createdAt)
    ) {
      puts[this.outboxKey(tx.senderDeviceId, tx.createdAt, key)] = tx;
    }
    if (Object.keys(puts).length) await txn.put(puts);
  }

  async put(key, value) {
    return this.storage.transaction(async (txn) => {
      const prev = await txn.get(key);
      await this.removeProjection(txn, key, prev);
      await txn.put(key, value);
      await this.project(txn, key, value);
    });
  }

  async delete(keys) {
    const batch = Array.isArray(keys) ? keys : [keys];
    if (!batch.length) return;
    return this.storage.transaction(async (txn) => {
      for (const key of batch) {
        await this.removeProjection(txn, key, await txn.get(key));
      }
      await txn.delete(batch);
    });
  }

  async migratePage() {
    if (this.ready) return true;
    this.ready = await this.storage.transaction(async (txn) => {
      /** @type {{ready?: boolean, cursor?: string} | undefined} */
      const state = await txn.get(this.migrationKey);
      if (state?.ready) return true;
      const rows = await txn.list({
        prefix: this.recordPrefix,
        limit: MIGRATION_LIMIT,
        ...(state?.cursor ? { startAfter: state.cursor } : {}),
      });
      let cursor = state?.cursor;
      for (const [key, tx] of rows) {
        await this.project(txn, key, tx);
        cursor = key;
      }
      const ready = rows.size < MIGRATION_LIMIT;
      await txn.put(this.migrationKey, ready ? { ready: true } : { cursor });
      return ready;
    });
    return this.ready;
  }

  /** @param {string} deviceId @param {boolean} inbox @param {number=} limit @returns {Promise<any[]>} */
  async forDevice(deviceId, inbox, limit = 100) {
    await this.migratePage();
    const prefix = inbox ? `${this.inboxPrefix}${deviceId}:` : `${this.outboxPrefix}${deviceId}:`;
    const rows = await this.storage.list({ prefix, limit });
    return [...rows.values()];
  }

  async due(now) {
    /** @type {Map<string, string>} */
    const rows = await this.storage.list({
      prefix: this.expiryPrefix,
      end: this.expiryKey(now + 1, ""),
      limit: EXPIRY_PAGE,
    });
    return [...rows.entries()];
  }

  async nextExpiry() {
    const rows = await this.storage.list({ prefix: this.expiryPrefix, limit: 1 });
    const first = rows.keys().next().value;
    if (first === undefined) return null;
    return Number(first.slice(this.expiryPrefix.length, this.expiryPrefix.length + 16));
  }
}
