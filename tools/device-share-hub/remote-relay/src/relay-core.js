import { CatalogPullIndex } from "./catalog-pull-index.js";
import { TimedExpiryIndex, TransferIndex } from "./expiry-index.js";
import { P2PSessionIndex } from "./p2p-session-index.js";
import { R2QuotaGuard, evaluateR2Usage, R2_PRICING_CONFIG } from "./r2-quota-guard.js";
import {
  MAX_BATCH_RECIPIENTS,
  CATALOG_PULL_TTL_MS,
  MAX_CATALOG_THUMBS,
  batchObjectKey,
  catalogManifestKey,
  catalogThumbKey,
  catalogPullKey,
  safeThumbKey,
  safeFileName,
  bumpStats,
  adjustR2Active,
  buildStatsPayload,
} from "./extensions.js";

const MAX_CLOCK_SKEW_MS = 5 * 60 * 1000;
const CHALLENGE_TTL_MS = 5 * 60 * 1000;
const SESSION_TTL_MS = 24 * 60 * 60 * 1000;
const MAX_TRANSFER_TTL_MS = 24 * 60 * 60 * 1000;
const P2P_SESSION_TTL_MS = 2 * 60 * 1000;
const MAX_P2P_SIGNALS = 128;
const MAX_P2P_SIGNAL_BYTES = 64 * 1024;
const MAX_OBJECTS = 1_000;
const MAX_TRANSFER_BYTES = 20 * 1024 * 1024 * 1024;

/** @typedef {{ REMOTE_OBJECTS: R2Bucket }} Env */

/** @param {string} method @param {string} path */
export function usesR2DataPlane(method, path) {
  if (method === "GET" && path === "/v1/inbox") return true;
  if (path === "/v1/catalog" && ["GET", "PUT"].includes(method)) return true;
  if (path.startsWith("/v1/catalog/thumbs/") && ["GET", "PUT"].includes(method)) return true;
  if (path === "/v1/catalog/pull" && method === "POST") return true;
  if (path === "/v1/catalog/pulls/pending" && method === "GET") return true;
  if (/^\/v1\/catalog\/pulls\/[^/]+\/file$/.test(path) && ["PUT", "GET"].includes(method)) return true;
  if (method === "POST" && /^\/v1\/transfers(?:\/batch|\/[^/]+\/commit)?$/.test(path)) return true;
  if (method === "POST" && /^\/v1\/batches\/[^/]+\/commit$/.test(path)) return true;
  return ["PUT", "GET"].includes(method) && /^\/v1\/(?:transfers|batches)\/[^/]+\/objects\/\d+$/.test(path);
}

export function r2UsageUnavailable() {
  return problem(503, "r2_usage_unavailable", "R2 已关闭：当前账期的账号级计费用量尚未验证");
}

export function configureRelayHibernation(ctx) {
  if (
    ctx &&
    typeof ctx.setWebSocketAutoResponse === "function" &&
    typeof WebSocketRequestResponsePair === "function"
  ) {
    ctx.setWebSocketAutoResponse(new WebSocketRequestResponsePair("ping", "pong"));
    return true;
  }
  return false;
}

export class WorkspaceRelayCore {
  /** @param {DurableObjectState} ctx @param {Env} env
   * @param {(() => boolean) | null} allowR2DataPlane Used by in-memory legacy protocol test fixtures.
   */
  constructor(ctx, env, allowR2DataPlane = null) {
    this.allowR2DataPlane = allowR2DataPlane;
    this.ctx = ctx;
    this.env = env;
    this.catalogPullIndex = new CatalogPullIndex(ctx.storage);
    this.p2pSessionIndex = new P2PSessionIndex(ctx.storage, value => this.publicP2PSession(value));
    this.challengeIndex = new TimedExpiryIndex(ctx.storage, "challenge:", "idx:chal:v1:", v => v?.expiresAt);
    this.sessionIndex = new TimedExpiryIndex(ctx.storage, "session:", "idx:sess:v1:", v => v?.expiresAt);
    this.presenceIndex = new TimedExpiryIndex(ctx.storage, "presence:", "idx:pres:v1:", v => Number(v?.seenAt || 0) + 60_000);
    this.transferIndex = new TransferIndex(ctx.storage);
    this.r2QuotaGuard = new R2QuotaGuard(ctx.storage, event => this.broadcast(event));
    this._sessionCache = new Map();
    this._memberCache = new Map();
    this._useEventsEmpty = null;
    this._pendingPullsEmpty = null;
  }

  async fetch(request) {
    try {
      const url = new URL(request.url);
      const method = request.method.toUpperCase();

      if (method === "POST" && url.pathname === "/v1/workspaces/register") {
        return await this.registerWorkspace(request);
      }
      if (method === "POST" && url.pathname === "/v1/challenges") {
        return await this.createChallenge(request);
      }
      if (method === "POST" && url.pathname === "/v1/sessions") {
        return await this.createSession(request);
      }

      const session = await this.authenticate(request);
      if (!session) {
        return problem(401, "unauthorized", "设备身份验证已失效，请回到已登记电脑附近重新授权");
      }

      if (usesR2DataPlane(method, url.pathname)) {
        if (typeof this.allowR2DataPlane === "function") {
          if (!this.allowR2DataPlane()) return r2UsageUnavailable();
        } else {
          const check = await this.r2QuotaGuard.checkDataPlane();
          if (!check.allowed) {
            return problem(503, check.code || "r2_usage_unavailable", check.message || "R2 当前不可用");
          }
        }
      }

      if (url.pathname === "/v1/r2/policy") {
        if (method === "GET") {
          const policy = await this.r2QuotaGuard.getPolicy();
          const evalRes = evaluateR2Usage(policy.accountBilling, policy.inflightReservation);
          return json({ ok: true, pricing: R2_PRICING_CONFIG, policy, evaluation: evalRes });
        }
        if (method === "POST") {
          if (session.role !== "admin") return problem(403, "admin_required", "只有管理电脑可以更改 R2 策略");
          const body = await readJson(request);
          if (!body || typeof body !== "object") return problem(400, "invalid_policy", "R2 策略格式无效");
          const res = await this.r2QuotaGuard.updatePolicy(body);
          return json(res, res.ok ? 200 : (res.rejectedLock ? 409 : 400));
        }
      }

      if (method === "GET" && url.pathname === "/v1/socket") {
        return this.openSocket(request, session);
      }
      if (method === "GET" && url.pathname === "/v1/devices") {
        return this.listDevices(session);
      }
      if (method === "POST" && url.pathname === "/v1/presence") {
        return await this.heartbeat(session, await readJson(request));
      }
      if (method === "GET" && url.pathname === "/v1/inbox") {
        return await this.listTransfers(session, true);
      }
      if (method === "GET" && url.pathname === "/v1/outbox") {
        return await this.listTransfers(session, false);
      }
      if (method === "POST" && url.pathname === "/v1/p2p/sessions") {
        return await this.createP2PSession(request, session);
      }
      if (method === "GET" && url.pathname === "/v1/p2p/sessions") {
        return await this.listP2PSessions(session);
      }
      const p2pMatch = url.pathname.match(
        /^\/v1\/p2p\/sessions\/([A-Za-z0-9_-]+)(?:\/(signals|close))?$/,
      );
      if (p2pMatch && method === "GET" && !p2pMatch[2]) {
        return await this.getP2PSession(session, p2pMatch[1]);
      }
      if (p2pMatch && method === "POST" && p2pMatch[2] === "signals") {
        return await this.addP2PSignal(request, session, p2pMatch[1]);
      }
      if (p2pMatch && method === "POST" && p2pMatch[2] === "close") {
        await discardRequestBody(request);
        return await this.closeP2PSession(session, p2pMatch[1], "closed");
      }
      const deviceMatch = url.pathname.match(
        /^\/v1\/devices\/([A-Za-z0-9_-]+)\/(remote|revoke)$/,
      );
      if (deviceMatch && method === "POST" && deviceMatch[2] === "remote") {
        return await this.setRemoteAllowed(request, session, deviceMatch[1]);
      }
      if (deviceMatch && method === "POST" && deviceMatch[2] === "revoke") {
        await discardRequestBody(request);
        return await this.revokeDevice(session, deviceMatch[1]);
      }
      if (method === "POST" && url.pathname === "/v1/transfers") {
        return await this.createTransfer(request, session);
      }
      if (method === "POST" && url.pathname === "/v1/transfers/batch") {
        return await this.createBatchTransfer(request, session);
      }

      const batchObjMatch = url.pathname.match(/^\/v1\/batches\/([A-Za-z0-9_-]+)\/objects\/(\d+)$/);
      if (batchObjMatch && method === "PUT") {
        return await this.uploadBatchObject(request, session, batchObjMatch[1], Number(batchObjMatch[2]));
      }
      const batchCommitMatch = url.pathname.match(/^\/v1\/batches\/([A-Za-z0-9_-]+)\/commit$/);
      if (batchCommitMatch && method === "POST") {
        await discardRequestBody(request);
        return await this.commitBatchTransfer(session, batchCommitMatch[1]);
      }

      if (method === "GET" && url.pathname === "/v1/stats") {
        return await this.getStats(url.searchParams.get("month"));
      }
      if (method === "POST" && url.pathname === "/v1/stats/channel") {
        return await this.recordChannelStats(request, session);
      }

      if (url.pathname === "/v1/catalog") {
        if (method === "PUT") return await this.putCatalogManifest(request, session);
        if (method === "GET") return await this.getCatalogManifest(session);
      }
      const thumbMatch = url.pathname.match(/^\/v1\/catalog\/thumbs\/([A-Za-z0-9._-]+)$/);
      if (thumbMatch) {
        if (method === "PUT") return await this.putCatalogThumb(request, session, thumbMatch[1]);
        if (method === "GET") return await this.getCatalogThumb(session, thumbMatch[1]);
      }
      if (method === "POST" && url.pathname === "/v1/catalog/pull") {
        return await this.requestCatalogPull(request, session);
      }
      if (method === "GET" && url.pathname === "/v1/catalog/pulls/pending") {
        return await this.listPendingCatalogPulls(session);
      }
      const pullMatch = url.pathname.match(/^\/v1\/catalog\/pulls\/([A-Za-z0-9_-]+)\/(file|ack)$/);
      if (pullMatch) {
        if (pullMatch[2] === "file" && method === "PUT") {
          return await this.uploadCatalogPullFile(request, session, pullMatch[1]);
        }
        if (pullMatch[2] === "file" && method === "GET") {
          return await this.downloadCatalogPullFile(session, pullMatch[1]);
        }
        if (pullMatch[2] === "ack" && method === "POST") {
          await discardRequestBody(request);
          return await this.ackCatalogPull(session, pullMatch[1]);
        }
      }
      if (method === "POST" && url.pathname === "/v1/catalog/use-work") {
        return await this.recordCatalogWorkUsed(request, session);
      }
      if (method === "GET" && url.pathname === "/v1/catalog/events") {
        return await this.listCatalogEvents(session);
      }

      const objectMatch = url.pathname.match(/^\/v1\/transfers\/([A-Za-z0-9_-]+)\/objects\/(\d+)$/);
      if (objectMatch && method === "PUT") {
        return await this.uploadObject(request, session, objectMatch[1], Number(objectMatch[2]));
      }
      if (objectMatch && method === "GET") {
        return await this.downloadObject(session, objectMatch[1], Number(objectMatch[2]));
      }

      const transferMatch = url.pathname.match(/^\/v1\/transfers\/([A-Za-z0-9_-]+)(?:\/(commit|ack|cancel))?$/);
      if (transferMatch && method === "GET" && !transferMatch[2]) {
        return await this.getTransfer(session, transferMatch[1]);
      }
      if (transferMatch && method === "POST" && transferMatch[2] === "commit") {
        await discardRequestBody(request);
        return await this.commitTransfer(session, transferMatch[1]);
      }
      if (transferMatch && method === "POST" && transferMatch[2] === "ack") {
        await discardRequestBody(request);
        return await this.ackTransfer(session, transferMatch[1]);
      }
      if (transferMatch && method === "POST" && transferMatch[2] === "cancel") {
        await discardRequestBody(request);
        return await this.cancelTransfer(session, transferMatch[1]);
      }

      return problem(404, "not_found", "远程服务没有这个入口");
    } catch (error) {
      console.error(JSON.stringify({ level: "error", event: "relay_request_failed", ...safeError(error) }));
      return problem(500, "internal_error", "远程服务暂时不可用，请稍后重试");
    }
  }

