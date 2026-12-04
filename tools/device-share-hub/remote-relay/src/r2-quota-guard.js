/**
 * R2 Default-Off Migration, Official Free-Tier Cost Estimation, and 80% Account Lockout Guard.
 *
 * Official billing baseline verified 2026-11-30:
 * https://developers.cloudflare.com/r2/pricing/
 */

export const R2_PRICING_CONFIG = Object.freeze({
  sourceUrl: "https://developers.cloudflare.com/r2/pricing/",
  verifiedDate: "2026-11-30",
  storageClass: "Standard",
  freeStorageGbMonth: 10,
  freeClassAOps: 1_000_000,
  freeClassBOps: 10_000_000,
  lockoutRatio: 0.8,
  overageStoragePerGbMonthUsd: 0.015,
  overageClassAPerMillionUsd: 4.5,
  overageClassBPerMillionUsd: 0.36,
});

const POLICY_KEY = "r2:policy:v1";
const BILLING_STALE_MS = 6 * 60 * 60 * 1000;
const POLICY_CACHE_TTL_MS = 30 * 1000;

export function currentBillingPeriod(now = Date.now()) {
  return new Date(now).toISOString().slice(0, 7);
}

export function calculateR2CostUsd(usage) {
  if (!usage || !usage.verified) return null;
  const s = Number(usage.storageGbMonth);
  const a = Number(usage.classAOps);
  const b = Number(usage.classBOps);
  if (!Number.isFinite(s) || !Number.isFinite(a) || !Number.isFinite(b)) return null;
  const sCost = Math.max(0, Math.ceil(s - R2_PRICING_CONFIG.freeStorageGbMonth)) * R2_PRICING_CONFIG.overageStoragePerGbMonthUsd;
  const aCost = Math.max(0, Math.ceil((a - R2_PRICING_CONFIG.freeClassAOps) / 1_000_000)) * R2_PRICING_CONFIG.overageClassAPerMillionUsd;
  const bCost = Math.max(0, Math.ceil((b - R2_PRICING_CONFIG.freeClassBOps) / 1_000_000)) * R2_PRICING_CONFIG.overageClassBPerMillionUsd;
  return Number((sCost + aCost + bCost).toFixed(4));
}

export function evaluateR2Usage(accountBilling, reservation = null, now = Date.now()) {
  const period = currentBillingPeriod(now);
  if (!accountBilling || accountBilling.verified !== true) {
    return { valid: false, code: "r2_usage_unavailable", reason: "当前账期的账号级计费用量尚未验证" };
  }
  if (accountBilling.period !== period) {
    return { valid: false, code: "r2_usage_stale_period", reason: "账号计费统计不是当前账期，暂停 R2 中转" };
  }
  const age = now - Number(accountBilling.updatedAt || 0);
  if (!Number.isFinite(age) || age < 0 || age > BILLING_STALE_MS) {
    return { valid: false, code: "r2_usage_stale", reason: "账号计费统计已过期，暂停 R2 中转" };
  }
  if ((accountBilling.storageClass || "Standard") !== "Standard") {
    return { valid: false, code: "r2_non_standard_storage", reason: "检测到非 Standard 存储类别，请核对官方计费规则" };
  }

  const resStorage = Number(reservation?.storageGbMonth || 0);
  const resA = Number(reservation?.classAOps || 0);
  const resB = Number(reservation?.classBOps || 0);

  const sVal = Number(accountBilling.storageGbMonth);
  const aVal = Number(accountBilling.classAOps);
  const bVal = Number(accountBilling.classBOps);
  if (!Number.isFinite(sVal) || !Number.isFinite(aVal) || !Number.isFinite(bVal)) {
    return { valid: false, code: "r2_usage_unavailable", reason: "账号计费指标缺失" };
  }

  const storageRatio = (sVal + resStorage) / R2_PRICING_CONFIG.freeStorageGbMonth;
  const classARatio = (aVal + resA) / R2_PRICING_CONFIG.freeClassAOps;
  const classBRatio = (bVal + resB) / R2_PRICING_CONFIG.freeClassBOps;

  const threshold = R2_PRICING_CONFIG.lockoutRatio;
  let triggeredMetric = "";
  if (storageRatio >= threshold) triggeredMetric = "storage";
  else if (classARatio >= threshold) triggeredMetric = "classA";
  else if (classBRatio >= threshold) triggeredMetric = "classB";

  return {
    valid: true,
    exceeded80: Boolean(triggeredMetric),
    triggeredMetric,
    ratios: {
      storageRatio,
      classARatio,
      classBRatio,
    },
    estimatedCostUsd: calculateR2CostUsd(accountBilling),
  };
}

export class R2QuotaGuard {
  /** @param {DurableObjectStorage} storage @param {(event: any) => void=} broadcastFn */
  constructor(storage, broadcastFn = () => {}) {
    this.storage = storage;
    this.broadcast = broadcastFn;
    this._cachedPolicy = null;
    this._cachedPolicyAt = 0;
  }

