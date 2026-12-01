import assert from "node:assert/strict";
import { canonicalize } from "../src/relay-core.js";

const baseUrl = process.env.RELAY_BASE_URL || "http://127.0.0.1:8791";

function base64Url(bytes) {
  return Buffer.from(bytes).toString("base64url");
}

async function generateIdentity() {
  const pair = await crypto.subtle.generateKey(
    { name: "ECDSA", namedCurve: "P-256" },
    true,
    ["sign", "verify"],
  );
  const publicKey = await crypto.subtle.exportKey("jwk", pair.publicKey);
  delete publicKey.key_ops;
  delete publicKey.ext;
  return { pair, publicKey };
}

async function sign(privateKey, value) {
  const signature = await crypto.subtle.sign(
    { name: "ECDSA", hash: "SHA-256" },
    privateKey,
    new TextEncoder().encode(canonicalize(value)),
  );
  return base64Url(signature);
}

async function workspaceIdFor(publicKey) {
  const digest = await crypto.subtle.digest(
    "SHA-256",
    new TextEncoder().encode(canonicalize(publicKey)),
  );
  return `ws_${Buffer.from(digest).toString("hex").slice(0, 32)}`;
}

async function request(path, { method = "GET", workspaceId, token, body, bytes } = {}) {
  const headers = {};
  if (workspaceId) headers["X-Workspace-Id"] = workspaceId;
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (bytes !== undefined) headers["Content-Length"] = String(bytes.byteLength);
  return fetch(`${baseUrl}${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : bytes,
  });
}

async function createSession(certificate, certificateSignature, identity) {
  let response = await request("/v1/challenges", {
    method: "POST",
    body: { workspaceId: certificate.workspaceId, deviceId: certificate.deviceId },
  });
  assert.equal(response.status, 201);
  const challenge = await response.json();
  response = await request("/v1/sessions", {
    method: "POST",
    body: {
      certificate,
      certificateSignature,
      challengeId: challenge.challengeId,
      challengeSignature: await sign(identity.pair.privateKey, challenge),
    },
  });
  assert.equal(response.status, 201);
  return (await response.json()).token;
}

const health = await request("/v1/health");
assert.equal(health.status, 200);
assert.equal((await health.json()).protocol, 1);

const admin = await generateIdentity();
const member = await generateIdentity();
const now = Date.now();
const adminCertificate = {
  version: 1,
  workspaceId: await workspaceIdFor(admin.publicKey),
  deviceId: "device_admin_smoke",
  deviceName: "素材投送中控 CI",
  role: "admin",
  signingPublicKey: admin.publicKey,
  agreementPublicKey: admin.publicKey,
  serial: 1,
  issuedAt: now,
  expiresAt: now + 24 * 60 * 60 * 1000,
};
const adminCertificateSignature = await sign(admin.pair.privateKey, adminCertificate);
let response = await request("/v1/workspaces/register", {
  method: "POST",
  body: {
    certificate: adminCertificate,
    certificateSignature: adminCertificateSignature,
  },
});
assert.equal(response.status, 201);

const memberCertificate = {
  ...adminCertificate,
  deviceId: "device_member_smoke",
  deviceName: "远程接收测试手机",
  role: "member",
  signingPublicKey: member.publicKey,
  agreementPublicKey: member.publicKey,
};
const memberCertificateSignature = await sign(admin.pair.privateKey, memberCertificate);
const memberToken = await createSession(memberCertificate, memberCertificateSignature, member);
const adminToken = await createSession(adminCertificate, adminCertificateSignature, admin);

// Opt-in comparison runs against the local Worker only and counts real HTTP calls.
const measured = process.env.RELAY_IDLE_PROBE === "1";
if (measured) assert.match(baseUrl, /^http:\/\/127\.0\.0\.1:/);
let notifications;
if (measured) {
  const { WebSocket } = await import("undici");
  const socket = new WebSocket(baseUrl.replace(/^http/, "ws") + "/v1/socket", {
    headers: { Authorization: `Bearer ${memberToken}`, "X-Workspace-Id": adminCertificate.workspaceId },
  });
  const waiters = new Map();
  const received = new Map();
  socket.addEventListener("message", ({ data }) => {
    const event = JSON.parse(data);
    received.set(event.type, event);
    waiters.get(event.type)?.(event);
  });
  const waitFor = async (type) => {
    if (received.has(type)) return received.get(type);
    return new Promise((resolve, reject) => {
      const timeout = setTimeout(() => reject(new Error(`Missing ${type}`)), 3500);
      waiters.set(type, (event) => { clearTimeout(timeout); resolve(event); });
    });
  };
  const ready = await waitFor("ready");
  assert.equal(ready.deviceId, memberCertificate.deviceId);
  const workspaceId = adminCertificate.workspaceId;
  const read = async () => {
    const start = performance.now();
    const response = await request("/v1/p2p/sessions", { workspaceId, token: memberToken });
    assert.equal(response.status, 200);
    await response.json();
    return performance.now() - start;
  };
  const report = {};
  for (const [mode, interval] of [["baseline", 1500], ["candidate", 15000]]) {
    const durations = [];
    const until = performance.now() + 16000;
    while (performance.now() < until) {
      durations.push(await read());
      await new Promise((resolve) => setTimeout(resolve, Math.min(interval, Math.max(0, until - performance.now()))));
    }
    durations.sort((a, b) => a - b);
    report[mode] = { requests: durations.length, p95Ms: Math.round(durations.at(-1)) };
  }
  const offeredAt = performance.now();
  const offer = await request("/v1/p2p/sessions", {
    method: "POST", workspaceId, token: adminToken,
    body: { recipientDeviceId: memberCertificate.deviceId },
  });
  assert.equal(offer.status, 201);
  const offered = (await offer.json()).p2p;
  assert.equal((await waitFor("p2p-session-ready")).sessionId, offered.sessionId);
  report.notificationMs = Math.round(performance.now() - offeredAt);
  report.afterWakeHttpMs = Math.round(await read());
  console.log("Local idle HTTP probe", JSON.stringify(report));
  notifications = { waitFor, socket };
}
if (process.env.RELAY_LEGACY_R2_SMOKE === "1") {
  assert.match(baseUrl, /^http:\/\/127\.0\.0\.1:/);
  await checkLegacyR2();
} else {
  const workspaceId = adminCertificate.workspaceId;
  const stats = await request("/v1/stats", { workspaceId, token: adminToken });
  assert.equal(stats.status, 200);
  assert.deepEqual((await stats.json()).r2Protection, {
    enabled: false, reason: "r2_usage_unavailable", accountBillingUsage: null,
  });
  const blockedRequests = [
    ["/v1/transfers", { method: "POST", body: {} }],
    ["/v1/transfers/legacy_transfer/objects/0", { method: "PUT", bytes: new Uint8Array(1024 * 1024) }],
    ["/v1/catalog", { method: "GET" }],
    ["/v1/catalog/thumbs/work.jpg", { method: "GET" }],
    ["/v1/catalog/pulls/legacy_pull/file", { method: "GET" }],
  ];
  for (const [path, options] of blockedRequests) {
    const denied = await request(path, { workspaceId, token: adminToken, ...options });
    assert.equal(denied.status, 503, path);
    assert.equal((await denied.json()).code, "r2_usage_unavailable", path);
  }
  const p2p = await request("/v1/p2p/sessions", {
    method: "POST", workspaceId, token: adminToken,
    body: { recipientDeviceId: memberCertificate.deviceId },
  });
  assert.equal(p2p.status, 201);
  const sessionId = (await p2p.json()).p2p.sessionId;
  const incoming = await request(`/v1/p2p/sessions/${sessionId}`, {
    workspaceId, token: memberToken,
  });
  assert.equal(incoming.status, 200);
  const p2pList = await request("/v1/p2p/sessions", { workspaceId, token: memberToken });
  assert.equal(p2pList.status, 200);
  const devices = await p2pList.json();
  assert.equal(devices.indexReady, true);
  const projection = devices.sessions.find(session => session.sessionId === sessionId);
  assert.ok(projection);
  assert.equal(projection.signals, undefined);
  notifications?.socket.close();
  console.log("Remote relay HTTP/DO R2-closed and P2P signaling smoke test passed");
}

async function checkLegacyR2() {
  let response;
  const publicWork = crypto.getRandomValues(new Uint8Array(64));
  const publicWorkSha256 = Buffer.from(
    await crypto.subtle.digest("SHA-256", publicWork),
  ).toString("hex");
  response = await request("/v1/transfers", {
    method: "POST",
    workspaceId: adminCertificate.workspaceId,
    token: adminToken,
    body: {
      mode: "plain",
      recipientDeviceId: memberCertificate.deviceId,
      objects: [{ index: 0, bytes: publicWork.byteLength, sha256: publicWorkSha256,
        name: "album-folder-公开测试作品[泛].zip", mime: "application/zip" }],
    },
  });
  assert.equal(response.status, 201);
  const transferId = (await response.json()).transferId;

  response = await request(`/v1/transfers/${transferId}/objects/0`, {
    method: "PUT",
    workspaceId: adminCertificate.workspaceId,
    token: adminToken,
    bytes: publicWork,
  });
  assert.equal(response.status, 200);
  response = await request(`/v1/transfers/${transferId}/commit`, {
    method: "POST",
    workspaceId: adminCertificate.workspaceId,
    token: adminToken,
    body: {},
  });
  assert.equal(response.status, 200);

  if (notifications) {
    assert.equal((await notifications.waitFor("transfer-ready")).transferId, transferId);
    notifications.socket.close();
  }

  for (let attempt = 0; attempt < 5; attempt += 1) {
    response = await request(`/v1/transfers/${transferId}/objects/0`, {
      workspaceId: adminCertificate.workspaceId,
      token: memberToken,
    });
    if (response.status !== 500) break;
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
  assert.equal(response.status, 200);
  assert.deepEqual(new Uint8Array(await response.arrayBuffer()), publicWork);

  response = await request(`/v1/transfers/${transferId}/ack`, {
    method: "POST",
    workspaceId: adminCertificate.workspaceId,
    token: memberToken,
    body: {},
  });
  assert.equal(response.status, 200);
  assert.equal((await response.json()).objectsDeleted, true);

  response = await request(`/v1/transfers/${transferId}/objects/0`, {
    workspaceId: adminCertificate.workspaceId,
    token: memberToken,
  });
  assert.equal(response.status, 404);

  if (process.env.RELAY_PULL_INDEX_SMOKE === "1") {
    assert.match(baseUrl, /^http:\/\/127\.0\.0\.1:/);
    const workspaceId = adminCertificate.workspaceId;
    const adminRequest = (path, options = {}) => request(path, { workspaceId, token: adminToken, ...options });
    const memberRequest = (path, options = {}) => request(path, { workspaceId, token: memberToken, ...options });
    const pendingPath = "/v1/catalog/pulls/pending";
    assert.equal((await memberRequest(pendingPath)).status, 403);
    assert.equal((await adminRequest("/v1/catalog", { method: "PUT", body: {
      works: [{ workId: "album-index-smoke", title: "Index smoke", files: ["P1.jpg"] }],
    } })).status, 200);
    const add = await memberRequest("/v1/catalog/pull", { method: "POST", body: {
      workId: "album-index-smoke", fileName: "P1.jpg",
    } });
    assert.equal(add.status, 201);
    const { pull } = await add.json();
    const list = await (await adminRequest(pendingPath)).json();
    assert.equal(list.indexReady, true);
    assert.deepEqual(list.pulls.map(record => record.pullId), [pull.pullId]);
    const bytes = new Uint8Array([1, 2, 3, 4]);
    const sha = Buffer.from(await crypto.subtle.digest("SHA-256", bytes)).toString("hex");
    const filePath = `/v1/catalog/pulls/${pull.pullId}/file`;
    const put = await fetch(`${baseUrl}${filePath}`, {
      method: "PUT", headers: { Authorization: `Bearer ${adminToken}`,
        "X-Workspace-Id": workspaceId, "X-Object-Sha256": sha,
        "Content-Length": String(bytes.byteLength) }, body: bytes,
    });
    assert.equal(put.status, 200);
    assert.deepEqual((await (await adminRequest(pendingPath)).json()).pulls, []);
    const ack = await memberRequest(`/v1/catalog/pulls/${pull.pullId}/ack`, { method: "POST", body: {} });
    assert.equal(ack.status, 200);
    console.log("Local durable pull index smoke test passed");
  }

  console.log("Remote relay HTTP/DO/R2 smoke test passed");
}