  async registerWorkspace(request) {
    const body = await readJson(request);
    const certificate = body?.certificate;
    if (!validCertificate(certificate) || certificate.role !== "admin") {
      return problem(400, "invalid_certificate", "电脑管理身份格式无效");
    }
    if (
      !(await verifyEs256(
        certificate.signingPublicKey,
        canonicalBytes(certificate),
        body.certificateSignature,
      ))
    ) {
      return problem(403, "invalid_signature", "电脑管理身份签名无效");
    }

    const existing = await this.getStored("workspace");
    const fingerprint = await publicKeyFingerprint(certificate.signingPublicKey);
    if (certificate.workspaceId !== workspaceIdForFingerprint(fingerprint)) {
      return problem(400, "invalid_workspace_id", "工作区身份必须由电脑管理公钥生成");
    }
    if (existing && existing.adminKeyFingerprint !== fingerprint) {
      return problem(409, "workspace_conflict", "这个工作区已经由另一台管理电脑建立");
    }

    const workspace = {
      workspaceId: certificate.workspaceId,
      adminDeviceId: certificate.deviceId,
      adminSigningPublicKey: certificate.signingPublicKey,
      adminAgreementPublicKey: certificate.agreementPublicKey,
      adminKeyFingerprint: fingerprint,
      createdAt: existing?.createdAt || Date.now(),
      certificateSerial: certificate.serial,
    };
    await this.putStored("workspace", workspace);
    await this.putStored(`member:${certificate.deviceId}`, {
      certificate,
      certificateSignature: body.certificateSignature,
      revokedAt: null,
      channels: { remote: true },
    });
    return json({ ok: true, workspaceId: certificate.workspaceId, adminKeyFingerprint: fingerprint }, 201);
  }

  async createChallenge(request) {
    const body = await readJson(request);
    if (!validId(body?.workspaceId) || !validId(body?.deviceId)) {
      return problem(400, "invalid_device", "设备身份无效");
    }
    const challengeId = randomId(18);
    const challenge = {
      version: 1,
      workspaceId: body.workspaceId,
      deviceId: body.deviceId,
      challengeId,
      nonce: randomId(32),
      expiresAt: Date.now() + CHALLENGE_TTL_MS,
    };
    await this.putStored(`challenge:${challengeId}`, challenge);
    await this.scheduleCleanup(challenge.expiresAt);
    return json(challenge, 201);
  }

  async createSession(request) {
    const body = await readJson(request);
    const certificate = body?.certificate;
    const workspace = await this.getStored("workspace");
    if (!workspace) return problem(404, "workspace_missing", "设备组尚未在电脑上建立");
    if (!validCertificate(certificate) || certificate.workspaceId !== workspace.workspaceId) {
      return problem(400, "invalid_certificate", "设备凭证格式无效");
    }
    if (certificate.expiresAt <= Date.now() - MAX_CLOCK_SKEW_MS) {
      return problem(403, "certificate_expired", "设备凭证已过期");
    }

    if (
      certificate.role === "admin" &&
      (certificate.deviceId !== workspace.adminDeviceId ||
        (await publicKeyFingerprint(certificate.signingPublicKey)) !==
          workspace.adminKeyFingerprint)
    ) {
      return problem(403, "admin_identity_mismatch", "管理电脑身份与设备组根身份不一致");
    }
    const issuerKey = workspace.adminSigningPublicKey;
    if (
      !(await verifyEs256(
        issuerKey,
        canonicalBytes(certificate),
        body.certificateSignature,
      ))
    ) {
      return problem(403, "invalid_certificate_signature", "设备凭证不是由这台管理电脑签发");
    }

    const member = await this.getStored(`member:${certificate.deviceId}`);
    if (member?.revokedAt) {
      return problem(403, "device_revoked", "这台设备的传送权限已被电脑撤销");
    }
    if (member?.channels?.remote === false) {
      return problem(403, "remote_disabled", "这台设备的远程传送已关闭");
    }
    if (member && member.certificate.serial > certificate.serial) {
      return problem(403, "certificate_superseded", "设备凭证已被更新，请重新连接电脑");
    }

    const challenge = await this.getStored(`challenge:${body.challengeId}`);
    if (
      !challenge ||
      challenge.deviceId !== certificate.deviceId ||
      challenge.workspaceId !== certificate.workspaceId ||
      challenge.expiresAt < Date.now()
    ) {
      return problem(403, "challenge_expired", "身份验证请求已过期，请重试");
    }
    if (
      !(await verifyEs256(
        certificate.signingPublicKey,
        canonicalBytes(challenge),
        body.challengeSignature,
      ))
    ) {
      return problem(403, "challenge_signature_invalid", "设备未能证明自己的身份");
    }

    await this.deleteStored(`challenge:${body.challengeId}`);
    await this.putStored(`member:${certificate.deviceId}`, {
      certificate,
      certificateSignature: body.certificateSignature,
      revokedAt: null,
      channels: member?.channels || { remote: true },
    });

    const token = randomId(32);
    const tokenHash = await sha256Hex(new TextEncoder().encode(token));
    const session = {
      deviceId: certificate.deviceId,
      workspaceId: certificate.workspaceId,
      role: certificate.role,
      tokenHash,
      expiresAt: Date.now() + SESSION_TTL_MS,
    };
    await this.putStored(`session:${tokenHash}`, session);
    await this.scheduleCleanup(session.expiresAt);
    return json({ token, expiresAt: session.expiresAt, deviceId: session.deviceId }, 201);
  }

  async authenticate(request) {
    const authorization = request.headers.get("Authorization") || "";
    if (!authorization.startsWith("Bearer ")) return null;
    const token = authorization.slice(7);
    if (!token || token.length > 256) return null;
    const tokenHash = await sha256Hex(new TextEncoder().encode(token));
    let session = this._sessionCache.get(tokenHash);
    if (session === undefined) {
      session = await this.getStored(`session:${tokenHash}`);
      if (session) {
        if (this._sessionCache.size > 256) this._sessionCache.clear();
        this._sessionCache.set(tokenHash, session);
      }
    }
    if (!session) return null;
    if (session.expiresAt < Date.now()) {
      this._sessionCache.delete(tokenHash);
      await this.deleteStored(`session:${tokenHash}`);
      return null;
    }
    let member = this._memberCache.get(session.deviceId);
    if (member === undefined) {
      member = await this.getStored(`member:${session.deviceId}`);
      if (member) {
        if (this._memberCache.size > 256) this._memberCache.clear();
        this._memberCache.set(session.deviceId, member);
      }
    }
    if (!member || member.revokedAt || member.channels?.remote === false) return null;
    return session;
  }

  openSocket(request, session) {
    if (request.headers.get("Upgrade")?.toLowerCase() !== "websocket") {
      return problem(426, "websocket_required", "此入口需要远程在线连接");
    }
    const pair = new WebSocketPair();
    const [client, server] = Object.values(pair);
    server.serializeAttachment({ deviceId: session.deviceId, connectedAt: Date.now() });
    this.ctx.acceptWebSocket(server);
    server.send(JSON.stringify({ type: "ready", deviceId: session.deviceId }));
    this.broadcast({ type: "device-online", deviceId: session.deviceId }, session.deviceId);
    return new Response(null, { status: 101, webSocket: client });
  }

  async listDevices(session) {
    const members = await this.listStored("member:");
    const socketOnline = new Set(
      this.ctx.getWebSockets().map((socket) => socket.deserializeAttachment()?.deviceId).filter(Boolean),
    );
    const presence = await this.listStored("presence:");
    const now = Date.now();
    const devices = [];
    for (const [memberKey, value] of members.entries()) {
      // A legacy or interrupted enrollment must not take down the whole
      // presence list. Keep the malformed record for later repair, but let
      // valid devices continue to appear and receive work.
      if (!value?.certificate ||
          typeof value.certificate.deviceId !== "string" ||
          !value.certificate.signingPublicKey ||
          !value.certificate.agreementPublicKey) {
        console.error(JSON.stringify({
          level: "warn",
          event: "invalid_member_skipped",
          memberKey,
        }));
        continue;
      }
      const presenceState = presence.get(`presence:${value.certificate.deviceId}`) || {};
      const inventory = presenceState.inventory || {};
      const device = {
        deviceId: value.certificate.deviceId,
        name: value.certificate.deviceName || "",
        role: value.certificate.role,
        online: socketOnline.has(value.certificate.deviceId) ||
          Number(presenceState.seenAt || 0) >= now - 20_000,
        revoked: Boolean(value.revokedAt),
        remoteAllowed: value.channels?.remote !== false,
        signingPublicKey: value.certificate.signingPublicKey,
        agreementPublicKey: value.certificate.agreementPublicKey,
        certificate: value.certificate,
        certificateSignature: value.certificateSignature,
      };
      if (Number.isSafeInteger(inventory.workCount) && inventory.workCount >= 0) {
        device.workCount = inventory.workCount;
      }
      if (inventory.workCounts && typeof inventory.workCounts === "object") {
        device.workCounts = inventory.workCounts;
      }
      if (typeof inventory.appVersion === "string" && inventory.appVersion.length <= 64) {
        device.appVersion = inventory.appVersion;
      }
      if (Number.isSafeInteger(inventory.versionCode) && inventory.versionCode >= 0) {
        device.versionCode = inventory.versionCode;
      }
      if (typeof inventory.updateCapability === "string" && inventory.updateCapability.length <= 64) {
        device.updateCapability = inventory.updateCapability;
      }
      devices.push(device);
    }
    return json({ viewerDeviceId: session.deviceId, devices });
  }