  /** @param {number=} now @returns {Promise<Record<string, any>>} */
  async getPolicy(now = Date.now()) {
    let policy = (this._cachedPolicy && Math.abs(now - this._cachedPolicyAt) < POLICY_CACHE_TTL_MS)
      ? this._cachedPolicy
      : /** @type {any} */ (await this.storage.get(POLICY_KEY));
    if (!policy) {
      policy = {
        schemaVersion: 1,
        defaultOffMigratedV19: true,
        enabled: false,
        locked: false,
        lockedReason: "",
        triggeredMetric: "",
        lockedPeriod: "",
        lockedAt: 0,
        accountBilling: null,
        inflightReservation: { storageGbMonth: 0, classAOps: 0, classBOps: 0 },
      };
      await this.storage.put(POLICY_KEY, policy);
    }
    this._cachedPolicy = policy;
    this._cachedPolicyAt = now;
    // Check if period rolled over while locked: clear lock flag, NEVER auto-enable!
    const period = currentBillingPeriod(now);
    if (policy.locked && policy.lockedPeriod && policy.lockedPeriod !== period) {
      const evalNext = evaluateR2Usage(policy.accountBilling, null, now);
      if (evalNext.valid && !evalNext.exceeded80) {
        policy = {
          ...policy,
          locked: false,
          lockedReason: "",
          triggeredMetric: "",
          lockedPeriod: "",
          lockedAt: 0,
          // MUST remain disabled until explicit manual re-enable!
          enabled: false,
        };
        await this.storage.put(POLICY_KEY, policy);
        this._cachedPolicy = policy;
        this._cachedPolicyAt = now;
      }
    }
    return policy;
  }

  /**
   * Check whether an R2 data-plane operation is permitted, and if >=80% is reached,
   * atomically lock R2 and notify clients.
   */
  async checkDataPlane(reservation = null, now = Date.now()) {
    const policy = await this.getPolicy(now);
    if (!policy.enabled) {
      return {
        allowed: false,
        code: policy.locked ? "r2_quota_80_locked" : "r2_disabled",
        message: policy.locked ? policy.lockedReason : "R2 云端中转当前已关闭",
        policy,
      };
    }
    const totalRes = {
      storageGbMonth: Number(policy.inflightReservation?.storageGbMonth || 0) + Number(reservation?.storageGbMonth || 0),
      classAOps: Number(policy.inflightReservation?.classAOps || 0) + Number(reservation?.classAOps || 0),
      classBOps: Number(policy.inflightReservation?.classBOps || 0) + Number(reservation?.classBOps || 0),
    };
    const evalRes = evaluateR2Usage(policy.accountBilling, totalRes, now);
    if (!evalRes.valid) {
      return {
        allowed: false,
        code: evalRes.code,
        message: evalRes.reason,
        policy,
      };
    }
    if (evalRes.exceeded80) {
      const updated = {
        ...policy,
        enabled: false,
        locked: true,
        triggeredMetric: evalRes.triggeredMetric,
        lockedPeriod: currentBillingPeriod(now),
        lockedAt: now,
        lockedReason: `R2 ${evalRes.triggeredMetric} 已达到免费额度 80%，后端已自动停用 R2（保留 P2P 信令）`,
      };
      await this.storage.put(POLICY_KEY, updated);
      this._cachedPolicy = updated;
      this._cachedPolicyAt = now;
      this.broadcast({ type: "r2-policy-changed", policy: updated });
      return {
        allowed: false,
        code: "r2_quota_80_locked",
        message: updated.lockedReason,
        policy: updated,
      };
    }
    return { allowed: true, policy, evaluation: evalRes };
  }

  async updatePolicy(patch, now = Date.now()) {
    const policy = await this.getPolicy(now);
    const next = { ...policy };
    if (patch.accountBilling !== undefined) {
      next.accountBilling = patch.accountBilling;
    }
    const evalRes = evaluateR2Usage(next.accountBilling, next.inflightReservation, now);
    const period = currentBillingPeriod(now);

    if (evalRes.valid && evalRes.exceeded80) {
      next.enabled = false;
      next.locked = true;
      next.triggeredMetric = evalRes.triggeredMetric;
      next.lockedPeriod = period;
      next.lockedAt = now;
      next.lockedReason = `R2 ${evalRes.triggeredMetric} 已达到免费额度 80%，后端已自动停用 R2`;
      await this.storage.put(POLICY_KEY, next);
      this._cachedPolicy = next;
      this._cachedPolicyAt = now;
      this.broadcast({ type: "r2-policy-changed", policy: next });
      return { ok: patch.enabled !== true, rejectedLock: patch.enabled === true, policy: next };
    }

    if (next.locked && next.lockedPeriod && next.lockedPeriod !== period && evalRes.valid && !evalRes.exceeded80) {
      next.locked = false;
      next.lockedReason = "";
      next.triggeredMetric = "";
      next.lockedPeriod = "";
      next.lockedAt = 0;
      next.enabled = false;
    }

    if (next.locked && next.lockedPeriod === period && patch.enabled === true) {
      return { ok: false, rejectedLock: true, code: "r2_quota_80_locked", policy: next };
    }

    if (patch.enabled === true) {
      if (!evalRes.valid) {
        return { ok: false, code: evalRes.code, message: evalRes.reason, policy: next };
      }
      next.locked = false;
      next.lockedReason = "";
      next.triggeredMetric = "";
      next.lockedPeriod = "";
      next.enabled = true;
    } else if (patch.enabled === false) {
      next.enabled = false;
    }

    await this.storage.put(POLICY_KEY, next);
    this._cachedPolicy = next;
    this._cachedPolicyAt = now;
    this.broadcast({ type: "r2-policy-changed", policy: next });
    return { ok: true, policy: next };
  }
}
