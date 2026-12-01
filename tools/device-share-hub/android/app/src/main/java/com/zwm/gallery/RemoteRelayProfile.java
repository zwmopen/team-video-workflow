package com.zwm.gallery;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONArray;
import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Date;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.TimeZone;

/**
 * Persists enrolled Cloudflare workspace certificate profile, selectable cross-network
 * TransportStrategy, V19 per-channel switches/priorities/timeouts, and R2 80% billing lockout.
 */
public final class RemoteRelayProfile {
    private static final String PREFS = "album_prefs";
    private static final String KEY_PROFILE_JSON = "remoteRelayProfileJson";
    private static final String KEY_STRATEGY = "transportStrategy";
    private static final String KEY_V19_R2_DEFAULT_OFF_MIGRATED = "v19_r2_default_off_migrated";
    private static final String KEY_AUTO_ORDER = "v19_auto_channel_order";
    private static final String KEY_CH_PREFIX = "v19_channel_enabled_";
    private static final String KEY_TIMEOUT_PREFIX = "v19_channel_timeout_";
    private static final String KEY_R2_LOCKED_OUT = "v19_r2_locked_out";
    private static final String KEY_R2_LOCKED_PERIOD = "v19_r2_locked_period";
    private static final String KEY_R2_LOCK_REASON = "v19_r2_lock_reason";
    private static final String KEY_R2_POLICY_SNAPSHOT = "v19_r2_policy_snapshot";
    public static final String DEFAULT_ENDPOINT = "https://zwm-device-share-relay.zwmrpg.workers.dev";
    public static final String ALL_CHANNELS_OFF_MESSAGE = "所有通道均已关闭，无法传送文件";

    public enum Channel {
        USB("usb", "USB", true, 5),
        LAN("lan", "局域网", true, 5),
        P2P("p2p", "P2P", true, 10),
        R2("r2", "R2 云端", false, 15);

        public final String id;
        public final String title;
        public final boolean defaultEnabled;
        public final int defaultTimeoutSec;

        Channel(String id, String title, boolean defaultEnabled, int defaultTimeoutSec) {
            this.id = id;
            this.title = title;
            this.defaultEnabled = defaultEnabled;
            this.defaultTimeoutSec = defaultTimeoutSec;
        }

        public static Channel fromId(String raw) {
            if (raw != null) {
                for (Channel ch : values()) {
                    if (ch.id.equalsIgnoreCase(raw.trim())) return ch;
                }
            }
            return null;
        }
    }

    public enum TransportStrategy {
        AUTO("auto", "自动选择（推荐）", "USB -> 局域网 -> 远程中继/在线相册"),
        USB_FIRST("usb_first", "USB 优先", "适合插线传输，失败自动切换 WiFi/云端"),
        LAN_FIRST("lan_first", "局域网优先", "优先走同一 WiFi 局域网高速通道"),
        P2P_FIRST("p2p_first", "P2P 优先（失败切 R2）", "跨网优先尝试 P2P 直连，不通自动切 R2"),
        R2_FIRST("r2_first", "R2 云端优先", "适合跨网/P2P 不稳定环境，直接走 Cloudflare R2");

        public final String id;
        public final String title;
        public final String detail;

        TransportStrategy(String id, String title, String detail) {
            this.id = id;
            this.title = title;
            this.detail = detail;
        }

        public static TransportStrategy fromId(String id) {
            if (id != null) {
                for (TransportStrategy s : values()) {
                    if (s.id.equalsIgnoreCase(id.trim())) return s;
                }
            }
            return AUTO;
        }
    }

    public static final class Stored {
        public final String endpoint;
        public final String backupEndpoint;
        public final String workspaceId;
        public final String deviceId;
        public final JSONObject certificate;
        public final String certificateSignature;

        Stored(String endpoint, String backupEndpoint, String workspaceId, String deviceId,
               JSONObject certificate, String certificateSignature) {
            this.endpoint = endpoint;
            this.backupEndpoint = backupEndpoint;
            this.workspaceId = workspaceId;
            this.deviceId = deviceId;
            this.certificate = certificate;
            this.certificateSignature = certificateSignature;
        }
    }

    private RemoteRelayProfile() {}

    public static boolean isEnrolled(Context context) {
        return load(context) != null;
    }