  async heartbeat(session, body = {}) {
    const seenAt = Date.now();
    const inventory = normalizeInventory(body);
    const presence = { seenAt };
    if (inventory) presence.inventory = inventory;
    await this.putStored(`presence:${session.deviceId}`, presence);
    await this.scheduleCleanup(seenAt + 60_000);
    return json({ ok: true, deviceId: session.deviceId, seenAt, inventory: inventory || null });
  }

  async createP2PSession(request, session) {
    const body = await readJson(request);
    const recipientDeviceId = body?.recipientDeviceId;
    const protocol = body?.protocol || "webrtc-datachannel-v1";
    const contentKind = body?.contentKind || "work";
    if (!validId(recipientDeviceId) || recipientDeviceId === session.deviceId) {
      return problem(400, "invalid_peer", "直连目标设备无效");
    }
    if (protocol !== "webrtc-datachannel-v1") {
      return problem(400, "unsupported_p2p_protocol", "直连协议版本不受支持");
    }
    if (!["work", "android-update"].includes(contentKind)) {
      return problem(400, "invalid_content_kind", "直连内容类型无效");
    }
    const recipient = await this.getStored(`member:${recipientDeviceId}`);
    if (!recipient || recipient.revokedAt || recipient.channels?.remote === false) {
      return problem(409, "recipient_unavailable", "直连目标设备未在线授权");
    }
    const transferId = body?.transferId || null;
    if (transferId !== null && !validId(transferId)) {
      return problem(400, "invalid_transfer", "直连任务标识无效");
    }
    if (transferId) {
      const transfer = await this.getStored(`transfer:${transferId}`);
      if (!transfer || transfer.senderDeviceId !== session.deviceId ||
          transfer.recipientDeviceId !== recipientDeviceId ||
          !["uploading", "ready"].includes(transfer.status)) {
        return problem(409, "transfer_unavailable", "直连任务不存在或已停止");
      }
      if ((transfer.contentKind || "work") !== contentKind) {
        return problem(409, "content_kind_mismatch", "直连内容类型与任务不一致");
      }
    }
    const now = Date.now();
    const p2p = {
      version: 1,
      sessionId: randomId(18),
      workspaceId: session.workspaceId,
      initiatorDeviceId: session.deviceId,
      responderDeviceId: recipientDeviceId,
      transferId,
      contentKind,
      protocol,
      state: "offer-pending",
      signals: [],
      createdAt: now,
      expiresAt: now + P2P_SESSION_TTL_MS,
    };
    await this.putStored(`p2p:${p2p.sessionId}`, p2p);
    await bumpStats(this.ctx, { p2pAttempts: 1 });
    await this.scheduleCleanup(p2p.expiresAt);
    this.sendToDevice(recipientDeviceId, {
      type: "p2p-session-ready",
      sessionId: p2p.sessionId,
      initiatorDeviceId: p2p.initiatorDeviceId,
      transferId,
      contentKind,
      protocol,
      expiresAt: p2p.expiresAt,
    });
    return json({ p2p: this.publicP2PSession(p2p) }, 201);
  }

  async listP2PSessions(session) {
    const now = Date.now();
    const indexReady = await this.p2pSessionIndex.migratePage(now);
    if (!indexReady) await this.scheduleCleanup(now + 1000);
    const sessions = await this.p2pSessionIndex.forDevice(session.deviceId, now);
    const visible = [...sessions.values()].filter(value => this.canAccessP2PSession(session, value));
    return json({ sessions: visible, serverTime: now, indexReady });
  }

  async getP2PSession(session, sessionId) {
    const p2p = await this.getStored(`p2p:${sessionId}`);
    if (!p2p || !this.canAccessP2PSession(session, p2p) || p2p.expiresAt <= Date.now()) {
      return problem(404, "p2p_session_missing", "直连协商会话不存在或已过期");
    }
    return json({ p2p: this.publicP2PSession(p2p, true) });
  }

  async addP2PSignal(request, session, sessionId) {
    const p2p = await this.getStored(`p2p:${sessionId}`);
    if (!p2p || !this.canAccessP2PSession(session, p2p) || p2p.expiresAt <= Date.now()) {
      return problem(404, "p2p_session_missing", "直连协商会话不存在或已过期");
    }
    if (["closed", "failed"].includes(p2p.state)) {
      return problem(409, "p2p_session_closed", "直连协商已经结束");
    }
    const body = await readJson(request);
    const signalType = body?.type;
    if (!P2P_SIGNAL_TYPES.has(signalType) || !validP2PSignalData(body?.data)) {
      return problem(400, "invalid_p2p_signal", "直连协商信令格式无效");
    }
    if (signalType === "offer" && session.deviceId !== p2p.initiatorDeviceId) {
      return problem(403, "p2p_role_mismatch", "只有发起端可以发送 offer");
    }
    if (signalType === "answer" && session.deviceId !== p2p.responderDeviceId) {
      return problem(403, "p2p_role_mismatch", "只有接收端可以发送 answer");
    }
    if (p2p.signals.length >= MAX_P2P_SIGNALS) {
      return problem(409, "p2p_signal_limit", "直连协商信令数量已达到上限");
    }
    const signal = {
      type: signalType,
      fromDeviceId: session.deviceId,
      data: body.data,
      sentAt: Date.now(),
    };
    p2p.signals.push(signal);
    p2p.state = nextP2PState(p2p.state, signalType);
    await this.putStored(`p2p:${sessionId}`, p2p);
    if (signalType === "connected") {
      await bumpStats(this.ctx, { p2pConnected: 1 });
    }
    const target = session.deviceId === p2p.initiatorDeviceId
      ? p2p.responderDeviceId : p2p.initiatorDeviceId;
    this.sendToDevice(target, { type: "p2p-signal", sessionId, signal });
    return json({ ok: true, state: p2p.state, signal });
  }

  async closeP2PSession(session, sessionId, reason) {
    const p2p = await this.getStored(`p2p:${sessionId}`);
    if (!p2p || !this.canAccessP2PSession(session, p2p) || p2p.expiresAt <= Date.now()) {
      return problem(404, "p2p_session_missing", "直连协商会话不存在");
    }
    p2p.state = reason === "failed" ? "failed" : "closed";
    p2p.closedAt = Date.now();
    await this.putStored(`p2p:${sessionId}`, p2p);
    const target = session.deviceId === p2p.initiatorDeviceId
      ? p2p.responderDeviceId : p2p.initiatorDeviceId;
    this.sendToDevice(target, {
      type: "p2p-session-closed", sessionId, reason: p2p.state,
    });
    return json({ ok: true, state: p2p.state });
  }

  canAccessP2PSession(session, p2p) {
    return session.workspaceId === p2p.workspaceId &&
      (session.deviceId === p2p.initiatorDeviceId ||
       session.deviceId === p2p.responderDeviceId);
  }

  publicP2PSession(p2p, includeSignals = false) {
    return {
      version: p2p.version,
      sessionId: p2p.sessionId,
      workspaceId: p2p.workspaceId,
      initiatorDeviceId: p2p.initiatorDeviceId,
      responderDeviceId: p2p.responderDeviceId,
    transferId: p2p.transferId,
      contentKind: p2p.contentKind || "work",
      protocol: p2p.protocol,
      state: p2p.state,
      createdAt: p2p.createdAt,
      expiresAt: p2p.expiresAt,
      ...(includeSignals ? { signals: p2p.signals } : {}),
    };
  }

  async listTransfers(session, inbox) {
    const selected = await this.transferIndex.forDevice(session.deviceId, inbox, 100);
    selected.sort((left, right) => right.createdAt - left.createdAt);
    const visible = [];
    for (const transfer of selected.slice(0, 100)) {
      visible.push(await this.transferSnapshot(transfer));
    }
    return json({ transfers: visible, serverTime: Date.now() });
  }

  async setRemoteAllowed(request, session, deviceId) {
    if (session.role !== "admin") {
      return problem(403, "admin_required", "只有管理电脑可以更改设备权限");
    }
    const body = await readJson(request);
    if (typeof body?.allowed !== "boolean") {
      return problem(400, "invalid_remote_state", "远程传送开关状态无效");
    }
    const member = await this.getStored(`member:${deviceId}`);
    if (!member || member.revokedAt) {
      return problem(404, "device_missing", "设备未登记或已经撤销");
    }
    member.channels = { ...(member.channels || {}), remote: body.allowed };
    await this.putStored(`member:${deviceId}`, member);
    this.sendToDevice(deviceId, {
      type: "remote-permission",
      allowed: body.allowed,
      message: body.allowed ? "电脑已开启远程传送" : "电脑已关闭远程传送",
    });
    if (!body.allowed) {
      await this.invalidateDeviceSessions(deviceId);
      await this.invalidateP2PSessions(deviceId, "remote-disabled");
      this.closeDeviceSockets(deviceId, 4003, "remote-disabled");
    }
    return json({ ok: true, deviceId, remoteAllowed: body.allowed });
  }

  async revokeDevice(session, deviceId) {
    if (session.role !== "admin") {
      return problem(403, "admin_required", "只有管理电脑可以撤销设备");
    }
    if (deviceId === session.deviceId) {
      return problem(409, "cannot_revoke_admin", "不能从设备组中撤销当前管理电脑");
    }
    const member = await this.getStored(`member:${deviceId}`);
    if (!member) return problem(404, "device_missing", "设备尚未登记");
    member.revokedAt = member.revokedAt || Date.now();
    member.revocationVersion = Math.max(0, Number(member.revocationVersion) || 0) + 1;
    await this.putStored(`member:${deviceId}`, member);
    this.sendToDevice(deviceId, {
      type: "device-revoked",
      message: "这台设备的传送权限已被电脑撤销",
    });
    await this.invalidateDeviceSessions(deviceId);
    await this.invalidateP2PSessions(deviceId, "device-revoked");
    this.closeDeviceSockets(deviceId, 4003, "device-revoked");
    this.broadcast({ type: "device-revoked", deviceId }, deviceId);
    return json({ ok: true, deviceId, revoked: true, revokedAt: member.revokedAt });
  }

