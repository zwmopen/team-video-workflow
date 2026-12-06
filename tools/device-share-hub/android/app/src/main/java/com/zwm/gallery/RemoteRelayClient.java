package com.zwm.gallery;

import android.content.Context;
import android.content.SharedPreferences;
import android.os.Build;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONObject;

import okhttp3.MediaType;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.RequestBody;
import okhttp3.Response;

import java.io.BufferedInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;

/**
 * Pure-Java Cloudflare Relay HTTP client for Android:
 * - ES256 challenge/session authentication (matches Worker `verifyEs256`)
 * - `/v1/presence` heartbeat + `/v1/inbox` polling
 * - HTTP Range 206 resumable object download + SHA-256 verification before ACK
 * - Authenticated Remote Online Album (`/v1/catalog/*`, on-demand HD pull + immediate R2 cleanup)
 * - LAN auto-enrollment (`/api/online/remote-enroll`) & `/v1/stats`
 */
public final class RemoteRelayClient {
    private static final String TAG = "RemoteRelayClient";
    private static final String PREFS = "device_share";
    private static final int CONNECT_TIMEOUT_MS = 10_000;
    private static final int READ_TIMEOUT_MS = 25_000;
    private static final int OBJECT_READ_TIMEOUT_MS = 90_000;
    private static volatile Session cachedSession;
    private static String unavailableEndpoint = "";
    private static long unavailableUntil;
    private static final Object SESSION_LOCK = new Object();

    private static final MediaType JSON = MediaType.get("application/json; charset=utf-8");
    private static final OkHttpClient HTTP = new OkHttpClient.Builder()
            .connectTimeout(CONNECT_TIMEOUT_MS, java.util.concurrent.TimeUnit.MILLISECONDS)
            .readTimeout(READ_TIMEOUT_MS, java.util.concurrent.TimeUnit.MILLISECONDS)
            .dns(new RelayDns())
            .followRedirects(false)
            .followSslRedirects(false)
            .build();
    private static final OkHttpClient OBJECT_HTTP = HTTP.newBuilder()
            .readTimeout(OBJECT_READ_TIMEOUT_MS, java.util.concurrent.TimeUnit.MILLISECONDS)
            .build();

    private static final OkHttpClient LOCAL_PROXY = HTTP.newBuilder()
            .proxy(new java.net.Proxy(java.net.Proxy.Type.HTTP,
                    new java.net.InetSocketAddress("127.0.0.1", 7890)))
            .build();
    private static final OkHttpClient LOCAL_PROXY_OBJECT = LOCAL_PROXY.newBuilder()
            .readTimeout(OBJECT_READ_TIMEOUT_MS, java.util.concurrent.TimeUnit.MILLISECONDS)
            .build();
    private static final OkHttpClient DIRECT_PROBE = HTTP.newBuilder()
            .callTimeout(3, java.util.concurrent.TimeUnit.SECONDS).build();
    private static final OkHttpClient PROXY_PROBE = LOCAL_PROXY.newBuilder()
            .callTimeout(3, java.util.concurrent.TimeUnit.SECONDS).build();
    private static final Object ROUTE_LOCK = new Object();
    private static long routeExpiresAt;
    private static boolean useExistingLocalProxy;

    private static OkHttpClient relayHttp(Request request, boolean object) {
        String defaultHost = okhttp3.HttpUrl.get(RemoteRelayProfile.DEFAULT_ENDPOINT).host();
        if (!request.url().isHttps() || !defaultHost.equals(request.url().host())) {
            return object ? OBJECT_HTTP : HTTP;
        }
        synchronized (ROUTE_LOCK) {
            long now = android.os.SystemClock.elapsedRealtime();
            if (now >= routeExpiresAt) {
                Request health = new Request.Builder().url(RemoteRelayProfile.DEFAULT_ENDPOINT + "/v1/health").build();
                boolean direct = probeRelay(DIRECT_PROBE, health);
                useExistingLocalProxy = !direct && probeRelay(PROXY_PROBE, health);
                routeExpiresAt = now + (direct || useExistingLocalProxy ? 60_000L : 10_000L);
            }
            if (useExistingLocalProxy) return object ? LOCAL_PROXY_OBJECT : LOCAL_PROXY;
            return object ? OBJECT_HTTP : HTTP;
        }
    }

