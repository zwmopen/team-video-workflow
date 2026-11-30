const RECORD_PREFIX = "p2p:";
const DEVICE_PREFIX = "idx:p2p:v1:device:";
const EXPIRY_PREFIX = "idx:p2p:v1:expiry:";
const MIGRATION_KEY = "idx:p2p:v1:migration";
const MIGRATION_LIMIT = 128;
const EXPIRY_PAGE = 64;
const SESSION_LIST_LIMIT = 50;

function timestampKey(at) {
  return String(at).padStart(16, "0");
}

function expiryKey(at, recordKey) {
  return EXPIRY_PREFIX + timestampKey(at) + ":" + recordKey;
}

function devicePrefix(deviceId) {
  return DEVICE_PREFIX + deviceId + ":";
}

function deviceKey(deviceId, at, recordKey) {
  return devicePrefix(deviceId) + timestampKey(Number.MAX_SAFE_INTEGER - at) + ":" + recordKey;
}

export class P2PSessionIndex {
  /** @param {DurableObjectStorage} storage @param {(value: any) => any} toPublic */
  constructor(storage, toPublic) {
    this.storage = storage;
    this.toPublic = toPublic;
    this.ready = false;
  }

  async project(txn, key, session) {
    if (!Number.isSafeInteger(session?.expiresAt)) return;
    const publicSession = this.toPublic(session);
    await txn.put({
      [expiryKey(session.expiresAt, key)]: key,
      [deviceKey(session.initiatorDeviceId, session.expiresAt, key)]: publicSession,
      [deviceKey(session.responderDeviceId, session.expiresAt, key)]: publicSession,
    });
  }

  async put(key, value) {
    return this.storage.transaction(async txn => {
      await txn.put(key, value);
      await this.project(txn, key, value);
    });
  }

  async delete(keys) {
    return this.storage.transaction(async txn => {
      for (const key of keys.filter(key => key.startsWith(RECORD_PREFIX))) {
        /** @type {{expiresAt: number, initiatorDeviceId: string, responderDeviceId: string} | undefined} */
        const existing = await txn.get(key);
        if (!Number.isSafeInteger(existing?.expiresAt)) continue;
        await txn.delete([
          expiryKey(existing.expiresAt, key),
          deviceKey(existing.initiatorDeviceId, existing.expiresAt, key),
          deviceKey(existing.responderDeviceId, existing.expiresAt, key),
        ]);
      }
      return txn.delete(keys);
    });
  }

  async migratePage(now) {
    if (this.ready) return true;
    this.ready = await this.storage.transaction(async txn => {
      /** @type {{ready?: boolean, cursor?: string} | undefined} */
      const state = await txn.get(MIGRATION_KEY);
      if (state?.ready) return true;
      /** @type {Map<string, {expiresAt: number}>} */
      const rows = await txn.list({ prefix: RECORD_PREFIX, limit: MIGRATION_LIMIT,
        ...(state?.cursor ? { startAfter: state.cursor } : {}) });
      let cursor = state?.cursor;
      for (const [key, session] of rows) {
        if (Number(session?.expiresAt) > now) await this.project(txn, key, session);
        cursor = key;
      }
      const ready = rows.size < MIGRATION_LIMIT;
      await txn.put(MIGRATION_KEY, ready ? { ready } : { cursor });
      return ready;
    });
    return this.ready;
  }

  /** @param {string} deviceId @param {number} now @param {string=} startAfter @returns {Promise<Map<string, any>>} */
  async forDevice(deviceId, now, startAfter = undefined) {
    return this.storage.list({
      prefix: devicePrefix(deviceId),
      end: deviceKey(deviceId, now, ""),
      limit: SESSION_LIST_LIMIT,
      ...(startAfter ? { startAfter } : {}),
    });
  }

  async deleteExpired(now) {
    /** @type {Map<string, string>} */
    const rows = await this.storage.list({ prefix: EXPIRY_PREFIX,
      end: expiryKey(now + 1, ""), limit: EXPIRY_PAGE });
    if (rows.size === 0) return;
    await this.delete([...rows.values()]);
  }

  async nextExpiry() {
    const rows = await this.storage.list({ prefix: EXPIRY_PREFIX, limit: 1 });
    const key = rows.keys().next().value;
    return key === undefined ? null : Number(key.slice(EXPIRY_PREFIX.length, EXPIRY_PREFIX.length + 16));
  }
}