  async createTransfer(request, session) {
    const body = await readJson(request);
    const recipient = await this.getStored(`member:${body?.recipientDeviceId}`);
    if (!recipient || recipient.revokedAt || recipient.channels?.remote === false) {
      return problem(409, "recipient_unavailable", "接收设备未登记、已撤销或关闭了远程传送");
    }
    const mode = body?.mode === "plain" ? "plain" : "encrypted";
    const contentKind = body?.contentKind || "work";
    if (!["work", "android-update"].includes(contentKind)) {
      return problem(400, "invalid_content_kind", "传送内容类型无效");
    }
    const objects = normalizeObjects(body?.objects, mode);
    if (!objects) {
      return problem(400, "invalid_objects", "文件清单无效或超过远程传送限制");
    }
    if (contentKind === "android-update" && (
      mode !== "plain" || objects.length !== 1 ||
      !String(objects[0].name || "").toLowerCase().endsWith(".apk")
    )) {
      return problem(400, "invalid_update_payload", "安卓更新必须是单个公开 APK 文件");
    }
    if (mode === "encrypted" && (
      !body?.encryptedKeyPackage ||
      typeof body.encryptedKeyPackage !== "object" ||
      canonicalize(body.encryptedKeyPackage).length > 16_384
    )) {
      return problem(400, "missing_key_package", "缺少接收设备专用的密钥包");
    }

    const transferId = randomId(18);
    const now = Date.now();
    const requestedExpiry = Number(body.expiresAt) || now + MAX_TRANSFER_TTL_MS;
    const transfer = {
      version: 1,
      transferId,
      workspaceId: session.workspaceId,
      senderDeviceId: session.deviceId,
      recipientDeviceId: recipient.certificate.deviceId,
      mode,
      contentKind,
      encryptedKeyPackage: mode === "encrypted" ? body.encryptedKeyPackage : null,
      objects,
      totalBytes: objects.reduce((sum, item) => sum + objectBytes(item), 0),
      totalCipherBytes: mode === "encrypted"
        ? objects.reduce((sum, item) => sum + item.cipherBytes, 0)
        : undefined,
      status: "uploading",
      createdAt: now,
      expiresAt: Math.min(requestedExpiry, now + MAX_TRANSFER_TTL_MS),
    };
    await this.putStored(`transfer:${transferId}`, transfer);
    await this.scheduleCleanup(transfer.expiresAt);
    return json(
      {
        transferId,
        expiresAt: transfer.expiresAt,
        uploads: objects.map((item) => ({
          index: item.index,
          path: `/v1/transfers/${transferId}/objects/${item.index}`,
        })),
      },
      201,
    );
  }

  r2KeyForTransferObject(transfer, index) {
    if (transfer.batchId) {
      return batchObjectKey(transfer.workspaceId, transfer.batchId, index);
    }
    return objectKey(transfer.workspaceId, transfer.transferId, index);
  }

  async uploadObject(request, session, transferId, index) {
    const transfer = await this.getStored(`transfer:${transferId}`);
    if (!transfer || transfer.senderDeviceId !== session.deviceId || transfer.status !== "uploading") {
      return problem(409, "transfer_not_uploading", "传送任务不存在或已停止上传");
    }
    const expected = transfer.objects.find((item) => item.index === index);
    if (!expected) return problem(404, "object_missing", "文件不在传送清单中");
    const contentLength = Number(request.headers.get("Content-Length"));
    if (!Number.isSafeInteger(contentLength) || contentLength !== objectBytes(expected)) {
      return problem(400, "size_mismatch", "对象大小与传送清单不一致");
    }
    const key = this.r2KeyForTransferObject(transfer, index);
    const previous = /** @type {{bytes: number, sha256: string} | undefined} */ (
      await this.ctx.storage.get(uploadKey(transferId, index))
    );
    if (
      previous &&
      previous.bytes === objectBytes(expected) &&
      previous.sha256 === objectSha256(expected)
    ) {
      const existing = await this.env.REMOTE_OBJECTS.head(key);
      if (
        existing &&
        existing.size === objectBytes(expected) &&
        existing.customMetadata?.objectSha256 === objectSha256(expected)
      ) {
        await bumpStats(this.ctx, { classBOps: 1 });
        return json({ ok: true, index, reused: true });
      }
    }
    const options = {
      customMetadata: {
        objectSha256: objectSha256(expected),
        senderDeviceId: session.deviceId,
        recipientDeviceId: transfer.recipientDeviceId,
      },
    };
    if (request.body && typeof FixedLengthStream !== "undefined") {
      // Decouple the inbound request stream from the R2 write and wait for both
      // sides. Newer workerd versions reject a request body that is still being
      // consumed after the Durable Object has returned its response.
      const { readable, writable } = new FixedLengthStream(contentLength);
      await Promise.all([
        request.body.pipeTo(writable),
        this.env.REMOTE_OBJECTS.put(key, readable, options),
      ]);
    } else {
      await this.env.REMOTE_OBJECTS.put(key, request.body, options);
    }
    await this.putStored(uploadKey(transferId, index), {
      bytes: objectBytes(expected),
      sha256: objectSha256(expected),
      uploadedAt: Date.now(),
    });
    await bumpStats(this.ctx, {
      classAOps: 1,
      objects: 1,
      bytes: objectBytes(expected),
      r2Bytes: objectBytes(expected),
    }, { deviceId: session.deviceId, deviceName: session.deviceName || session.deviceId });
    await adjustR2Active(this.ctx, 1, objectBytes(expected));
    return json({ ok: true, index });
  }

  async commitTransfer(session, transferId) {
    const transfer = await this.getStored(`transfer:${transferId}`);
    if (!transfer || transfer.senderDeviceId !== session.deviceId || transfer.status !== "uploading") {
      return problem(409, "transfer_not_uploading", "传送任务不存在或已提交");
    }
    const uploaded = await this.listStored(`upload:${transferId}:`);
    for (const expected of transfer.objects) {
      const stored = uploaded.get(uploadKey(transferId, expected.index));
      if (
        !stored ||
        stored.bytes !== objectBytes(expected) ||
        stored.sha256 !== objectSha256(expected)
      ) {
        return problem(409, "upload_incomplete", `第 ${expected.index + 1} 个文件尚未完整上传`);
      }
    }
    transfer.status = "ready";
    transfer.committedAt = Date.now();
    await this.putStored(`transfer:${transferId}`, transfer);
    await bumpStats(this.ctx, { transfers: 1 });
    this.sendToDevice(transfer.recipientDeviceId, {
      type: "transfer-ready",
      transferId,
      senderDeviceId: transfer.senderDeviceId,
      objectCount: transfer.objects.length,
      totalBytes: transfer.totalBytes,
      ...(transfer.totalCipherBytes === undefined ? {} : { totalCipherBytes: transfer.totalCipherBytes }),
      expiresAt: transfer.expiresAt,
    });
    return json({ ok: true, status: transfer.status });
  }

  async getTransfer(session, transferId) {
    const transfer = await this.getStored(`transfer:${transferId}`);
    if (!transfer || !canAccessTransfer(session, transfer)) {
      return problem(404, "transfer_missing", "远程传送任务不存在");
    }
    return json({ transfer: await this.transferSnapshot(transfer) });
  }

  async downloadObject(session, transferId, index) {
    const transfer = await this.getStored(`transfer:${transferId}`);
    if (
      !transfer ||
      transfer.recipientDeviceId !== session.deviceId ||
      transfer.status !== "ready"
    ) {
      return problem(404, "object_unavailable", "远程文件尚不可下载");
    }
    const expected = transfer.objects.find((item) => item.index === index);
    if (!expected) return problem(404, "object_missing", "文件不在传送清单中");
    await bumpStats(this.ctx, { classBOps: 1 }, { deviceId: session.deviceId, deviceName: session.deviceName || session.deviceId });
    return new Response(null, {
      status: 204,
      headers: {
        "X-Relay-R2-Key": this.r2KeyForTransferObject(transfer, index),
        "X-Object-Sha256": objectSha256(expected),
        ...(transfer.mode === "encrypted" ? { "X-Cipher-Sha256": expected.cipherSha256 } : {}),
      },
    });
  }

  async ackTransfer(session, transferId) {
    const transfer = await this.getStored(`transfer:${transferId}`);
    if (!transfer || transfer.recipientDeviceId !== session.deviceId || transfer.status !== "ready") {
      return problem(409, "transfer_not_ready", "远程传送任务不存在或尚未就绪");
    }
    await this.deleteTransferObjects(transfer);
    transfer.status = "completed";
    transfer.completedAt = Date.now();
    await this.putStored(`transfer:${transferId}`, transfer);
    this.sendToDevice(transfer.senderDeviceId, {
      type: "transfer-completed",
      transferId,
      recipientDeviceId: transfer.recipientDeviceId,
    });
    return json({ ok: true, status: transfer.status, objectsDeleted: true, ciphertextDeleted: true });
  }

  async cancelTransfer(session, transferId) {
    const transfer = await this.getStored(`transfer:${transferId}`);
    if (!transfer || !canAccessTransfer(session, transfer)) {
      return problem(404, "transfer_missing", "远程传送任务不存在");
    }
    await this.deleteTransferObjects(transfer);
    transfer.status = "cancelled";
    transfer.cancelledAt = Date.now();
    await this.putStored(`transfer:${transferId}`, transfer);
    const other =
      session.deviceId === transfer.senderDeviceId
        ? transfer.recipientDeviceId
        : transfer.senderDeviceId;
    this.sendToDevice(other, { type: "transfer-cancelled", transferId });
    return json({ ok: true, status: transfer.status, ciphertextDeleted: true });
  }