    public static synchronized void save(Context context, String rawJson) throws Exception {
        JSONObject obj = new JSONObject(rawJson);
        String endpoint = normalizeEndpoint(obj.optString("endpoint", DEFAULT_ENDPOINT));
        JSONObject cert = obj.getJSONObject("certificate");
        String sig = obj.getString("certificateSignature").trim();
        String wsId = cert.getString("workspaceId").trim();
        String devId = cert.getString("deviceId").trim();
        if (wsId.isEmpty() || devId.isEmpty() || sig.isEmpty()) {
            throw new IllegalArgumentException("远程证书字段不完整");
        }
        JSONObject normalized = new JSONObject();
        normalized.put("endpoint", endpoint);
        if (!backupEndpoint(obj, endpoint, wsId).isEmpty()) {
            normalized.put("relayRoutes", obj.getJSONObject("relayRoutes"));
            normalized.put("relayRoutesSignature", obj.getString("relayRoutesSignature"));
            normalized.put("relayRoutesIssuerKey", obj.getJSONObject("relayRoutesIssuerKey"));
        }
        normalized.put("certificate", cert);
        normalized.put("certificateSignature", sig);
        context.getApplicationContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                .edit()
                .putString(KEY_PROFILE_JSON, normalized.toString())
                .apply();
    }

    public static synchronized Stored load(Context context) {
        try {
            String raw = context.getApplicationContext()
                    .getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                    .getString(KEY_PROFILE_JSON, "");
            if (raw == null || raw.isEmpty()) return null;
            JSONObject obj = new JSONObject(raw);
            String endpoint = normalizeEndpoint(obj.optString("endpoint", DEFAULT_ENDPOINT));
            JSONObject cert = obj.getJSONObject("certificate");
            String sig = obj.getString("certificateSignature").trim();
            String wsId = cert.getString("workspaceId").trim();
            String devId = cert.getString("deviceId").trim();
            if (wsId.isEmpty() || devId.isEmpty() || sig.isEmpty()) return null;
            return new Stored(endpoint, backupEndpoint(obj, endpoint, wsId), wsId, devId, cert, sig);
        } catch (Exception e) {
            return null;
        }
    }

    public static TransportStrategy getStrategy(Context context) {
        SharedPreferences prefs = context.getApplicationContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        return TransportStrategy.fromId(prefs.getString(KEY_STRATEGY, TransportStrategy.AUTO.id));
    }

    public static void setStrategy(Context context, TransportStrategy strategy) {
        context.getApplicationContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                .edit()
                .putString(KEY_STRATEGY, strategy == null ? TransportStrategy.AUTO.id : strategy.id)
                .apply();
    }

    public static synchronized void ensureV19DefaultsMigrated(Context context) {
        if (context == null) return;
        SharedPreferences prefs = context.getApplicationContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        if (prefs.getBoolean(KEY_V19_R2_DEFAULT_OFF_MIGRATED, false)) return;
        SharedPreferences.Editor ed = prefs.edit();
        ed.putBoolean(KEY_V19_R2_DEFAULT_OFF_MIGRATED, true);
        if (!prefs.contains(KEY_CH_PREFIX + Channel.USB.id)) ed.putBoolean(KEY_CH_PREFIX + Channel.USB.id, true);
        if (!prefs.contains(KEY_CH_PREFIX + Channel.LAN.id)) ed.putBoolean(KEY_CH_PREFIX + Channel.LAN.id, true);
        if (!prefs.contains(KEY_CH_PREFIX + Channel.P2P.id)) ed.putBoolean(KEY_CH_PREFIX + Channel.P2P.id, true);
        // V19 one-time default-off migration for R2 cost protection; never re-forced after migration.
        ed.putBoolean(KEY_CH_PREFIX + Channel.R2.id, false);
        ed.apply();
    }

    public static boolean isChannelEnabled(Context context, Channel channel) {
        if (context == null || channel == null) return channel != null && channel.defaultEnabled;
        ensureV19DefaultsMigrated(context);
        SharedPreferences prefs = context.getApplicationContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        boolean enabled = prefs.getBoolean(KEY_CH_PREFIX + channel.id, channel.defaultEnabled);
        if (channel == Channel.R2 && isR2LockedOutForPeriod(context, currentUtcPeriod())) {
            return false;
        }
        return enabled;
    }