    private static boolean probeRelay(OkHttpClient client, Request health) {
        try (Response response = client.newCall(health).execute()) {
            return response.isSuccessful();
        } catch (java.io.IOException unavailable) {
            return false;
        }
    }

    private static Request.Builder relayRequest(String url, String token, String workspaceId) {
        Request.Builder request = new Request.Builder().url(url)
                .header("User-Agent", "DeviceShareHub-Android");
        if (workspaceId != null && !workspaceId.isEmpty()) request.header("X-Workspace-Id", workspaceId);
        if (token != null && !token.isEmpty()) request.header("Authorization", "Bearer " + token);
        return request;
    }

    public static final class Session {
        public final String endpoint;
        public final String workspaceId;
        public final String deviceId;
        public final String token;
        public final long expiresAtMs;

        private final java.util.function.BooleanSupplier r2Enabled;

        Session(String endpoint, String workspaceId, String deviceId, String token, long expiresAtMs) {
            this(() -> false, endpoint, workspaceId, deviceId, token, expiresAtMs);
        }

        Session(java.util.function.BooleanSupplier r2Enabled, String endpoint, String workspaceId, String deviceId, String token, long expiresAtMs) {
            this.r2Enabled = r2Enabled;
            this.endpoint = endpoint;
            this.workspaceId = workspaceId;
            this.deviceId = deviceId;
            this.token = token;
            this.expiresAtMs = expiresAtMs;
        }

        public boolean isExpired() {
            return expiresAtMs > 0 && System.currentTimeMillis() >= expiresAtMs - 120_000L;
        }
    }

    private RemoteRelayClient() {}

    public static Session ensureSession(Context context) throws Exception {
        RemoteRelayProfile.Stored profile = RemoteRelayProfile.load(context);
        if (profile == null) {
            throw new IllegalStateException("设备尚未获取云端工作区凭证，请连接一次电脑 Wi-Fi 自动授权");
        }
        synchronized (SESSION_LOCK) {
            Session s = cachedSession;
            if (s != null && !s.isExpired()
                    && s.workspaceId.equals(profile.workspaceId)
                    && s.deviceId.equals(profile.deviceId)
                    && (s.endpoint.equals(profile.endpoint) || s.endpoint.equals(profile.backupEndpoint))) {
                return s;
            }
            boolean backupFirst = !profile.backupEndpoint.isEmpty()
                    && profile.endpoint.equals(unavailableEndpoint)
                    && android.os.SystemClock.elapsedRealtime() < unavailableUntil;
            String first = backupFirst ? profile.backupEndpoint : profile.endpoint;
            String second = backupFirst ? profile.endpoint : profile.backupEndpoint;
            cachedSession = authenticateWithFallback(first, second,
                    endpoint -> createSession(context, profile, endpoint));
            return cachedSession;
        }
    }

    interface SessionAuthenticator {
        Session authenticate(String endpoint) throws Exception;
    }

    static Session authenticateWithFallback(String first, String second, SessionAuthenticator authenticator)
            throws Exception {
        try {
            return authenticator.authenticate(first);
        } catch (Exception failure) {
            if (second.isEmpty() || !endpointUnavailable(failure)) throw failure;
            return authenticator.authenticate(second);
        }
    }

    private static Session createSession(Context context, RemoteRelayProfile.Stored profile, String endpoint)
            throws Exception {
            RemoteIdentity id = RemoteIdentity.loadOrCreate(context);
            JSONObject chReq = new JSONObject();
            chReq.put("workspaceId", profile.workspaceId);
            chReq.put("deviceId", profile.deviceId);
            JSONObject challenge = requestJson(
                    endpoint + "/v1/challenges",
                    "POST",
                    null,
                    profile.workspaceId,
                    chReq.toString());

            String chId = challenge.getString("challengeId");
            String chSig = RemoteProtocol.signEs256P1363(id.signingPrivateKey, challenge);

            JSONObject sesReq = new JSONObject();
            sesReq.put("certificate", profile.certificate);
            sesReq.put("certificateSignature", profile.certificateSignature);
            sesReq.put("challengeId", chId);
            sesReq.put("challengeSignature", chSig);
            JSONObject sesJson = requestJson(
                    endpoint + "/v1/sessions",
                    "POST",
                    null,
                    profile.workspaceId,
                    sesReq.toString());
            String token = sesJson.getString("token");
            long exp = sesJson.optLong("expiresAt", System.currentTimeMillis() + 3600_000L);
            Context app = context.getApplicationContext();
            return new Session(() -> RemoteRelayProfile.isChannelEnabled(app, RemoteRelayProfile.Channel.R2), endpoint, profile.workspaceId, profile.deviceId, token, exp);
    }