  async alarm() {
    const now = Date.now();
    let nextExpiry = null;
    const consider = (ts) => {
      if (Number.isFinite(ts)) {
        nextExpiry = nextExpiry === null ? ts : Math.min(nextExpiry, ts);
      }
    };

    for (const idx of [this.challengeIndex, this.sessionIndex, this.presenceIndex]) {
      const ready = await idx.migratePage(now);
      for (const [expKey, recKey] of await idx.due(now)) {
        const val = await this.getStored(recKey);
        const recExpiry = idx.getExpiry(val);
        if (!val || (Number.isFinite(recExpiry) && recExpiry <= now)) {
          await this.deleteStored(recKey);
        } else {
          await this.ctx.storage.delete(expKey);
        }
      }
      if (!ready) consider(now + 1000);
      consider(await idx.nextExpiry());
    }

    const txReady = await this.transferIndex.migratePage();
    for (const [expKey, recKey] of await this.transferIndex.due(now)) {
      const transfer = await this.getStored(recKey);
      if (
        !transfer ||
        ["completed", "cancelled", "expired"].includes(transfer.status) ||
        transfer.expiresAt > now
      ) {
        await this.ctx.storage.delete(expKey);
        continue;
      }
      await this.deleteTransferObjects(transfer);
      transfer.status = "expired";
      transfer.expiredAt = now;
      await this.putStored(recKey, transfer);
      this.sendToDevice(transfer.senderDeviceId, {
        type: "transfer-expired",
        transferId: transfer.transferId,
      });
      this.sendToDevice(transfer.recipientDeviceId, {
        type: "transfer-expired",
        transferId: transfer.transferId,
      });
    }
    if (!txReady) consider(now + 1000);
    consider(await this.transferIndex.nextExpiry());

    const p2pIndexReady = await this.p2pSessionIndex.migratePage(now);
    await this.p2pSessionIndex.deleteExpired(now);
    const p2pExpiry = await this.p2pSessionIndex.nextExpiry();
    if (p2pExpiry !== null) consider(Math.max(now + 1000, p2pExpiry));
    if (!p2pIndexReady) consider(now + 1000);

    const migration = await this.catalogPullIndex.migratePage();
    for (const [indexKey, key] of await this.catalogPullIndex.due(now)) {
      const pull = await this.getStored(key);
      if (!pull || !["requested", "ready"].includes(pull.status) || pull.expiresAt > now) {
        await this.ctx.storage.delete(indexKey);
        continue;
      }
      if (pull.uploadedSize > 0) {
        await this.env.REMOTE_OBJECTS.delete(catalogPullKey(pull.workspaceId, pull.pullId));
        await adjustR2Active(this.ctx, -1, -pull.uploadedSize);
      }
      pull.status = "expired";
      pull.expiredAt = now;
      await this.putStored(key, pull);
      this.sendToDevice(pull.requesterDeviceId, { type: "catalog-pull-expired", pullId: pull.pullId });
    }
    await this.scheduleCatalogIndex(migration, now);
    const pullExpiry = await this.catalogPullIndex.nextExpiry();
    if (pullExpiry !== null) consider(Math.max(now + 1000, pullExpiry));
    if (nextExpiry !== null) await this.scheduleCleanup(Math.max(now + 1000, nextExpiry));
  }

  async scheduleCatalogIndex(migration, now) {
    if (!migration.ready) await this.scheduleCleanup(now + 1000);
    if (migration.completed) await this.sendToAdmins({ type: "catalog-pull-reconcile" });
  }

  webSocketMessage(socket, message) {
    const attachment = socket.deserializeAttachment();
    if (message === "ping") {
      socket.send(JSON.stringify({ type: "pong", at: Date.now() }));
      return;
    }
    if (typeof message === "string" && message.length <= 4096) {
      try {
        const payload = JSON.parse(message);
        if (payload.type === "transfer-progress" && validId(payload.transferId)) {
          this.broadcast(
            {
              type: "transfer-progress",
              transferId: payload.transferId,
              deviceId: attachment?.deviceId,
              receivedCipherBytes: Math.max(0, Number(payload.receivedCipherBytes) || 0),
            },
            attachment?.deviceId,
          );
        }
      } catch {
        socket.send(JSON.stringify({ type: "error", code: "invalid_message" }));
      }
    }
  }

  webSocketClose(socket) {
    const deviceId = socket.deserializeAttachment()?.deviceId;
    if (deviceId) this.broadcast({ type: "device-offline", deviceId }, deviceId);
  }

  webSocketError(socket) {
    const deviceId = socket.deserializeAttachment()?.deviceId;
    if (deviceId) this.broadcast({ type: "device-offline", deviceId }, deviceId);
  }

  sendToDevice(deviceId, payload) {
    for (const socket of this.ctx.getWebSockets()) {
      if (socket.deserializeAttachment()?.deviceId === deviceId) {
        try {
          socket.send(JSON.stringify(payload));
        } catch {
          // A later close/error callback updates presence.
        }
      }
    }
  }

  broadcast(payload, exceptDeviceId = null) {
    for (const socket of this.ctx.getWebSockets()) {
      if (socket.deserializeAttachment()?.deviceId === exceptDeviceId) continue;
      try {
        socket.send(JSON.stringify(payload));
      } catch {
        // Ignore stale sockets; Cloudflare will deliver close/error callbacks.
      }
    }
  }

  async deleteTransferObjects(transfer) {
    const uploaded = await this.listStored(`upload:${transfer.transferId}:`);
    const keys = [...uploaded.keys()];
    for (let index = 0; index < keys.length; index += 128) {
      await this.deleteStored(keys.slice(index, index + 128));
    }

    if (transfer.batchId) {
      const batchKey = `batch:${transfer.batchId}`;
      const batch = await this.getStored(batchKey);
      if (batch) {
        batch.activeTransferIds = (batch.activeTransferIds || []).filter(
          (id) => id !== transfer.transferId,
        );
        if (batch.activeTransferIds.length === 0 && !batch.objectsDeleted) {
          batch.objectsDeleted = true;
          batch.deletedAt = Date.now();
          await this.putStored(batchKey, batch);
          await this.env.REMOTE_OBJECTS.delete(
            batch.objects.map((item) =>
              batchObjectKey(batch.workspaceId, batch.batchId, item.index),
            ),
          );
          await adjustR2Active(this.ctx, -batch.objects.length, -batch.totalBytes);
          await bumpStats(this.ctx, { classAOps: batch.objects.length });
        } else {
          await this.putStored(batchKey, batch);
        }
      }
      return;
    }

    if (!transfer.objectsDeleted) {
      transfer.objectsDeleted = true;
      await this.env.REMOTE_OBJECTS.delete(
        transfer.objects.map((item) =>
          objectKey(transfer.workspaceId, transfer.transferId, item.index),
        ),
      );
      await adjustR2Active(this.ctx, -transfer.objects.length, -transfer.totalBytes);
      await bumpStats(this.ctx, { classAOps: transfer.objects.length });
    }
  }

  async sendToAdmins(payload) {
    const members = await this.listStored("member:");
    for (const member of members.values()) {
      if (!member.revokedAt && member.certificate?.role === "admin") {
        this.sendToDevice(member.certificate.deviceId, payload);
      }
    }
  }

  async createBatchTransfer(request, session) {
    const body = await readJson(request);
    const recipientIds = Array.isArray(body?.recipientDeviceIds)
      ? [...new Set(body.recipientDeviceIds.filter((id) => typeof id === "string" && id !== session.deviceId))]
      : [];
    if (recipientIds.length === 0 || recipientIds.length > MAX_BATCH_RECIPIENTS) {
      return problem(400, "invalid_recipients", `批量目标设备数量必须在 1-${MAX_BATCH_RECIPIENTS} 台之间`);
    }
    const recipients = [];
    for (const rid of recipientIds) {
      const member = await this.getStored(`member:${rid}`);
      if (!member || member.revokedAt || member.channels?.remote === false) {
        return problem(409, "recipient_unavailable", `接收设备 ${rid} 未登记、已撤销或关闭了远程传送`);
      }
      recipients.push(member);
    }
    const mode = body?.mode === "plain" ? "plain" : "encrypted";
    const contentKind = body?.contentKind || "work";
    if (!["work", "android-update"].includes(contentKind)) {
      return problem(400, "invalid_content_kind", "传送内容类型无效");
    }
    const objects = normalizeObjects(body?.objects, mode);
    if (!objects) {
      return problem(400, "invalid_objects", "文件清单无效或超过远程传送限制");
    }
    if (mode === "encrypted") {
      const keyPackages = body?.encryptedKeyPackages;
      if (!keyPackages || typeof keyPackages !== "object") {
        return problem(400, "missing_key_package", "缺少各接收设备专用的密钥包");
      }
      for (const rid of recipientIds) {
        const pkg = keyPackages[rid];
        if (!pkg || typeof pkg !== "object" || canonicalize(pkg).length > 16_384) {
          return problem(400, "missing_key_package", `缺少接收设备 ${rid} 的密钥包`);
        }
      }
    }

    const batchId = randomId(18);
    const now = Date.now();
    const requestedExpiry = Number(body?.expiresAt) || now + MAX_TRANSFER_TTL_MS;
    const expiresAt = Math.min(requestedExpiry, now + MAX_TRANSFER_TTL_MS);
    const totalBytes = objects.reduce((sum, item) => sum + objectBytes(item), 0);
    const totalCipherBytes = mode === "encrypted"
      ? objects.reduce((sum, item) => sum + item.cipherBytes, 0)
      : undefined;

    const transferMappings = [];
    for (const recipient of recipients) {
      const transferId = randomId(18);
      const rid = recipient.certificate.deviceId;
      const transfer = {
        version: 1,
        transferId,
        batchId,
        workspaceId: session.workspaceId,
        senderDeviceId: session.deviceId,
        recipientDeviceId: rid,
        mode,
        contentKind,
        encryptedKeyPackage: mode === "encrypted" ? body.encryptedKeyPackages[rid] : null,
        objects,
        totalBytes,
        ...(totalCipherBytes === undefined ? {} : { totalCipherBytes }),
        status: "uploading",
        createdAt: now,
        expiresAt,
      };
      await this.putStored(`transfer:${transferId}`, transfer);
      transferMappings.push({ recipientDeviceId: rid, transferId });
    }

    const batch = {
      batchId,
      workspaceId: session.workspaceId,
      senderDeviceId: session.deviceId,
      mode,
      contentKind,
      objects,
      totalBytes,
      ...(totalCipherBytes === undefined ? {} : { totalCipherBytes }),
      transferIds: transferMappings.map((item) => item.transferId),
      activeTransferIds: transferMappings.map((item) => item.transferId),
      status: "uploading",
      createdAt: now,
      expiresAt,
    };
    await this.putStored(`batch:${batchId}`, batch);
    await this.scheduleCleanup(expiresAt);
    return json(
      {
        batchId,
        expiresAt,
        recipients: transferMappings,
        uploads: objects.map((item) => ({
          index: item.index,
          path: `/v1/batches/${batchId}/objects/${item.index}`,
        })),
      },
      201,
    );
  }