    public static boolean setChannelEnabled(Context context, Channel channel, boolean enabled) {
        if (context == null || channel == null) return false;
        ensureV19DefaultsMigrated(context);
        if (channel == Channel.R2 && enabled && !canEnableR2(context, currentUtcPeriod())) {
            return false;
        }
        SharedPreferences prefs = context.getApplicationContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        SharedPreferences.Editor ed = prefs.edit().putBoolean(KEY_CH_PREFIX + channel.id, enabled);
        if (channel == Channel.R2 && enabled) {
            ed.putBoolean(KEY_R2_LOCKED_OUT, false).putString(KEY_R2_LOCK_REASON, "");
        }
        ed.apply();
        return true;
    }

    public static int getChannelTimeoutSec(Context context, Channel channel) {
        if (channel == null) return 10;
        if (context == null) return channel.defaultTimeoutSec;
        SharedPreferences prefs = context.getApplicationContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        int raw = prefs.getInt(KEY_TIMEOUT_PREFIX + channel.id, channel.defaultTimeoutSec);
        return Math.max(3, Math.min(60, raw));
    }

    public static void setChannelTimeoutSec(Context context, Channel channel, int seconds) {
        if (context == null || channel == null) return;
        int clamped = Math.max(3, Math.min(60, seconds));
        context.getApplicationContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                .edit().putInt(KEY_TIMEOUT_PREFIX + channel.id, clamped).apply();
    }

    public static List<Channel> defaultAutoOrder() {
        List<Channel> list = new ArrayList<>(4);
        list.add(Channel.USB);
        list.add(Channel.LAN);
        list.add(Channel.P2P);
        list.add(Channel.R2);
        return list;
    }

    public static List<Channel> getAutoOrder(Context context) {
        if (context == null) return defaultAutoOrder();
        String raw = context.getApplicationContext()
                .getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                .getString(KEY_AUTO_ORDER, "");
        LinkedHashSet<Channel> ordered = new LinkedHashSet<>();
        if (raw != null && !raw.trim().isEmpty()) {
            for (String token : raw.split(",")) {
                Channel ch = Channel.fromId(token);
                if (ch != null) ordered.add(ch);
            }
        }
        for (Channel fallback : Channel.values()) ordered.add(fallback);
        return new ArrayList<>(ordered);
    }

    public static void setAutoOrder(Context context, List<Channel> order) {
        if (context == null) return;
        LinkedHashSet<Channel> clean = new LinkedHashSet<>();
        if (order != null) {
            for (Channel ch : order) if (ch != null) clean.add(ch);
        }
        for (Channel fallback : Channel.values()) clean.add(fallback);
        StringBuilder sb = new StringBuilder();
        for (Channel ch : clean) {
            if (sb.length() > 0) sb.append(',');
            sb.append(ch.id);
        }
        context.getApplicationContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                .edit().putString(KEY_AUTO_ORDER, sb.toString()).apply();
    }

    public static void resetAutoOrder(Context context) {
        setAutoOrder(context, defaultAutoOrder());
    }

    public static List<Channel> getEffectiveRoute(Context context) {
        ensureV19DefaultsMigrated(context);
        List<Channel> autoOrder = getAutoOrder(context);
        java.util.EnumSet<Channel> enabled = java.util.EnumSet.noneOf(Channel.class);
        for (Channel ch : autoOrder) {
            if (isChannelEnabled(context, ch)) enabled.add(ch);
        }
        return planRoute(getStrategy(context), autoOrder, enabled);
    }

    static List<Channel> planRoute(TransportStrategy strategy, List<Channel> autoOrder,
                                   java.util.Set<Channel> enabled) {
        Channel preferred = null;
        if (strategy == TransportStrategy.USB_FIRST) preferred = Channel.USB;
        else if (strategy == TransportStrategy.LAN_FIRST) preferred = Channel.LAN;
        else if (strategy == TransportStrategy.P2P_FIRST) preferred = Channel.P2P;
        else if (strategy == TransportStrategy.R2_FIRST) preferred = Channel.R2;

        List<Channel> route = new ArrayList<>();
        if (preferred != null && enabled.contains(preferred)) {
            route.add(preferred);
        }
        for (Channel ch : autoOrder) {
            if (ch != preferred && enabled.contains(ch)) {
                route.add(ch);
            }
        }
        return route;
    }