    private static boolean endpointUnavailable(Exception failure) {
        return failure instanceof java.io.IOException
                || (failure instanceof HttpStatusException && ((HttpStatusException) failure).statusCode >= 500);
    }

    private static void markEndpointUnavailable(String token) {
        Session current = cachedSession;
        if (current == null || token == null || !token.equals(current.token)) return;
        synchronized (SESSION_LOCK) {
            if (cachedSession != current) return;
            unavailableUntil = android.os.SystemClock.elapsedRealtime() + 45_000L;
            unavailableEndpoint = current.endpoint;
            cachedSession = null;
        }
    }

    public static void invalidateSession() {
        cachedSession = null;
    }

    public static void requestLanAlbumAccess(Context context, String pcBaseUrl,
                                             OnlineGalleryClient.Callback<Boolean> callback) {
        android.os.Handler main = new android.os.Handler(android.os.Looper.getMainLooper());

        new Thread(() -> {
            HttpURLConnection conn = null;
            try {
                RemoteIdentity identity = RemoteIdentity.loadOrCreate(context);
                SharedPreferences prefs = context.getApplicationContext()
                        .getSharedPreferences(PREFS, Context.MODE_PRIVATE);
                String deviceId = prefs.getString("deviceId", "").trim();
                if (deviceId.isEmpty()) throw new java.io.IOException("设备身份尚未就绪，请稍后重试");
                String deviceName = prefs.getString("deviceName", Build.MANUFACTURER + " " + Build.MODEL).trim();

                JSONObject body = new JSONObject();
                body.put("deviceId", deviceId);
                body.put("deviceName", deviceName);
                body.put("purpose", "access_request");
                body.put("requestId", java.util.UUID.randomUUID().toString());
                body.put("signingPublicKey", identity.signingPublicJwk);
                body.put("agreementPublicKey", identity.signingPublicJwk);

                conn = (HttpURLConnection) new URL(pcBaseUrl + "/api/online/remote-enroll").openConnection();
                conn.setInstanceFollowRedirects(false);
                conn.setRequestMethod("POST");
                conn.setConnectTimeout(4000);
                conn.setReadTimeout(12000);
                conn.setDoOutput(true);
                conn.setRequestProperty("User-Agent", "DeviceShareHub-Android/0.8.139");
                conn.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                byte[] out = body.toString().getBytes(StandardCharsets.UTF_8);
                conn.setFixedLengthStreamingMode(out.length);
                try (OutputStream os = conn.getOutputStream()) {
                    os.write(out);
                }
                int code = conn.getResponseCode();
                boolean success = code >= 200 && code < 300;
                InputStream stream = success ? conn.getInputStream() : conn.getErrorStream();
                String resp = stream == null ? "{}" : readStreamText(stream);
                JSONObject parsed = new JSONObject(resp);
                if (success && parsed.optBoolean("ok", false)) {
                    if (!parsed.optBoolean("localApproved", false)) {
                        RemoteRelayProfile.save(context, resp);
                        cachedSession = null;
                    }
                    main.post(() -> callback.onSuccess(true));
                } else if (code == 403 && "approval_pending".equals(parsed.optString("code"))) {
                    main.post(() -> callback.onSuccess(false));
                } else {
                    throw new java.io.IOException(parsed.optString("message", parsed.optString("error", "电脑未接受申请")));
                }
            } catch (Exception e) {
                main.post(() -> callback.onError(e));
            } finally {
                if (conn != null) {
                    try { conn.disconnect(); } catch (Throwable ignored) {}
                }
            }
        }, "remote-lan-enroll").start();
    }

    public static void heartbeat(Session session, JSONObject inventory) throws Exception {
        JSONObject payload = new JSONObject();
        if (inventory != null) {
            payload.put("inventory", inventory);
        }
        requestJson(
                session.endpoint + "/v1/presence",
                "POST",
                session.token,
                session.workspaceId,
                payload.toString());
    }