  async uploadBatchObject(request, session, batchId, index) {
    const batch = await this.getStored(`batch:${batchId}`);
    if (!batch || batch.senderDeviceId !== session.deviceId || batch.status !== "uploading") {
      return problem(409, "transfer_not_uploading", "批量传送任务不存在或已停止上传");
    }
    const expected = batch.objects.find((item) => item.index === index);
    if (!expected) return problem(404, "object_missing", "文件不在批量清单中");
    const contentLength = Number(request.headers.get("Content-Length"));
    if (!Number.isSafeInteger(contentLength) || contentLength !== objectBytes(expected)) {
      return problem(400, "size_mismatch", "对象大小与批量清单不一致");
    }
    const key = batchObjectKey(batch.workspaceId, batchId, index);
    const existing = await this.env.REMOTE_OBJECTS.head(key);
    const uploadedAt = Date.now();
    let reused = false;
    if (
      existing &&
      existing.size === objectBytes(expected) &&
      existing.customMetadata?.objectSha256 === objectSha256(expected)
    ) {
      reused = true;
      await bumpStats(this.ctx, { classBOps: 1 });
    } else {
      const options = {
        customMetadata: {
          objectSha256: objectSha256(expected),
          senderDeviceId: session.deviceId,
          batchId,
        },
      };
      if (request.body && typeof FixedLengthStream !== "undefined") {
        const { readable, writable } = new FixedLengthStream(contentLength);
        await Promise.all([
          request.body.pipeTo(writable),
          this.env.REMOTE_OBJECTS.put(key, readable, options),
        ]);
      } else {
        await this.env.REMOTE_OBJECTS.put(key, request.body, options);
      }
      await bumpStats(this.ctx, {
        classAOps: 1,
        objects: 1,
        bytes: objectBytes(expected),
        r2Bytes: objectBytes(expected),
      }, { deviceId: session.deviceId, deviceName: session.deviceName || session.deviceId });
      await adjustR2Active(this.ctx, 1, objectBytes(expected));
    }
    for (const transferId of batch.transferIds) {
      await this.putStored(uploadKey(transferId, index), {
        bytes: objectBytes(expected),
        sha256: objectSha256(expected),
        uploadedAt,
      });
    }
    return json({ ok: true, index, reused });
  }

  async commitBatchTransfer(session, batchId) {
    const batch = await this.getStored(`batch:${batchId}`);
    if (!batch || batch.senderDeviceId !== session.deviceId || batch.status !== "uploading") {
      return problem(409, "transfer_not_uploading", "批量传送任务不存在或已提交");
    }
    const firstTransferId = batch.transferIds[0];
    const uploaded = await this.listStored(`upload:${firstTransferId}:`);
    for (const expected of batch.objects) {
      const stored = uploaded.get(uploadKey(firstTransferId, expected.index));
      if (
        !stored ||
        stored.bytes !== objectBytes(expected) ||
        stored.sha256 !== objectSha256(expected)
      ) {
        return problem(409, "upload_incomplete", `第 ${expected.index + 1} 个批量文件尚未完整上传`);
      }
    }
    batch.status = "ready";
    batch.committedAt = Date.now();
    await this.putStored(`batch:${batchId}`, batch);
    await bumpStats(this.ctx, { transfers: batch.transferIds.length });
    for (const transferId of batch.transferIds) {
      const transfer = await this.getStored(`transfer:${transferId}`);
      if (!transfer || transfer.status !== "uploading") continue;
      transfer.status = "ready";
      transfer.committedAt = batch.committedAt;
      await this.putStored(`transfer:${transferId}`, transfer);
      this.sendToDevice(transfer.recipientDeviceId, {
        type: "transfer-ready",
        transferId,
        batchId,
        senderDeviceId: transfer.senderDeviceId,
        objectCount: transfer.objects.length,
        totalBytes: transfer.totalBytes,
        ...(transfer.totalCipherBytes === undefined ? {} : { totalCipherBytes: transfer.totalCipherBytes }),
        expiresAt: transfer.expiresAt,
      });
    }
    return json({ ok: true, status: "ready", batchId, recipientCount: batch.transferIds.length });
  }

  async getStats(month) {
    if (month !== null && !/^[1-9][0-9]{3}-(0[1-9]|1[0-2])$/.test(month)) {
      return problem(400, "invalid_stats_month", "传输统计的月份格式无效");
    }
    const policy = await this.r2QuotaGuard.getPolicy();
    const evalRes = evaluateR2Usage(policy.accountBilling, policy.inflightReservation);
    const r2PolicyInfo = {
      ratios: evalRes.valid ? evalRes.ratios : null,
      estimatedCostUsd: evalRes.valid ? evalRes.estimatedCostUsd : null,
      billingNote: evalRes.valid ? "已按当前账期账号级计费统计核算" : (evalRes.reason || "当前仅有项目用量。账号级账期统计尚未验证。"),
      lockedReason: policy.locked ? policy.lockedReason : "",
      locked: Boolean(policy.locked),
    };
    const stats = await buildStatsPayload(this.ctx, month, r2PolicyInfo);
    return json({
      ok: true,
      ...stats,
      r2: {
        ...stats.r2,
        autoProtect80Fixed: true,
        locked: Boolean(policy.locked),
        lockedReason: policy.lockedReason || "",
      },
      r2Protection: {
        enabled: Boolean(policy.enabled),
        reason: policy.locked ? "r2_quota_80_locked" : (evalRes.valid ? "ok" : evalRes.code),
        accountBillingUsage: evalRes.valid ? policy.accountBilling : null,
      },
    });
  }

  async recordChannelStats(request, session) {
    const body = await readJson(request);
    const channel = String(body?.channel || "");
    const bytes = Math.max(0, Math.min(20 * 1024 * 1024 * 1024, Math.floor(Number(body?.bytes) || 0)));
    const objects = Math.max(0, Math.min(100_000, Math.floor(Number(body?.objects) || 0)));
    const transfers = Math.max(0, Math.min(10_000, Math.floor(Number(body?.transfers) || 0)));
    const delta = { bytes, objects, transfers };
    if (channel === "lan") delta.lanBytes = bytes;
    else if (channel === "usb") delta.usbBytes = bytes;
    else if (channel === "p2p") delta.p2pBytes = bytes;
    else if (channel === "r2Fallback") delta.r2FallbackCount = Math.max(1, transfers);
    else return problem(400, "invalid_channel", "统计通道名称无效");
    await bumpStats(this.ctx, delta, {
      deviceId: session.deviceId,
      deviceName: (typeof body?.deviceName === "string" && body.deviceName.trim()) || session.deviceName || session.deviceId,
    });
    return json({ ok: true, recordedBy: session.deviceId });
  }

  async putCatalogManifest(request, session) {
    if (session.role !== "admin") {
      return problem(403, "admin_required", "仅管理电脑可同步远程相册目录");
    }
    const rawText = await request.text();
    if (!rawText || rawText.length > 4 * 1024 * 1024) {
      return problem(400, "invalid_catalog", "远程相册目录过大或为空");
    }
    let parsed;
    try {
      parsed = JSON.parse(rawText);
    } catch {
      return problem(400, "invalid_catalog", "远程相册目录 JSON 格式无效");
    }
    if (!parsed || typeof parsed !== "object" || !Array.isArray(parsed.works)) {
      return problem(400, "invalid_catalog", "远程相册目录缺少 works 列表");
    }
    const bytes = new TextEncoder().encode(rawText);
    const prevMeta = await this.getStored("catalog:meta");
    const revision = Number(prevMeta?.revision || 0) + 1;
    const updatedAt = Date.now();
    await this.env.REMOTE_OBJECTS.put(catalogManifestKey(session.workspaceId), bytes, {
      httpMetadata: { contentType: "application/json; charset=utf-8" },
      customMetadata: { revision: String(revision), updatedAt: String(updatedAt) },
    });
    const meta = {
      revision,
      updatedAt,
      sizeBytes: bytes.byteLength,
      workCount: parsed.works.length,
    };
    await this.putStored("catalog:meta", meta);
    await bumpStats(this.ctx, { classAOps: 1 });
    this.broadcast({ type: "catalog-updated", ...meta }, session.deviceId);
    return json({ ok: true, ...meta });
  }

  async getCatalogManifest(session) {
    const meta = await this.getStored("catalog:meta");
    if (!meta) {
      return json({ ok: true, empty: true, revision: 0, works: [] });
    }
    await bumpStats(this.ctx, { classBOps: 1 });
    return new Response(null, {
      status: 204,
      headers: {
        "X-Relay-R2-Key": catalogManifestKey(session.workspaceId),
        "X-Relay-Content-Type": "application/json; charset=utf-8",
        "X-Catalog-Revision": String(meta.revision || 0),
        "X-Catalog-Updated-At": String(meta.updatedAt || 0),
      },
    });
  }

  async putCatalogThumb(request, session, rawKey) {
    if (session.role !== "admin") {
      return problem(403, "admin_required", "仅管理电脑可上传远程缩略图");
    }
    const thumbKey = safeThumbKey(rawKey);
    if (!thumbKey) {
      return problem(400, "invalid_thumb_key", "缩略图键名无效");
    }
    const bytes = new Uint8Array(await request.arrayBuffer());
    if (bytes.byteLength === 0 || bytes.byteLength > 1024 * 1024) {
      return problem(400, "invalid_thumb_size", "缩略图大小超出 1MB 限制");
    }
    const r2Key = catalogThumbKey(session.workspaceId, thumbKey);
    await this.env.REMOTE_OBJECTS.put(r2Key, bytes, {
      httpMetadata: { contentType: "image/jpeg" },
    });
    const lru = /** @type {Array<{key: string, size: number, at: number}>} */ (
      (await this.getStored("catalog:thumbLru")) || []
    );
    const existingIdx = lru.findIndex((item) => item.key === thumbKey);
    let bytesDelta = bytes.byteLength;
    let objDelta = 1;
    if (existingIdx >= 0) {
      bytesDelta -= Number(lru[existingIdx].size || 0);
      objDelta = 0;
      lru.splice(existingIdx, 1);
    }
    lru.push({ key: thumbKey, size: bytes.byteLength, at: Date.now() });
    const evictedKeys = [];
    while (lru.length > MAX_CATALOG_THUMBS) {
      const oldest = lru.shift();
      if (!oldest) break;
      evictedKeys.push(catalogThumbKey(session.workspaceId, oldest.key));
      bytesDelta -= Number(oldest.size || 0);
      objDelta -= 1;
    }
    if (evictedKeys.length > 0) {
      await this.env.REMOTE_OBJECTS.delete(evictedKeys);
      await bumpStats(this.ctx, { classAOps: evictedKeys.length });
    }
    await this.putStored("catalog:thumbLru", lru);
    await bumpStats(this.ctx, { classAOps: 1 });
    await adjustR2Active(this.ctx, objDelta, bytesDelta);
    return json({ ok: true, key: thumbKey, size: bytes.byteLength, evicted: evictedKeys.length });
  }

