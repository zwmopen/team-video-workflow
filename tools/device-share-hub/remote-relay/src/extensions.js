/**
 * Modular extensions for WorkspaceRelayCore:
 * 1. Multi-recipient shared-blob batch transfers (`POST /v1/transfers/batch`, `PUT /v1/batches/:id/objects/:i`, `POST /v1/batches/:id/commit`) with R2 refcounting.
 * 2. Traffic & R2 cost monitoring (`GET /v1/stats`, `POST /v1/stats/channel`).
 * 3. Authenticated Remote Online Album (`PUT/GET /v1/catalog`, `/v1/catalog/thumbs/:key`, `/v1/catalog/pull`, `/v1/catalog/pulls/...`, `/v1/catalog/use-work`, `/v1/catalog/events`).
 */

export const MAX_BATCH_RECIPIENTS = 32;
export const CATALOG_PULL_TTL_MS = 10 * 60 * 1000;
export const MAX_CATALOG_THUMBS = 1_200;
export const R2_FREE_STORAGE_GB_MONTH = 10;
export const R2_FREE_CLASS_A_OPS = 1_000_000;
export const R2_FREE_CLASS_B_OPS = 10_000_000;

/** @param {string} rangeHeader @param {number} totalSize */
export function parseByteRange(rangeHeader, totalSize) {
  if (!rangeHeader || !Number.isSafeInteger(totalSize) || totalSize <= 0) return null;
  const m = /^bytes=(\d*)-(\d*)$/i.exec(rangeHeader.trim());
  if (!m) return null;
  let start = m[1] === "" ? null : Number(m[1]);
  let end = m[2] === "" ? null : Number(m[2]);
  if (start === null && end === null) return null;
  if (start === null) {
    const suffixLen = Number(end);
    if (!Number.isSafeInteger(suffixLen) || suffixLen <= 0) return null;
    start = Math.max(0, totalSize - suffixLen);
    end = totalSize - 1;
  } else {
    if (!Number.isSafeInteger(start) || start < 0 || start >= totalSize) return { invalid: true };
    if (end === null || end >= totalSize) end = totalSize - 1;
    if (!Number.isSafeInteger(end) || end < start) return { invalid: true };
  }
  return { offset: start, length: end - start + 1, start, end };
}

/** @param {Response} response @param {{ REMOTE_OBJECTS: R2Bucket }} env @param {Request=} request */
export async function materializeR2WithRange(response, env, request) {
  const key = response.headers.get("X-Relay-R2-Key");
  if (!key) return response;
  const sha = response.headers.get("X-Object-Sha256") || response.headers.get("X-Cipher-Sha256") || "";
  const contentType = response.headers.get("X-Relay-Content-Type") || "application/octet-stream";
  const catRev = response.headers.get("X-Catalog-Revision");
  const catUpdated = response.headers.get("X-Catalog-Updated-At");
  const extraHeaders = {};
  if (catRev) extraHeaders["X-Catalog-Revision"] = catRev;
  if (catUpdated) extraHeaders["X-Catalog-Updated-At"] = catUpdated;

  const rangeHeader = request?.headers?.get("Range");
  if (rangeHeader) {
    const head = await env.REMOTE_OBJECTS.head(key);
    if (!head) {
      return new Response(JSON.stringify({ ok: false, code: "object_expired", message: "远程临时文件已过期" }), {
        status: 410,
        headers: { "Content-Type": "application/json; charset=utf-8" },
      });
    }
    const parsed = parseByteRange(rangeHeader, head.size);
    if (parsed && "invalid" in parsed && parsed.invalid) {
      return new Response("Range Not Satisfiable", {
        status: 416,
        headers: { "Content-Range": `bytes */${head.size}` },
      });
    }
    if (parsed && !("invalid" in parsed)) {
      const part = await env.REMOTE_OBJECTS.get(key, {
        range: { offset: parsed.offset, length: parsed.length },
      });
      if (!part) {
        return new Response(JSON.stringify({ ok: false, code: "object_expired", message: "远程临时文件已过期" }), {
          status: 410,
          headers: { "Content-Type": "application/json; charset=utf-8" },
        });
      }
      return new Response(part.body, {
        status: 206,
        headers: {
          "Content-Type": contentType,
          "Content-Length": String(parsed.length),
          "Content-Range": `bytes ${parsed.start}-${parsed.end}/${head.size}`,
          "Accept-Ranges": "bytes",
          "X-Object-Sha256": sha,
          "X-Cipher-Sha256": sha,
          "Cache-Control": "private, no-store",
          ...extraHeaders,
        },
      });
    }
  }

  const object = await env.REMOTE_OBJECTS.get(key);
  if (!object) {
    return new Response(JSON.stringify({ ok: false, code: "object_expired", message: "远程临时文件已过期" }), {
      status: 410,
      headers: { "Content-Type": "application/json; charset=utf-8" },
    });
  }
  return new Response(object.body, {
    status: 200,
    headers: {
      "Content-Type": contentType,
      "Content-Length": String(object.size),
      "Accept-Ranges": "bytes",
      "X-Object-Sha256": sha,
      "X-Cipher-Sha256": sha,
      "Cache-Control": "private, no-store",
      ...extraHeaders,
    },
  });
}

