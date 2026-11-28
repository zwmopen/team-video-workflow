// Keep outcome and mutation logs unsampled. Sample only successful routine reads.
const ROUTINE_GET = /^\/v1\/(?:p2p\/sessions(?:\/[A-Za-z0-9_-]+)?|catalog\/(?:events|pulls\/pending)|inbox|outbox|devices)$/;

export function shouldLogRelayRequest(method, path, status, random = Math.random) {
  if (status >= 400) return true;
  if ((method === "GET" && ROUTINE_GET.test(path)) ||
      (method === "POST" && path === "/v1/presence")) {
    return random() < 0.01;
  }
  return true;
}

export function logRelayRequest(method, path, status, startedAt) {
  if (!shouldLogRelayRequest(method, path, status)) return;
  const payload = JSON.stringify({
    level: status >= 500 ? "error" : status >= 400 ? "warn" : "info",
    event: "relay_request",
    requestId: crypto.randomUUID(),
    method,
    path,
    status,
    durationMs: Date.now() - startedAt,
  });
  if (status >= 500) console.error(payload);
  else if (status >= 400) console.warn(payload);
  else console.log(payload);
}