  async getCatalogThumb(session, rawKey) {
    const thumbKey = safeThumbKey(rawKey);
    if (!thumbKey) return problem(400, "invalid_thumb_key", "缩略图键名无效");
    await bumpStats(this.ctx, { classBOps: 1 });
    return new Response(null, {
      status: 204,
      headers: {
        "X-Relay-R2-Key": catalogThumbKey(session.workspaceId, thumbKey),
        "X-Relay-Content-Type": "image/jpeg",
      },
    });
  }

  async requestCatalogPull(request, session) {
    const body = await readJson(request);
    const workId = typeof body?.workId === "string" ? body.workId.trim() : "";
    const fileName = safeFileName(body?.fileName ?? body?.filename);
    if (!workId || workId.length > 180 || !fileName) {
      return problem(400, "invalid_pull_request", "拉取原图参数无效");
    }
    const now = Date.now();
    const pullId = randomId(16);
    const pull = {
      pullId,
      workspaceId: session.workspaceId,
      requesterDeviceId: session.deviceId,
      requesterName: session.deviceName || session.deviceId,
      workId,
      fileName,
      filename: fileName,
      status: "requested",
      uploadedSize: 0,
      sha256: "",
      createdAt: now,
      expiresAt: now + CATALOG_PULL_TTL_MS,
    };
    await this.putStored(`pull:${pullId}`, pull);
    await this.scheduleCleanup(pull.expiresAt);
    await this.sendToAdmins({ type: "catalog-pull-requested", pull });
    return json({ ok: true, pull }, 201);
  }

  async listPendingCatalogPulls(session) {
    if (session.role !== "admin") {
      return problem(403, "admin_required", "仅管理电脑可拉取待响应原图请求");
    }
    if (this._pendingPullsEmpty === true && this.catalogPullIndex.ready) {
      return json({ ok: true, pulls: [], indexReady: true });
    }
    const now = Date.now();
    const migration = await this.catalogPullIndex.migratePage();
    await this.scheduleCatalogIndex(migration, now);
    const pulls = await this.catalogPullIndex.pending(now);
    if (pulls.length === 0 && migration.ready) {
      this._pendingPullsEmpty = true;
    } else if (pulls.length > 0) {
      this._pendingPullsEmpty = false;
    }
    return json({ ok: true, pulls, indexReady: migration.ready });
  }

  async uploadCatalogPullFile(request, session, pullId) {
    if (session.role !== "admin") {
      return problem(403, "admin_required", "仅管理电脑可上传按需原图");
    }
    const pull = await this.getStored(`pull:${pullId}`);
    if (!pull || pull.expiresAt <= Date.now() || ["completed", "expired"].includes(pull.status)) {
      return problem(409, "pull_unavailable", "原图按需拉取任务已失效");
    }
    const contentLength = Number(request.headers.get("Content-Length"));
    if (!Number.isSafeInteger(contentLength) || contentLength <= 0 || contentLength > 200 * 1024 * 1024) {
      return problem(400, "invalid_pull_size", "按需原图大小无效（限制 200MB）");
    }
    const shaHeader = String(request.headers.get("X-Object-Sha256") || "").trim().toLowerCase();
    const r2Key = catalogPullKey(pull.workspaceId, pullId);
    const options = {
      customMetadata: {
        pullId,
        workId: pull.workId,
        objectSha256: shaHeader,
      },
    };
    if (request.body && typeof FixedLengthStream !== "undefined") {
      const { readable, writable } = new FixedLengthStream(contentLength);
      await Promise.all([
        request.body.pipeTo(writable),
        this.env.REMOTE_OBJECTS.put(r2Key, readable, options),
      ]);
    } else {
      await this.env.REMOTE_OBJECTS.put(r2Key, request.body, options);
    }
    pull.status = "ready";
    pull.uploadedSize = contentLength;
    pull.sha256 = /^[0-9a-f]{64}$/.test(shaHeader) ? shaHeader : "";
    pull.readyAt = Date.now();
    await this.putStored(`pull:${pullId}`, pull);
    await bumpStats(
      this.ctx,
      { classAOps: 1, objects: 1, bytes: contentLength, r2Bytes: contentLength },
      { deviceId: pull.requesterDeviceId, deviceName: pull.requesterName || pull.requesterDeviceId },
    );
    await adjustR2Active(this.ctx, 1, contentLength);
    this.sendToDevice(pull.requesterDeviceId, { type: "catalog-pull-ready", pullId, size: contentLength, sha256: pull.sha256 });
    return json({ ok: true, pullId, status: "ready", size: contentLength });
  }

  async downloadCatalogPullFile(session, pullId) {
    const pull = await this.getStored(`pull:${pullId}`);
    if (
      !pull ||
      pull.workspaceId !== session.workspaceId ||
      (pull.requesterDeviceId !== session.deviceId && session.role !== "admin") ||
      pull.status !== "ready"
    ) {
      return problem(404, "pull_not_ready", "按需原图尚在电脑上传中或不存在");
    }
    await bumpStats(this.ctx, { classBOps: 1 }, { deviceId: session.deviceId, deviceName: session.deviceName || session.deviceId });
    return new Response(null, {
      status: 204,
      headers: {
        "X-Relay-R2-Key": catalogPullKey(pull.workspaceId, pullId),
        "X-Object-Sha256": pull.sha256 || "",
      },
    });
  }

  async ackCatalogPull(session, pullId) {
    const pull = await this.getStored(`pull:${pullId}`);
    if (!pull || (pull.requesterDeviceId !== session.deviceId && session.role !== "admin")) {
      return problem(404, "pull_missing", "按需原图任务不存在");
    }
    if (!pull.deletedFromR2 && pull.uploadedSize > 0) {
      await this.env.REMOTE_OBJECTS.delete(catalogPullKey(pull.workspaceId, pullId));
      await adjustR2Active(this.ctx, -1, -pull.uploadedSize);
      await bumpStats(this.ctx, { classAOps: 1 });
      pull.deletedFromR2 = true;
    }
    pull.status = "completed";
    pull.completedAt = Date.now();
    await this.putStored(`pull:${pullId}`, pull);
    return json({ ok: true, pullId, status: "completed", r2Deleted: true });
  }

  async recordCatalogWorkUsed(request, session) {
    const body = await readJson(request);
    const workId = typeof body?.workId === "string" ? body.workId.trim() : "";
    if (!workId || workId.length > 180) {
      return problem(400, "invalid_work_id", "作品标识无效");
    }
    const event = {
      eventId: randomId(12),
      type: "work-used",
      workId,
      deviceId: session.deviceId,
      deviceName: session.deviceName || session.deviceId,
      usedAt: Date.now(),
    };
    await this.putStored(`use-event:${event.usedAt}:${event.eventId}`, event);
    await this.sendToAdmins({ type: "catalog-work-used", event });
    return json({ ok: true, eventId: event.eventId });
  }

  async listCatalogEvents(session) {
    if (session.role !== "admin") {
      return problem(403, "admin_required", "仅管理电脑可拉取远程使用回执");
    }
    if (this._useEventsEmpty === true) {
      return json({ ok: true, events: [] });
    }
    const map = await this.listStored("use-event:");
    const events = [];
    const keysToDelete = [];
    for (const [key, value] of map) {
      events.push(value);
      keysToDelete.push(key);
    }
    if (keysToDelete.length > 0) {
      for (let i = 0; i < keysToDelete.length; i += 128) {
        await this.deleteStored(keysToDelete.slice(i, i + 128));
      }
    }
    this._useEventsEmpty = true;
    return json({ ok: true, events });
  }

  async transferSnapshot(transfer) {
    const uploaded = await this.listStored(`upload:${transfer.transferId}:`);
    const objects = transfer.objects.map((item) => {
      const stored = uploaded.get(uploadKey(transfer.transferId, item.index));
      return {
        ...item,
        uploaded: Boolean(stored),
        uploadedAt: stored?.uploadedAt || null,
      };
    });
    const uploadedObjects = objects.filter((item) => item.uploaded);
    return {
      ...transfer,
      objects,
      uploadedObjectCount: uploadedObjects.length,
      uploadedBytes: uploadedObjects.reduce((sum, item) => sum + objectBytes(item), 0),
      uploadedCipherBytes: uploadedObjects.reduce((sum, item) => sum + objectBytes(item), 0),
      nextObjectIndex: objects.find((item) => !item.uploaded)?.index ?? null,
    };
  }

  async scheduleCleanup(expiresAt) {
    const current = await this.ctx.storage.getAlarm();
    if (current === null || expiresAt < current) await this.ctx.storage.setAlarm(expiresAt);
  }

  async invalidateDeviceSessions(deviceId) {
    const sessions = await this.listStored("session:");
    await Promise.all(
      [...sessions.entries()]
        .filter(([, value]) => value.deviceId === deviceId)
        .map(([key]) => this.deleteStored(key)),
    );
  }

  async invalidateP2PSessions(deviceId, reason) {
    const rows = await this.p2pSessionIndex.forDevice(deviceId, Date.now());
    for (const p2p of rows.values()) {
      if (["closed", "failed"].includes(p2p.state)) continue;
      const key = `p2p:${p2p.sessionId}`;
      const full = (await this.getStored(key)) || p2p;
      full.state = "failed";
      full.failedAt = Date.now();
      full.failureReason = reason;
      await this.putStored(key, full);
      const target = full.initiatorDeviceId === deviceId
        ? full.responderDeviceId : full.initiatorDeviceId;
      this.sendToDevice(target, {
        type: "p2p-session-closed", sessionId: full.sessionId, reason,
      });
    }
  }

  closeDeviceSockets(deviceId, code, reason) {
    for (const socket of this.ctx.getWebSockets()) {
      if (socket.deserializeAttachment()?.deviceId !== deviceId) continue;
      try {
        socket.close(code, reason);
      } catch {
        // The connection may already be closing.
      }
    }
  }

  /** @param {string} key @returns {Promise<any>} */
  async getStored(key) {
    return this.ctx.storage.get(key);
  }

