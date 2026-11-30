import assert from "node:assert/strict";
import test from "node:test";
import { WorkspaceRelayCore, configureRelayHibernation } from "../src/relay-core.js";
import { currentBillingPeriod, calculateR2CostUsd } from "../src/r2-quota-guard.js";

class MemoryStorage {
  constructor() {
    this.values = new Map();
    this.alarm = null;
    this.listCalls = [];
  }
  async get(key) {
    return this.values.get(key);
  }
  async put(key, value) {
    const entries = typeof key === "string" ? [[key, value]] : Object.entries(key);
    for (const [k, v] of entries) this.values.set(k, structuredClone(v));
  }
  async transaction(fn) {
    return fn(this);
  }
  async delete(key) {
    for (const k of Array.isArray(key) ? key : [key]) this.values.delete(k);
  }
  async list(options = {}) {
    this.listCalls.push(options);
    const { prefix = "", start = "", startAfter, end, limit = Infinity } = options;
    return new Map(
      [...this.values]
        .filter(
          ([key]) =>
            key.startsWith(prefix) &&
            key >= start &&
            (startAfter === undefined || key > startAfter) &&
            (end === undefined || key < end),
        )
        .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))
        .slice(0, limit)
        .map(([k, v]) => [k, structuredClone(v)]),
    );
  }
  async getAlarm() {
    return this.alarm;
  }
  async setAlarm(v) {
    this.alarm = v;
  }
}

test("configureRelayHibernation registers WebSocket auto-response ping/pong when supported", () => {
  let registered = null;
  globalThis.WebSocketRequestResponsePair = class {
    constructor(req, resp) {
      this.req = req;
      this.resp = resp;
    }
  };
  const fakeCtx = {
    setWebSocketAutoResponse(pair) {
      registered = pair;
    },
  };
  assert.equal(configureRelayHibernation(fakeCtx), true);
  assert.equal(registered?.req, "ping");
  assert.equal(registered?.resp, "pong");
});

test("TransferIndex and TimedExpiryIndex never full-scan history after bounded migration", async () => {
  const storage = new MemoryStorage();
  const relay = new WorkspaceRelayCore(
    { storage, getWebSockets: () => [] },
    { REMOTE_OBJECTS: { delete: async () => {} } },
  );
  const now = Date.now();
  // Seed 1000 historical completed transfers and 1000 expired sessions
  for (let i = 0; i < 1000; i++) {
    const k = `tx_${String(i).padStart(4, "0")}`;
    await storage.put(`transfer:${k}`, {
      transferId: k,
      senderDeviceId: "other_dev",
      recipientDeviceId: "other_dev2",
      status: "completed",
      createdAt: now - 100_000 + i,
      expiresAt: now - 1000,
    });
    await storage.put(`session:s_${String(i).padStart(4, "0")}`, {
      deviceId: "other_dev",
      expiresAt: now + 60_000,
    });
  }
  await relay.putStored("transfer:active_1", {
    transferId: "active_1",
    senderDeviceId: "pc_1",
    recipientDeviceId: "phone_1",
    status: "ready",
    objects: [],
    createdAt: now,
    expiresAt: now + 60_000,
  });

  // Drain bounded migration pages (128 per tick)
  while (!(await relay.transferIndex.migratePage())) {}
  while (!(await relay.sessionIndex.migratePage(now))) {}
  storage.listCalls.length = 0;

  // Query inbox & run alarm -> zero full prefix scans on "transfer:" or "session:"!
  const inbox = await (await relay.listTransfers({ deviceId: "phone_1" }, true)).json();
  assert.equal(inbox.transfers.length, 1);
  assert.equal(inbox.transfers[0].transferId, "active_1");
  await relay.alarm();

  assert.equal(
    storage.listCalls.filter((c) => c.prefix === "transfer:" || c.prefix === "session:").length,
    0,
  );
});

test("R2QuotaGuard enforces default-off, 79.9% pass, 80% lockout across metrics, and manual cross-month reopen only", async () => {
  const storage = new MemoryStorage();
  const events = [];
  const relay = new WorkspaceRelayCore(
    { storage, getWebSockets: () => [] },
    { REMOTE_OBJECTS: {} },
  );
  relay.r2QuotaGuard.broadcast = (e) => events.push(e);

  const now = Date.now();
  const period = currentBillingPeriod(now);

  // 1. Default off
  let check = await relay.r2QuotaGuard.checkDataPlane(null, now);
  assert.equal(check.allowed, false);
  assert.equal(check.code, "r2_disabled");

  // 2. Trying to turn on without verified billing fails closed
  let upd = await relay.r2QuotaGuard.updatePolicy({ enabled: true }, now);
  assert.equal(upd.ok, false);
  assert.equal(upd.code, "r2_usage_unavailable");

  // 3. 79.9% usage allows manual enable
  upd = await relay.r2QuotaGuard.updatePolicy({
    enabled: true,
    accountBilling: {
      verified: true,
      period,
      storageClass: "Standard",
      storageGbMonth: 7.99,
      classAOps: 799_000,
      classBOps: 7_990_000,
      updatedAt: now,
    },
  }, now);
  assert.equal(upd.ok, true);
  assert.equal(upd.policy.enabled, true);
  check = await relay.r2QuotaGuard.checkDataPlane(null, now);
  assert.equal(check.allowed, true);

  // 4. In-flight reservation pushing Class A over 800,000 triggers atomic 80% lockout
  check = await relay.r2QuotaGuard.checkDataPlane({ classAOps: 2_000 }, now);
  assert.equal(check.allowed, false);
  assert.equal(check.code, "r2_quota_80_locked");
  assert.equal(check.policy.enabled, false);
  assert.equal(check.policy.locked, true);
  assert.equal(check.policy.triggeredMetric, "classA");
  assert.ok(events.some((e) => e.type === "r2-policy-changed" && e.policy.locked));

  // 5. Same-period manual reopen must be rejected
  upd = await relay.r2QuotaGuard.updatePolicy({ enabled: true }, now);
  assert.equal(upd.ok, false);
  assert.equal(upd.rejectedLock, true);

  // 6. Next billing period with fresh low usage clears lock, remains OFF until manual enable
  const nextMonthNow = now + 32 * 24 * 60 * 60 * 1000;
  const nextPeriod = currentBillingPeriod(nextMonthNow);
  upd = await relay.r2QuotaGuard.updatePolicy({
    accountBilling: {
      verified: true,
      period: nextPeriod,
      storageClass: "Standard",
      storageGbMonth: 0.1,
      classAOps: 100,
      classBOps: 200,
      updatedAt: nextMonthNow,
    },
  }, nextMonthNow);
  assert.equal(upd.policy.locked, false);
  assert.equal(upd.policy.enabled, false); // NEVER auto-enables!

  // Manual enable now succeeds
  upd = await relay.r2QuotaGuard.updatePolicy({ enabled: true }, nextMonthNow);
  assert.equal(upd.ok, true);
  assert.equal(upd.policy.enabled, true);

  // Official cost calculation check: 1M + 1 Class A ops = 1 overage million unit ($4.50)
  assert.equal(
    calculateR2CostUsd({ verified: true, storageGbMonth: 10, classAOps: 1_000_001, classBOps: 10_000_000 }),
    4.5,
  );
  assert.equal(
    calculateR2CostUsd({ verified: true, storageGbMonth: 10.1, classAOps: 1_000_000, classBOps: 10_000_001 }),
    0.375,
  );
});