    public static JSONArray listInbox(Session session) throws Exception {
        JSONObject res = requestJson(
                session.endpoint + "/v1/inbox",
                "GET",
                session.token,
                session.workspaceId,
                null);
        JSONArray arr = res.optJSONArray("transfers");
        return arr != null ? arr : new JSONArray();
    }

    public static void ackTransfer(Session session, String transferId) throws Exception {
        requestJson(
                session.endpoint + "/v1/transfers/" + transferId + "/ack",
                "POST",
                session.token,
                session.workspaceId,
                "{}");
    }

    public static JSONObject fetchStats(Session session) throws Exception {
        return requestJson(
                session.endpoint + "/v1/stats",
                "GET",
                session.token,
                session.workspaceId,
                null);
    }

    public static JSONObject fetchCatalogManifest(Session session) throws Exception {
        return requestJson(
                session.endpoint + "/v1/catalog",
                "GET",
                session.token,
                session.workspaceId,
                null);
    }

    private static final class R2DisabledException extends IllegalStateException {
        R2DisabledException() { super("R2 disabled"); }
    }

    private static void requireR2(Session session) {
        if (!session.r2Enabled.getAsBoolean()) throw new R2DisabledException();
    }

    public static byte[] downloadCatalogThumb(Session session, String thumbKey) throws Exception {
        return downloadSmallBytes(session,
                session.endpoint + "/v1/catalog/thumbs/" + thumbKey,
                session.token,
                session.workspaceId,
                768 * 1024);
    }

    public static void recordCatalogWorkUsed(Session session, String workId) throws Exception {
        JSONObject body = new JSONObject();
        body.put("workId", workId);
        requestJson(
                session.endpoint + "/v1/catalog/use-work",
                "POST",
                session.token,
                session.workspaceId,
                body.toString());
    }

    /**
     * Pulls an untouched HD original from the PC catalog on-demand via R2,
     * with Range resume, SHA-256 verification, and immediate ACK cleanup.
     */
    public static void pullCatalogOriginal(Session session, String workId, String fileName, File destFile) throws Exception {
        requireR2(session);
        long startedAt = android.os.SystemClock.elapsedRealtime();
        JSONObject body = new JSONObject();
        body.put("workId", workId);
        body.put("fileName", fileName);
        JSONObject created = requestJson(
                session.endpoint + "/v1/catalog/pull",
                "POST",
                session.token,
                session.workspaceId,
                body.toString());
        JSONObject pull = created.getJSONObject("pull");
        String pullId = pull.getString("pullId");
        String fileUrl = session.endpoint + "/v1/catalog/pulls/" + pullId + "/file";

        // Register before the first read so a ready event can wake this download. The existing
        // presence socket is reused; bounded HTTP retries cover missed or unavailable events.
        CatalogPullReadySignal.Waiter readyEvent = CatalogPullReadySignal.register(session.workspaceId, pullId);
        long deadline = android.os.SystemClock.elapsedRealtime() + CatalogPullRetryPolicy.DEADLINE_MS;
        Exception lastErr = null;
        boolean downloaded = false;
        int retryIndex = 0;
        try {
            while (android.os.SystemClock.elapsedRealtime() < deadline) {
                try {
                    downloadWithResumeAndVerify(session,
                            fileUrl,
                            session.token,
                            session.workspaceId,
                            -1L,
                            null,
                            destFile);
                    downloaded = true;
                    break;
                } catch (HttpStatusException hse) {
                    lastErr = hse;
                    if (!CatalogPullRetryPolicy.isNotReady(hse.statusCode, hse.errorCode)) throw hse;
                    long remainingMs = deadline - android.os.SystemClock.elapsedRealtime();
                    if (remainingMs <= 0) break;
                    readyEvent.await(Math.min(CatalogPullRetryPolicy.retryDelayMillis(retryIndex++), remainingMs));
                }
            }
        } finally {
            readyEvent.close();
        }
        if (!downloaded) {
            throw lastErr != null ? lastErr : new IllegalStateException("等待电脑上传原图超时（电脑可能不在线）");
        }
        // Immediately ACK so R2 deletes temporary original blob cleanly
        requestJson(
                session.endpoint + "/v1/catalog/pulls/" + pullId + "/ack",
                "POST",
                session.token,
                session.workspaceId,
                "{}");
        Log.i(TAG, "Catalog R2 pull completed kind="
                + (fileName.startsWith("__preview__:") ? "source-preview"
                : fileName.startsWith("__src__:") ? "source-original" : "output-original")
                + " bytes=" + destFile.length()
                + " elapsedMs=" + (android.os.SystemClock.elapsedRealtime() - startedAt));
    }