  /** @param {string} key @param {any} value */
  async putStored(key, value) {
    if (key.startsWith("session:")) {
      if (this._sessionCache.size > 256) this._sessionCache.clear();
      this._sessionCache.set(key.slice(8), value);
      return this.sessionIndex.put(key, value);
    }
    if (key.startsWith("member:")) {
      if (this._memberCache.size > 256) this._memberCache.clear();
      this._memberCache.set(key.slice(7), value);
      return this.ctx.storage.put(key, value);
    }
    if (key.startsWith("pull:")) {
      this._pendingPullsEmpty = false;
      return this.catalogPullIndex.put(key, value);
    }
    if (key.startsWith("use-event:")) {
      this._useEventsEmpty = false;
      return this.ctx.storage.put(key, value);
    }
    if (key.startsWith("p2p:")) return this.p2pSessionIndex.put(key, value);
    if (key.startsWith("transfer:")) return this.transferIndex.put(key, value);
    if (key.startsWith("challenge:")) return this.challengeIndex.put(key, value);
    if (key.startsWith("presence:")) return this.presenceIndex.put(key, value);
    return this.ctx.storage.put(key, value);
  }

  /** @param {string | string[]} keys */
  async deleteStored(keys) {
    const batch = Array.isArray(keys) ? keys : [keys];
    for (const k of batch) {
      if (k.startsWith("session:")) this._sessionCache.delete(k.slice(8));
      else if (k.startsWith("member:")) this._memberCache.delete(k.slice(7));
    }
    const pulls = batch.filter(key => key.startsWith("pull:"));
    const p2p = batch.filter(key => key.startsWith("p2p:"));
    const tx = batch.filter(key => key.startsWith("transfer:"));
    const chal = batch.filter(key => key.startsWith("challenge:"));
    const sess = batch.filter(key => key.startsWith("session:"));
    const pres = batch.filter(key => key.startsWith("presence:"));
    const other = batch.filter(key =>
      !key.startsWith("pull:") && !key.startsWith("p2p:") &&
      !key.startsWith("transfer:") && !key.startsWith("challenge:") &&
      !key.startsWith("session:") && !key.startsWith("presence:")
    );
    if (pulls.length) await this.catalogPullIndex.delete(pulls);
    if (p2p.length) await this.p2pSessionIndex.delete(p2p);
    if (tx.length) await this.transferIndex.delete(tx);
    if (chal.length) await this.challengeIndex.delete(chal);
    if (sess.length) await this.sessionIndex.delete(sess);
    if (pres.length) await this.presenceIndex.delete(pres);
    if (other.length) await this.ctx.storage.delete(other);
  }

  /** @param {string} prefix @returns {Promise<Map<string, any>>} */
  async listStored(prefix) {
    return this.ctx.storage.list({ prefix });
  }
}

export function canonicalize(value) {
  if (value === null || typeof value === "boolean" || typeof value === "string") {
    return JSON.stringify(value);
  }
  if (typeof value === "number") {
    if (!Number.isFinite(value)) throw new TypeError("Canonical JSON does not allow non-finite numbers");
    return JSON.stringify(value);
  }
  if (Array.isArray(value)) {
    return `[${value.map(canonicalize).join(",")}]`;
  }
  if (typeof value === "object") {
    const keys = Object.keys(value).sort();
    return `{${keys.map((key) => `${JSON.stringify(key)}:${canonicalize(value[key])}`).join(",")}}`;
  }
  throw new TypeError("Unsupported canonical JSON value");
}

export function validCertificate(value) {
  if (!value || typeof value !== "object") return false;
  return (
    value.version === 1 &&
    validId(value.workspaceId) &&
    validId(value.deviceId) &&
    (value.role === "admin" || value.role === "member") &&
    validPublicJwk(value.signingPublicKey) &&
    validPublicJwk(value.agreementPublicKey) &&
    Number.isSafeInteger(value.serial) &&
    value.serial >= 1 &&
    Number.isSafeInteger(value.issuedAt) &&
    Number.isSafeInteger(value.expiresAt) &&
    value.expiresAt > value.issuedAt &&
    value.issuedAt <= Date.now() + MAX_CLOCK_SKEW_MS
  );
}

function validPublicJwk(value) {
  return (
    value &&
    value.kty === "EC" &&
    value.crv === "P-256" &&
    typeof value.x === "string" &&
    typeof value.y === "string" &&
    !value.d
  );
}

function normalizeObjects(value, mode = "encrypted") {
  if (!Array.isArray(value) || value.length < 1 || value.length > MAX_OBJECTS) return null;
  const indexes = new Set();
  let total = 0;
  const result = [];
  for (const raw of value) {
    const index = Number(raw?.index);
    const bytes = Number(mode === "plain" ? raw?.bytes ?? raw?.objectBytes : raw?.cipherBytes);
    const sha256 = String(mode === "plain" ? raw?.sha256 ?? raw?.objectSha256 : raw?.cipherSha256 || "").toLowerCase();
    if (
      !Number.isSafeInteger(index) ||
      index < 0 ||
      indexes.has(index) ||
      !Number.isSafeInteger(bytes) ||
      bytes < 1 ||
      !/^[a-f0-9]{64}$/.test(sha256)
    ) {
      return null;
    }
    indexes.add(index);
    total += bytes;
    if (total > MAX_TRANSFER_BYTES) return null;
    if (mode === "plain") {
      const name = safeObjectName(raw?.name);
      const mime = safeMime(raw?.mime);
      if (!name) return null;
      result.push({ index, bytes, sha256, name, mime });
    } else {
      result.push({ index, cipherBytes: bytes, cipherSha256: sha256 });
    }
  }

  result.sort((a, b) => a.index - b.index);
  return result;
}

function objectBytes(value) {
  return Number(value?.bytes ?? value?.cipherBytes ?? 0);
}

function objectSha256(value) {
  return String(value?.sha256 ?? value?.cipherSha256 ?? "");
}

function safeObjectName(value) {
  if (typeof value !== "string") return null;
  const name = value.trim();
  if (!name || name === "." || name === ".." || name.length > 240 ||
      name.includes("/") || name.includes("\\") || name.includes("\0") ||
      /^[A-Za-z]:/.test(name)) return null;
  return name;
}

function safeMime(value) {
  if (typeof value !== "string" || !value.trim()) return "application/octet-stream";
  const mime = value.trim();
  return /^[A-Za-z0-9!#$&^_.+-]+\/[A-Za-z0-9!#$&^_.+-]+$/.test(mime)
    ? mime.slice(0, 120)
    : "application/octet-stream";
}

async function verifyEs256(publicJwk, data, signature) {
  try {
    const key = await crypto.subtle.importKey(
      "jwk",
      { ...publicJwk, ext: true, key_ops: ["verify"] },
      { name: "ECDSA", namedCurve: "P-256" },
      false,
      ["verify"],
    );
    return await crypto.subtle.verify(
      { name: "ECDSA", hash: "SHA-256" },
      key,
      fromBase64Url(signature),
      data,
    );
  } catch {
    return false;
  }
}

async function publicKeyFingerprint(jwk) {
  return sha256Hex(canonicalBytes(jwk));
}

function workspaceIdForFingerprint(fingerprint) {
  return `ws_${fingerprint.slice(0, 32)}`;
}

function canonicalBytes(value) {
  return new TextEncoder().encode(canonicalize(value));
}

async function sha256Hex(value) {
  const digest = await crypto.subtle.digest("SHA-256", value);
  return [...new Uint8Array(digest)].map((item) => item.toString(16).padStart(2, "0")).join("");
}

function fromBase64Url(value) {
  if (typeof value !== "string" || value.length > 2048) throw new TypeError("Invalid base64url");
  const padded = value.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((value.length + 3) % 4);
  const binary = atob(padded);
  return Uint8Array.from(binary, (character) => character.charCodeAt(0));
}

function randomId(bytes) {
  const value = crypto.getRandomValues(new Uint8Array(bytes));
  let binary = "";
  for (const item of value) binary += String.fromCharCode(item);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
}

function validId(value) {
  return typeof value === "string" && /^[A-Za-z0-9_-]{8,128}$/.test(value);
}

const P2P_SIGNAL_TYPES = new Set(["offer", "answer", "ice", "connected", "failed"]);

function validP2PSignalData(value) {
  if (value === null || value === undefined) return false;
  if (typeof value !== "object" && typeof value !== "string") return false;
  try {
    const encoded = canonicalize(value);
    return encoded.length <= MAX_P2P_SIGNAL_BYTES;
  } catch {
    return false;
  }
}

function nextP2PState(current, signalType) {
  if (signalType === "failed") return "failed";
  if (signalType === "connected") return "connected";
  if (signalType === "offer") return "offer-sent";
  if (signalType === "answer") return "answer-sent";
  return current;
}

function objectKey(workspaceId, transferId, index) {
  return `${workspaceId}/${transferId}/${String(index).padStart(6, "0")}.cipher`;
}

function uploadKey(transferId, index) {
  return `upload:${transferId}:${String(index).padStart(6, "0")}`;
}

function canAccessTransfer(session, transfer) {
  return (
    session.workspaceId === transfer.workspaceId &&
    (session.deviceId === transfer.senderDeviceId ||
      session.deviceId === transfer.recipientDeviceId)
  );
}

async function readJson(request) {
  const contentType = request.headers.get("Content-Type") || "";
  if (!contentType.includes("application/json")) return null;
  try {
    return await request.json();
  } catch {
    return null;
  }
}

function normalizeInventory(body) {
  if (!body || typeof body !== "object" || Array.isArray(body)) return null;
  const nonNegativeCount = (value) => Number.isSafeInteger(value) && value >= 0 && value <= 1_000_000;
  const inventory = {};
  if (nonNegativeCount(body.workCount)) inventory.workCount = body.workCount;
  if (typeof body.appVersion === "string" && body.appVersion.length <= 64) {
    inventory.appVersion = body.appVersion;
  }
  if (nonNegativeCount(body.versionCode)) inventory.versionCode = body.versionCode;
  if (typeof body.updateCapability === "string" && body.updateCapability.length <= 64) {
    inventory.updateCapability = body.updateCapability;
  }
  if (body.workCounts && typeof body.workCounts === "object" && !Array.isArray(body.workCounts)) {
    const workCounts = {};
    for (const key of ["total", "conversion", "traffic", "uncategorized"]) {
      if (nonNegativeCount(body.workCounts[key])) workCounts[key] = body.workCounts[key];
    }
    if (Object.keys(workCounts).length > 0) inventory.workCounts = workCounts;
  }
  return Object.keys(inventory).length > 0 ? inventory : null;
}

async function discardRequestBody(request) {
  if (request.body && !request.body.locked) await request.body.cancel();
}

function json(value, status = 200) {
  return new Response(JSON.stringify(value), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
    },
  });
}

function problem(status, code, message) {
  return json({ ok: false, code, message }, status);
}

function safeError(error) {
  return {
    name: error instanceof Error ? error.name : "Error",
    message: error instanceof Error ? error.message : String(error),
  };
}