export function batchObjectKey(workspaceId, batchId, index) {
  return `${workspaceId}/blobs/${batchId}/${String(index).padStart(6, "0")}.bin`;
}

export function catalogManifestKey(workspaceId) {
  return `${workspaceId}/catalog/manifest.json`;
}

export function catalogThumbKey(workspaceId, thumbKey) {
  return `${workspaceId}/catalog/thumbs/${thumbKey}.jpg`;
}

export function catalogPullKey(workspaceId, pullId) {
  return `${workspaceId}/pulls/${pullId}.bin`;
}

export function safeThumbKey(value) {
  return typeof value === "string" && /^[A-Za-z0-9._-]{4,96}$/.test(value) ? value : null;
}

export function safeFileName(value) {
  if (typeof value !== "string") return null;
  const trimmed = value.trim();
  if (!trimmed || trimmed.length > 260 || trimmed.includes("..") || trimmed.includes("\0") || /^[A-Za-z]:/.test(trimmed)) {
    return null;
  }
  return trimmed;
}

function todayKey(now = Date.now()) {
  return new Date(now).toISOString().slice(0, 10);
}

function monthKey(now = Date.now()) {
  return new Date(now).toISOString().slice(0, 7);
}

/** @param {DurableObjectState} ctx @param {Record<string, number>} delta @param {{ deviceId?: string, deviceName?: string }=} deviceInfo */
export async function bumpStats(ctx, delta, deviceInfo = null) {
  const now = Date.now();
  const dKey = `stats:day:${todayKey(now)}`;
  const mKey = `stats:month:${monthKey(now)}`;
  const day = /** @type {Record<string, number>} */ ((await ctx.storage.get(dKey)) || {});
  const month = /** @type {Record<string, number>} */ ((await ctx.storage.get(mKey)) || {});
  for (const [k, v] of Object.entries(delta)) {
    if (typeof v !== "number" || !Number.isFinite(v)) continue;
    day[k] = Math.max(0, (Number(day[k]) || 0) + v);
    month[k] = Math.max(0, (Number(month[k]) || 0) + v);
  }
  const puts = [ctx.storage.put(dKey, day), ctx.storage.put(mKey, month)];
  const devId = deviceInfo && typeof deviceInfo.deviceId === "string" ? deviceInfo.deviceId.trim() : "";
  if (devId) {
    const devDayKey = `stats:devices:day:${todayKey(now)}`;
    const devMonthKey = `stats:devices:month:${monthKey(now)}`;
    const devDayMap = /** @type {Record<string, any>} */ ((await ctx.storage.get(devDayKey)) || {});
    const devMonthMap = /** @type {Record<string, any>} */ ((await ctx.storage.get(devMonthKey)) || {});
    const devName = (deviceInfo.deviceName && String(deviceInfo.deviceName).trim()) || devId;
    for (const map of [devDayMap, devMonthMap]) {
      const entry = map[devId] && typeof map[devId] === "object" ? map[devId] : { deviceId: devId };
      entry.deviceId = devId;
      if (devName) entry.deviceName = devName;
      for (const field of ["bytes", "r2Bytes", "lanBytes", "usbBytes", "p2pBytes", "objects", "transfers"]) {
        const val = delta[field];
        if (typeof val === "number" && Number.isFinite(val)) {
          entry[field] = Math.max(0, (Number(entry[field]) || 0) + val);
        }
      }
      entry.lastActiveAt = now;
      map[devId] = entry;
    }
    puts.push(ctx.storage.put(devDayKey, devDayMap), ctx.storage.put(devMonthKey, devMonthMap));
  }
  await Promise.all(puts);
}

/** @param {DurableObjectState} ctx @param {number} objDelta @param {number} bytesDelta */
export async function adjustR2Active(ctx, objDelta, bytesDelta) {
  const cur = /** @type {{ objects?: number, bytes?: number }} */ (
    (await ctx.storage.get("stats:r2Active")) || { objects: 0, bytes: 0 }
  );
  const next = {
    objects: Math.max(0, (Number(cur.objects) || 0) + objDelta),
    bytes: Math.max(0, (Number(cur.bytes) || 0) + bytesDelta),
  };
  await ctx.storage.put("stats:r2Active", next);
}