    public static void downloadTransferObject(Session session, String transferId, int index,
                                              long expectedBytes, String expectedSha256,
                                              File destFile) throws Exception {
        String url = session.endpoint + "/v1/transfers/" + transferId + "/objects/" + index;
        downloadWithResumeAndVerify(session, url, session.token, session.workspaceId, expectedBytes, expectedSha256, destFile);
    }

    private static void downloadWithResumeAndVerify(Session session, String urlStr, String token, String workspaceId,
                                                   long expectedBytes, String expectedSha256,
                                                   File destFile) throws Exception {
        File parent = destFile.getParentFile();
        if (parent != null && !parent.exists()) parent.mkdirs();
        File partFile = new File(parent, destFile.getName() + ".part");

        for (int attempt = 1; attempt <= 3; attempt++) {
            requireR2(session);
            long existingLen = partFile.isFile() ? partFile.length() : 0L;
            if (expectedBytes > 0 && existingLen > expectedBytes) {
                partFile.delete();
                existingLen = 0L;
            }
            Request.Builder request = relayRequest(urlStr, token, workspaceId);
            if (existingLen > 0) request.header("Range", "bytes=" + existingLen + "-");
            Request call = request.build();
            try (Response response = relayHttp(call, true).newCall(call).execute()) {
                int code = response.code();
                if (code == 416) {
                    partFile.delete();
                    continue;
                }
                if (code != 200 && code != 206) {
                    throw pullDownloadStatusException(response, code);
                }
                String headerSha = response.header("X-Object-Sha256");
                String wantSha = (expectedSha256 != null && !expectedSha256.isEmpty())
                        ? expectedSha256
                        : (headerSha != null ? headerSha.trim() : "");
                boolean append = (code == 206 && existingLen > 0);
                try (InputStream in = new BufferedInputStream(response.body().byteStream());
                     FileOutputStream out = new FileOutputStream(partFile, append)) {
                    byte[] buf = new byte[64 * 1024];
                    int n;
                    while ((n = in.read(buf)) != -1) {
                        requireR2(session);
                        out.write(buf, 0, n);
                    }
                    out.flush();
                }
                if (expectedBytes > 0 && partFile.length() != expectedBytes) {
                    if (attempt < 3) continue;
                    partFile.delete();
                    throw new IllegalStateException("远程文件大小校验失败");
                }
                if (!wantSha.isEmpty()) {
                    String actualSha = RemoteProtocol.sha256FileHex(partFile);
                    if (!actualSha.equalsIgnoreCase(wantSha)) {
                        partFile.delete();
                        throw new IllegalStateException("远程文件 SHA-256 校验失败");
                    }
                }
                requireR2(session);
                if (destFile.exists()) destFile.delete();
                if (!partFile.renameTo(destFile)) {
                    throw new IllegalStateException("保存下载文件失败");
                }
                return;
            } catch (R2DisabledException disabled) {
                throw disabled;
            } catch (HttpStatusException hse) {
                throw hse;
            } catch (Exception e) {
                if (attempt >= 3) throw e;
                Thread.sleep(600L * attempt);
            }
        }
    }

    private static HttpStatusException pullDownloadStatusException(Response response, int statusCode) {
        String message = "HTTP " + statusCode;
        if (statusCode == 404) {
            try {
                JSONObject payload = new JSONObject(response.peekBody(8192L).string());
                String code = payload.optString("code", payload.optString("error", ""));
                if (CatalogPullRetryPolicy.isNotReady(statusCode, code)) {
                    return new HttpStatusException(statusCode, message, "pull_not_ready");
                }
            } catch (Exception ignored) {
                // Unrecognized responses are terminal. Never expose their contents.
            }
        }
        return new HttpStatusException(statusCode, message);
    }