    public static String formatEffectiveRouteSummary(Context context) {
        List<Channel> route = getEffectiveRoute(context);
        if (route.isEmpty()) return ALL_CHANNELS_OFF_MESSAGE;
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < route.size(); i++) {
            if (i > 0) sb.append(" → ");
            sb.append(route.get(i).title);
        }
        return sb.toString();
    }

    public static boolean isR2LockedOutForPeriod(Context context, String currentPeriod) {
        if (context == null) return false;
        SharedPreferences prefs = context.getApplicationContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        // Only a new server policy can release the lock, not the device's calendar.
        return prefs.getBoolean(KEY_R2_LOCKED_OUT, false);
    }

    public static boolean canEnableR2(Context context, String currentPeriod) {
        return !isR2LockedOutForPeriod(context, currentPeriod);
    }

    public static String getR2LockReason(Context context) {
        if (context == null) return "";
        return context.getApplicationContext()
                .getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                .getString(KEY_R2_LOCK_REASON, "");
    }

    public static String getR2LockedPeriod(Context context) {
        if (context == null) return "";
        return context.getApplicationContext()
                .getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                .getString(KEY_R2_LOCKED_PERIOD, "");
    }

    public static synchronized void applyServerR2Policy(Context context, JSONObject policy) {
        if (context == null || policy == null) return;
        ensureV19DefaultsMigrated(context);
        SharedPreferences prefs = context.getApplicationContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        JSONObject state = policy.optJSONObject("policy");
        if (state == null || !state.has("enabled") || !state.has("locked")) return;
        boolean lockedOut = state.optBoolean("locked", false);
        String lockedPeriod = state.optString("lockedPeriod", "");
        String lockReason = state.optString("lockedReason", "");
        SharedPreferences.Editor ed = prefs.edit();
        ed.putBoolean(KEY_R2_LOCKED_OUT, lockedOut);
        ed.putString(KEY_R2_LOCKED_PERIOD, lockedPeriod);
        ed.putString(KEY_R2_LOCK_REASON, lockReason);
        ed.putString(KEY_R2_POLICY_SNAPSHOT, policy.toString());
        if (lockedOut) {
            ed.putBoolean(KEY_CH_PREFIX + Channel.R2.id, false);
        } else {
            ed.putBoolean(KEY_CH_PREFIX + Channel.R2.id, state.optBoolean("enabled", false));
        }
        ed.apply();
    }

    public static JSONObject getCachedServerR2Policy(Context context) {
        if (context == null) return null;
        String raw = context.getApplicationContext()
                .getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                .getString(KEY_R2_POLICY_SNAPSHOT, "");
        if (raw == null || raw.isEmpty()) return null;
        try { return new JSONObject(raw); } catch (Exception ignored) { return null; }
    }

    public static String currentUtcPeriod() {
        SimpleDateFormat sdf = new SimpleDateFormat("yyyy-MM", Locale.US);
        sdf.setTimeZone(TimeZone.getTimeZone("UTC"));
        return sdf.format(new Date());
    }

    public static String normalizeEndpoint(String raw) {
        String s = raw == null ? "" : raw.trim();
        while (s.endsWith("/")) s = s.substring(0, s.length() - 1);
        okhttp3.HttpUrl url = okhttp3.HttpUrl.parse(s);
        if (url == null || !url.isHttps() || !url.username().isEmpty() || !url.password().isEmpty()
                || !"/".equals(url.encodedPath()) || url.query() != null || url.fragment() != null) {
            throw new IllegalArgumentException("远程中继地址必须使用 HTTPS");
        }
        return url.toString().substring(0, url.toString().length() - 1);
    }

    static String backupEndpoint(JSONObject profile, String primary, String workspaceId) {
        try {
            JSONObject routes = profile.getJSONObject("relayRoutes");
            JSONObject issuer = profile.getJSONObject("relayRoutesIssuerKey");
            if (!"EC".equals(issuer.getString("kty")) || !"P-256".equals(issuer.getString("crv"))
                    || !workspaceId.equals("ws_" + RemoteProtocol.sha256Hex(
                            RemoteProtocol.canonicalBytes(issuer)).substring(0, 32))
                    || !workspaceId.equals(routes.getString("workspaceId"))
                    || !primary.equals(normalizeEndpoint("https://" + routes.getString("primaryAuthority")))
                    || !RemoteProtocol.verifyEs256P1363(issuer.getString("x"), issuer.getString("y"),
                            routes, profile.getString("relayRoutesSignature"))) return "";
            String backup = normalizeEndpoint("https://" + routes.getString("backupAuthority"));
            return backup.equals(primary) ? "" : backup;
        } catch (Exception invalid) {
            return "";
        }
    }
}