/** @param {DurableObjectState} ctx @param {string|null} selectedMonth @param {any=} r2Policy */
export async function buildStatsPayload(ctx, selectedMonth = null, r2Policy = null) {
  const now = Date.now();
  const period = selectedMonth ?? monthKey(now);
  const day = /** @type {Record<string, number>} */ (
    (await ctx.storage.get(`stats:day:${todayKey(now)}`)) || {}
  );
  const month = /** @type {Record<string, number>} */ (
    (await ctx.storage.get(`stats:month:${period}`)) || null
  );
  const r2Active = /** @type {{ objects?: number, bytes?: number }} */ (
    (await ctx.storage.get("stats:r2Active")) || { objects: 0, bytes: 0 }
  );
  const catalogMeta = /** @type {{ sizeBytes?: number } | null} */ (
    (await ctx.storage.get("catalog:meta")) || null
  );
  const activeBytes = Number(r2Active.bytes || 0) + Number(catalogMeta?.sizeBytes || 0);
  const activeObjects = Number(r2Active.objects || 0) + (catalogMeta ? 1 : 0);

  const devDayMap = /** @type {Record<string, any>} */ (
    (await ctx.storage.get(`stats:devices:day:${todayKey(now)}`)) || {}
  );
  const devMonthMap = /** @type {Record<string, any>} */ (
    (await ctx.storage.get(`stats:devices:month:${period}`)) || {}
  );
  const allDevIds = new Set(Object.keys(devMonthMap));
  if (period === monthKey(now)) {
    for (const id of Object.keys(devDayMap)) allDevIds.add(id);
  }
  const devices = [...allDevIds]
    .map((id) => {
      const d = devDayMap[id] || {};
      const m = devMonthMap[id] || {};
      return {
        deviceId: id,
        deviceName: String(m.deviceName || d.deviceName || id),
        todayBytes: Number(d.bytes || 0),
        todayObjects: Number(d.objects || 0),
        todayR2Bytes: Number(d.r2Bytes || 0),
        todayLanBytes: Number(d.lanBytes || 0),
        monthBytes: Number(m.bytes || 0),
        monthObjects: Number(m.objects || 0),
        monthR2Bytes: Number(m.r2Bytes || 0),
        monthLanBytes: Number(m.lanBytes || 0),
        monthUsbBytes: Number(m.usbBytes || 0),
        monthP2pBytes: Number(m.p2pBytes || 0),
        lastActiveAt: Number(m.lastActiveAt || d.lastActiveAt || 0),
      };
    })
    .sort((a, b) => b.monthBytes - a.monthBytes);

  return {
    dayKey: todayKey(now),
    monthKey: period,
    today: {
      transfers: Number(day.transfers || 0),
      objects: Number(day.objects || 0),
      bytes: Number(day.bytes || 0),
      r2Bytes: Number(day.r2Bytes || 0),
      p2pBytes: Number(day.p2pBytes || 0),
      lanBytes: Number(day.lanBytes || 0),
      usbBytes: Number(day.usbBytes || 0),
    },
    month: month ? {
      transfers: Number(month.transfers || 0),
      objects: Number(month.objects || 0),
      bytes: Number(month.bytes || 0),
      r2Bytes: Number(month.r2Bytes || 0),
      p2pBytes: Number(month.p2pBytes || 0),
      lanBytes: Number(month.lanBytes || 0),
      usbBytes: Number(month.usbBytes || 0),
      classAOpsEst: Number(month.classAOps || 0),
      classBOpsEst: Number(month.classBOps || 0),
      p2pAttempts: Number(month.p2pAttempts || 0),
      p2pConnected: Number(month.p2pConnected || 0),
      r2FallbackCount: Number(month.r2FallbackCount || 0),
    } : null,
    r2: {
      activeObjects,
      activeBytes,
      egressFreeNote: "R2 出站下载流量免费（不按 GB 计费）",
      quotas: {
        storageLimitGbMonth: R2_FREE_STORAGE_GB_MONTH,
        storageUsageRatio: r2Policy?.ratios?.storageRatio ?? null,
        classALimit: R2_FREE_CLASS_A_OPS,
        classAUsageRatio: r2Policy?.ratios?.classARatio ?? null,
        classBLimit: R2_FREE_CLASS_B_OPS,
        classBUsageRatio: r2Policy?.ratios?.classBRatio ?? null,
      },
      estimatedCostUsd: r2Policy?.estimatedCostUsd ?? null,
      isEstimate: true,
      billingNote: r2Policy?.billingNote || "当前仅有项目用量。账号级账期统计尚未验证。",
      warnings: r2Policy?.lockedReason ? [r2Policy.lockedReason] : [],
      quotaAlert80: Boolean(r2Policy?.locked),
    },
    devices,
  };
}