    private static byte[] downloadSmallBytes(Session session, String urlStr, String token, String workspaceId, int maxBytes) throws Exception {
        requireR2(session);
        Request request = relayRequest(urlStr, token, workspaceId).build();
        try (Response response = relayHttp(request, false).newCall(request).execute()) {
            int code = response.code();
            if (code < 200 || code >= 300) {
                throw new HttpStatusException(code, "HTTP " + code);
            }
            try (InputStream in = new BufferedInputStream(response.body().byteStream());
                 ByteArrayOutputStream bos = new ByteArrayOutputStream()) {
                byte[] buf = new byte[16 * 1024];
                int n;
                int total = 0;
                while ((n = in.read(buf)) != -1) {
                    requireR2(session);
                    total += n;
                    if (total > maxBytes) throw new IllegalStateException("响应超出大小限制");
                    bos.write(buf, 0, n);
                }
                return bos.toByteArray();
            }
        }
    }

    static okhttp3.WebSocket openPresenceSocket(Session session, okhttp3.WebSocketListener listener) {
        Request request = relayRequest(session.endpoint + "/v1/socket", session.token, session.workspaceId).build();
        return relayHttp(request, false).newBuilder().pingInterval(25, java.util.concurrent.TimeUnit.SECONDS)
                .build().newWebSocket(request, listener);
    }

    static JSONObject p2pRequest(Session session, String suffix, JSONObject body) throws Exception {
        return requestJson(session.endpoint + "/v1/p2p/sessions" + suffix,
                body == null ? "GET" : "POST", session.token, session.workspaceId,
                body == null ? null : body.toString());
    }

    public static JSONObject fetchR2Policy(Session session) throws Exception {
        return requestJson(session.endpoint + "/v1/r2/policy",
                "GET", session.token, session.workspaceId, null);
    }

    public static JSONObject updateR2Policy(Session session, boolean enabled, String reason) throws Exception {
        JSONObject body = new JSONObject();
        body.put("enabled", enabled);
        if (reason != null && !reason.trim().isEmpty()) {
            body.put("reason", reason.trim());
        }
        return requestJson(session.endpoint + "/v1/r2/policy",
                "POST", session.token, session.workspaceId, body.toString());
    }

    private static JSONObject requestJson(String urlStr, String method, String token,
                                          String workspaceId, String jsonBody) throws Exception {
        Request.Builder request = relayRequest(urlStr, token, workspaceId).header("Accept", "application/json");
        RequestBody body = jsonBody == null ? null : RequestBody.create(jsonBody, JSON);
        Request call = request.method(method, body).build();
        okhttp3.Call exchange = relayHttp(call, false).newCall(call);
        if (token == null) exchange.timeout().timeout(8, java.util.concurrent.TimeUnit.SECONDS);
        try (Response response = exchange.execute()) {
            int code = response.code();
            String respText = response.body() == null ? "{}" : response.body().string();
            if (code == 401) {
                cachedSession = null;
            }
            if (code < 200 || code >= 300) {
                if (code >= 500) markEndpointUnavailable(token);
                String msg = respText;
                String errorCode = "";
                try {
                    JSONObject errorBody = new JSONObject(respText);
                    msg = errorBody.optString("message", msg);
                    errorCode = errorBody.optString("code", errorBody.optString("error"));
                } catch (Exception ignored) {}
                throw new HttpStatusException(code, msg, errorCode);
            }
            if (respText.trim().isEmpty()) return new JSONObject();
            return new JSONObject(respText);
        } catch (java.io.IOException failure) {
            markEndpointUnavailable(token);
            throw failure;
        }
    }

    private static String readStreamText(InputStream in) throws Exception {
        try (BufferedInputStream bis = new BufferedInputStream(in);
             ByteArrayOutputStream bos = new ByteArrayOutputStream()) {
            byte[] buf = new byte[8192];
            int n;
            while ((n = bis.read(buf)) != -1) {
                bos.write(buf, 0, n);
            }
            return new String(bos.toByteArray(), StandardCharsets.UTF_8);
        }
    }

    public static final class HttpStatusException extends Exception {
        public final int statusCode;
        public final String errorCode;

        public HttpStatusException(int statusCode, String message) {
            this(statusCode, message, "");
        }

        public HttpStatusException(int statusCode, String message, String errorCode) {
            super(message);
            this.statusCode = statusCode;
            this.errorCode = errorCode;
        }
    }
}
