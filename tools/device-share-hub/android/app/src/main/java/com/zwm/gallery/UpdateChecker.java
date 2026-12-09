package com.zwm.gallery;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.net.Uri;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.File;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

final class UpdateChecker {
    static final String PREF_PENDING_DOWNLOAD_ID = "pendingUpdateDownloadId";
    static final String PREF_PENDING_DOWNLOAD_SHA256 = "pendingUpdateDownloadSha256";
    static final String PREF_PENDING_DOWNLOAD_VERSION = "pendingUpdateDownloadVersion";
    static final String PREF_READY_DOWNLOAD_ID = "readyUpdateDownloadId";
    static final String PREF_READY_DOWNLOAD_VERSION = "readyUpdateDownloadVersion";
    static final String PREF_READY_FILE_NAME = "readyUpdateFileName";
    static final String PREF_DOWNLOAD_RESULT = "updateDownloadResult";
    static final String PREF_DOWNLOAD_ERROR = "updateDownloadError";
    static final String PREF_LAST_CHECK_ATTEMPT = "lastUpdateCheckAttempt";
    static final String RESULT_CHECKSUM_FAILED = "checksum_failed";
    static final String RESULT_DOWNLOAD_FAILED = "download_failed";
    static final String PREF_AUTO_UPDATE_ENABLED = "autoUpdateEnabled";
    private static final long RESUME_CHECK_INTERVAL_MS = 6L * 60L * 60L * 1000L;

    private UpdateChecker() {}

    static void checkOnLaunch(Activity activity) {
        android.content.SharedPreferences prefs =
                activity.getSharedPreferences("device_share", Activity.MODE_PRIVATE);
        String current = currentVersion(activity);
        String pendingVersion = prefs.getString(PREF_PENDING_DOWNLOAD_VERSION, "");
        if (!pendingVersion.isEmpty() && ((!OptionalModules.isEditionSwitchTag(pendingVersion) && !isNewer(pendingVersion, current))
                || OptionalModules.matchesEditionTag(pendingVersion))) {
            prefs.edit().remove(PREF_PENDING_DOWNLOAD_ID)
                    .remove(PREF_PENDING_DOWNLOAD_SHA256)
                    .remove(PREF_PENDING_DOWNLOAD_VERSION).apply();
        }
        String readyVersion = prefs.getString(PREF_READY_DOWNLOAD_VERSION, "");
        if (!readyVersion.isEmpty() && ((!OptionalModules.isEditionSwitchTag(readyVersion) && !isNewer(readyVersion, current))
                || OptionalModules.matchesEditionTag(readyVersion))) {
            removeReadyFile(activity, prefs.getString(PREF_READY_FILE_NAME, ""));
            prefs.edit().remove(PREF_READY_DOWNLOAD_ID)
                    .remove(PREF_READY_DOWNLOAD_VERSION)
                    .remove(PREF_READY_FILE_NAME).apply();
        }
        if (!prefs.getBoolean(PREF_AUTO_UPDATE_ENABLED, true)) return;
        if (!readyVersion.isEmpty() && isNewer(readyVersion, current)) return;
        markCheckAttempted(activity);
        // A normal startup should only interrupt the user when an update is available.
        // The "already latest" toast can arrive late and cover the album toolbar.
        check(activity, false, false);
    }

    static void checkOnResume(Activity activity) {
        android.content.SharedPreferences prefs =
                activity.getSharedPreferences("device_share", Activity.MODE_PRIVATE);
        if (!prefs.getBoolean(PREF_AUTO_UPDATE_ENABLED, true)) return;
        String current = currentVersion(activity);
        String readyVersion = prefs.getString(PREF_READY_DOWNLOAD_VERSION, "");
        if (!readyVersion.isEmpty() && isNewer(readyVersion, current)) return;
        String pendingVersion = prefs.getString(PREF_PENDING_DOWNLOAD_VERSION, "");
        if (!pendingVersion.isEmpty() && isNewer(pendingVersion, current)) return;
        long lastAttempt = prefs.getLong(PREF_LAST_CHECK_ATTEMPT, 0L);
        if (lastAttempt > 0L && System.currentTimeMillis() - lastAttempt < RESUME_CHECK_INTERVAL_MS) return;
        markCheckAttempted(activity);
        check(activity, true);
    }

    static void check(Activity activity, boolean silent) {
        check(activity, silent, true, null);
    }

    static void check(Activity activity, boolean silent, boolean showRoutineResult) {
        check(activity, silent, showRoutineResult, null);
    }

    static void check(Activity activity, boolean silent, boolean showRoutineResult, Runnable onComplete) {
        ExecutorService executor = Executors.newSingleThreadExecutor();
        executor.execute(() -> {
            try {
                JSONObject release = fetchManifest(activity);
                String tag = release.optString("version_name",
                        release.optString("tag_name", "")).replaceFirst("^[vV]", "");
                String apkUrl = resolveDefaultUpdateUrl(
                        release.optString("apk_lite_url", ""),
                        release.optString("apk_url", ""));
                String sha256 = resolveDefaultUpdateSha(
                        release.optString("apk_lite_sha256", ""),
                        release.optString("sha256", ""));
                final String targetUrl = apkUrl;
                final String targetSha = sha256;
                String source = release.optString("source", "cloud");
                String current = currentVersion(activity);
                String notes = release.optString("notes", "").trim();
                markChecked(activity);
                activity.runOnUiThread(() -> {
                    if (isNewer(tag, current)) {
                        if (silent) downloadUpdate(activity, tag, targetUrl, targetSha, notes);
                        else showUpdate(activity, tag, targetUrl, targetSha, source, notes);
                    } else if (shouldShowCheckResultToast(silent, showRoutineResult)) {
                        toast(activity, "当前已经是最新版本 " + current);
                    }
                });
            } catch (Exception error) {
                DiagnosticLog.write(activity, "update_check_failed", error.getMessage());
                if (shouldShowCheckResultToast(silent, showRoutineResult)) activity.runOnUiThread(() ->
                        toast(activity, "检查失败，请确认网络后重试"));
            } finally {
                executor.shutdown();
                if (onComplete != null) activity.runOnUiThread(() -> {
                    if (!activity.isFinishing() && !activity.isDestroyed()) onComplete.run();
                });
            }
        });
    }

    static boolean shouldShowCheckResultToast(boolean silent, boolean showRoutineResult) {
        return !silent && showRoutineResult;
    }

    static void reportDownloadProblem(Activity activity) {
        android.content.SharedPreferences prefs =
                activity.getSharedPreferences("device_share", Activity.MODE_PRIVATE);
        String result = prefs.getString(PREF_DOWNLOAD_RESULT, "");
        if (!RESULT_CHECKSUM_FAILED.equals(result) && !RESULT_DOWNLOAD_FAILED.equals(result)) return;
        String detail = prefs.getString(PREF_DOWNLOAD_ERROR, "");
        prefs.edit().remove(PREF_DOWNLOAD_RESULT).remove(PREF_DOWNLOAD_ERROR).apply();
        boolean invalid = RESULT_CHECKSUM_FAILED.equals(result);
        new AlertDialog.Builder(activity, ThemePalette.dialogThemeRes(activity))
                .setTitle(invalid ? "更新包校验失败" : "更新下载中断")
                .setMessage(invalid
                        ? "下载文件与发布版本不一致或系统无法解析，已自动删除。请重新下载。"
                        : "下载没有完成，已保留进度。请重新点击“下载更新”继续。"
                                + (detail.isEmpty() ? "" : "\n\n原因：" + detail))
                .setPositiveButton("知道了", null).show();
    }

    static boolean showReadyInstallPrompt(Activity activity) {
        android.content.SharedPreferences prefs =
                activity.getSharedPreferences("device_share", Activity.MODE_PRIVATE);
        String version = prefs.getString(PREF_READY_DOWNLOAD_VERSION, "");
        String fileName = prefs.getString(PREF_READY_FILE_NAME, "");
        boolean allowed = isNewer(version, currentVersion(activity))
                || (OptionalModules.isEditionSwitchTag(version) && !OptionalModules.matchesEditionTag(version));
        if (!allowed || !fileName.matches("[A-Za-z0-9._-]+\\.apk")) return false;
        File file = new File(new File(activity.getFilesDir(), "updates"), fileName);
        if (!file.isFile()) return false;
        String size = String.format(java.util.Locale.US, "%.2f MB",
                file.length() / 1024d / 1024d);
        String notes = prefs.getString("readyUpdateNotes", "").trim();
        StringBuilder sb = new StringBuilder();
        sb.append(fileName).append(" (").append(size).append(")\n");
        if (!notes.isEmpty()) {
            sb.append("\n【更新内容】\n").append(notes).append("\n");
        }
        sb.append("\n安装包已校验完成。点击“安装”进入系统安装界面。");
        new AlertDialog.Builder(activity, ThemePalette.dialogThemeRes(activity))
                .setTitle("更新 " + version + " 已准备好")
                .setMessage(sb.toString())
                .setNegativeButton("稍后", null)
                .setPositiveButton("安装", (dialog, which) ->
                        activity.startActivity(new Intent(activity, UpdateInstallActivity.class)))
                .show();
        return true;
    }

    static String currentVersion(Activity activity) {
        try { return activity.getPackageManager()
                .getPackageInfo(activity.getPackageName(), 0).versionName; }
        catch (Exception ignored) { return "0.0.0"; }
    }

    static String getLanServerUrl(android.content.Context context) {
        if (context == null) return "";
        android.content.SharedPreferences prefs =
                context.getSharedPreferences("device_share", android.content.Context.MODE_PRIVATE);
        return prefs.getString("lastKnownPcServer", "").trim();
    }

    static boolean isLocalOrPrivateHost(String host) {
        if (host == null || host.trim().isEmpty()) return false;
        String h = host.trim().toLowerCase(java.util.Locale.US);
        return h.equals("localhost") || h.equals("127.0.0.1")
                || h.startsWith("192.168.") || h.startsWith("10.")
                || h.matches("^172\\.(1[6-9]|2[0-9]|3[0-1])\\..*");
    }

    private static JSONObject fetchManifest(android.content.Context context) throws Exception {
        String lanServer = getLanServerUrl(context);
        if (!lanServer.isEmpty()) {
            try {
                JSONObject lanManifest = fetchJson(lanServer + "/latest.json", 1500, 2000);
                String apkUrl = lanManifest.optString("apk_url", "");
                if (!apkUrl.isEmpty()) {
                    if (apkUrl.startsWith("/")) {
                        lanManifest.put("apk_url", lanServer + apkUrl);
                    }
                    String liteUrl = lanManifest.optString("apk_lite_url", "");
                    if (liteUrl.startsWith("/")) {
                        lanManifest.put("apk_lite_url", lanServer + liteUrl);
                    }
                    String fullUrl = lanManifest.optString("apk_full_url", "");
                    if (fullUrl.startsWith("/")) {
                        lanManifest.put("apk_full_url", lanServer + fullUrl);
                    }
                    lanManifest.put("source", "lan");
                    return lanManifest;
                }
            } catch (Exception lanError) {
                DiagnosticLog.write(context, "update_lan_offline", lanError.getMessage());
            }
        }
        try {
            JSONObject manifest = fetchJson(UpdateEndpoint.RELEASE_MANIFEST, 8000, 8000);
            if (!manifest.optString("apk_url", "").isEmpty()) {
                manifest.put("source", "cloud");
                return manifest;
            }
            throw new IllegalStateException("公开更新索引缺少 APK 地址");
        } catch (Exception manifestError) {
            try {
                JSONObject fallback = normalizeGitHubRelease(fetchJson(UpdateEndpoint.RELEASE_API, 8000, 8000));
                fallback.put("source", "cloud");
                return fallback;
            } catch (Exception fallbackError) {
                fallbackError.addSuppressed(manifestError);
                throw fallbackError;
            }
        }
    }

    private static JSONObject fetchJson(String endpoint, int connectTimeout, int readTimeout) throws Exception {
        HttpURLConnection connection = open(endpoint);
        connection.setConnectTimeout(connectTimeout); connection.setReadTimeout(readTimeout);
        connection.setRequestProperty("Accept", "application/json");
        connection.setRequestProperty("User-Agent", "zwm-gallery-android");
        int code = connection.getResponseCode();
        if (code == 404) throw new IllegalStateException("还没有公开发布版本");
        if (code != 200) throw new IllegalStateException("更新服务返回 " + code);
        StringBuilder body = new StringBuilder();
        try (BufferedReader reader = new BufferedReader(new InputStreamReader(
                connection.getInputStream(), StandardCharsets.UTF_8))) {
            String line; while ((line = reader.readLine()) != null && body.length() < 1024 * 1024)
                body.append(line);
        } finally { connection.disconnect(); }
        return new JSONObject(body.toString());
    }

    private static JSONObject normalizeGitHubRelease(JSONObject release) throws Exception {
        JSONArray assets = release.optJSONArray("assets");
        if (assets == null) throw new IllegalStateException("发布版本没有安装包清单");
        String apkName = "", apkUrl = "", sumsUrl = "";
        for (int i = 0; i < assets.length(); i++) {
            JSONObject asset = assets.optJSONObject(i); if (asset == null) continue;
            String name = asset.optString("name", "");
            String url = asset.optString("browser_download_url", "");
            if (name.matches("(?i)[A-Za-z0-9._-]+\\.apk")) { apkName = name; apkUrl = url; }
            else if ("SHA256SUMS.txt".equalsIgnoreCase(name)) sumsUrl = url;
        }
        if (apkUrl.isEmpty() || sumsUrl.isEmpty())
            throw new IllegalStateException("发布版本缺少 APK 或校验清单");
        String checksum = checksumFor(fetchText(sumsUrl, 256 * 1024), apkName);
        if (checksum.isEmpty()) throw new IllegalStateException("校验清单没有当前 APK");
        return new JSONObject().put("tag_name", release.optString("tag_name", ""))
                .put("version_name", release.optString("tag_name", "").replaceFirst("^[vV]", ""))
                .put("apk_url", apkUrl).put("sha256", checksum);
    }

    private static String fetchText(String url, int limit) throws Exception {
        HttpURLConnection connection = open(url);
        connection.setConnectTimeout(20000); connection.setReadTimeout(20000);
        connection.setRequestProperty("Accept", "text/plain,*/*");
        connection.setRequestProperty("User-Agent", "zwm-gallery-android");
        int code = connection.getResponseCode(); if (code != 200)
            throw new IllegalStateException("校验服务返回 " + code);
        StringBuilder body = new StringBuilder();
        try (BufferedReader reader = new BufferedReader(new InputStreamReader(
                connection.getInputStream(), StandardCharsets.UTF_8))) {
            String line; while ((line = reader.readLine()) != null && body.length() < limit)
                body.append(line).append('\n');
        } finally { connection.disconnect(); }
        return body.toString();
    }

    static String checksumFor(String checksums, String fileName) {
        if (checksums == null || fileName == null) return "";
        for (String line : checksums.split("\\r?\\n")) {
            String trimmed = line.trim(); int separator = trimmed.indexOf(' ');
            if (separator <= 0) continue;
            String hash = trimmed.substring(0, separator);
            String name = trimmed.substring(separator).trim().replaceFirst("^[*]", "");
            if (name.equals(fileName) && hash.matches("(?i)[0-9a-f]{64}"))
                return hash.toLowerCase(java.util.Locale.US);
        }
        return "";
    }

    private static void showUpdate(Activity activity, String version, String apkUrl, String sha256, String source, String notes) {
        boolean downloadable = apkUrl != null && !apkUrl.trim().isEmpty();
        String title = "发现新版本 " + version + ("lan".equals(source) ? "（本地极速源）" : "（云端源）");
        StringBuilder sb = new StringBuilder();
        if ("lan".equals(source)) {
            sb.append("检测到电脑本地发布了新版本，支持局域网秒级更新。\n");
        } else {
            sb.append("检测到云端发布了新版本。\n");
        }
        if (notes != null && !notes.trim().isEmpty()) {
            sb.append("\n【本次更新内容】\n").append(notes.trim()).append("\n");
        }
        sb.append("\n是否立即下载更新？");
        AlertDialog.Builder builder = new AlertDialog.Builder(activity, ThemePalette.dialogThemeRes(activity))
                .setTitle(title)
                .setMessage(downloadable ? sb.toString() : "新版本尚未准备好安装包，请稍后再试。")
                .setNegativeButton("稍后", null);
        if (downloadable) builder.setPositiveButton("立即更新", (dialog, which) ->
                downloadUpdate(activity, version, apkUrl, sha256, notes));
        builder.show();
    }

    private static void downloadUpdate(Activity activity, String version, String apkUrl, String expectedSha256) {
        downloadUpdate(activity, version, apkUrl, expectedSha256, "");
    }

    private static void downloadUpdate(Activity activity, String version, String apkUrl, String expectedSha256, String notes) {
        try {
            android.content.SharedPreferences prefs =
                    activity.getSharedPreferences("device_share", Activity.MODE_PRIVATE);
            Uri uri = Uri.parse(apkUrl.trim());
            boolean isHttps = "https".equalsIgnoreCase(uri.getScheme());
            boolean isLocalHttp = "http".equalsIgnoreCase(uri.getScheme()) && isLocalOrPrivateHost(uri.getHost());
            if (!isHttps && !isLocalHttp) throw new IllegalArgumentException("更新地址不是安全连接");
            String pendingVersion = prefs.getString(PREF_PENDING_DOWNLOAD_VERSION, "");
            String readyVersion = prefs.getString(PREF_READY_DOWNLOAD_VERSION, "");
            if (version.equals(readyVersion) && showReadyInstallPrompt(activity)) return;
            if (!pendingVersion.isEmpty() && !version.equals(pendingVersion))
                AppUpdateService.deletePartial(activity, pendingVersion);
            boolean stored = prefs.edit().putLong(PREF_PENDING_DOWNLOAD_ID, -1L)
                    .putString(PREF_PENDING_DOWNLOAD_SHA256, expectedSha256 == null ? "" : expectedSha256.trim())
                    .putString(PREF_PENDING_DOWNLOAD_VERSION, version)
                    .putString("readyUpdateNotes", notes == null ? "" : notes.trim())
                    .remove(PREF_DOWNLOAD_RESULT).remove(PREF_DOWNLOAD_ERROR).commit();
            if (!stored) throw new IllegalStateException("无法保存下载状态");
            AppUpdateService.start(activity, version, apkUrl.trim(), expectedSha256);
            DiagnosticLog.write(activity, "update_app_download_started", version);
            toast(activity, "正在下载更新，可在通知中查看进度");
        } catch (Exception error) {
            DiagnosticLog.write(activity, "update_app_download_start_failed", error.getMessage());
            new AlertDialog.Builder(activity, ThemePalette.dialogThemeRes(activity)).setTitle("无法开始下载")
                    .setMessage(error.getMessage() == null ? "请确认网络后重试" : error.getMessage())
                    .setPositiveButton("知道了", null).show();
        }
    }

    private static HttpURLConnection open(String value) throws Exception {
        HttpURLConnection connection = (HttpURLConnection) new URL(value).openConnection();
        connection.setInstanceFollowRedirects(true); return connection;
    }

    private static void removeReadyFile(Activity activity, String fileName) {
        if (fileName == null || !fileName.matches("[A-Za-z0-9._-]+\\.apk")) return;
        File file = new File(new File(activity.getFilesDir(), "updates"), fileName);
        if (file.isFile() && !file.delete()) DiagnosticLog.write(activity, "update_old_file_delete_failed", fileName);
    }

    static boolean isNewer(String candidate, String current) {
        if (candidate == null || candidate.isEmpty()) return false;
        String[] left = candidate.split("\\."), right = current.split("\\.");
        for (int i = 0; i < Math.max(left.length, right.length); i++) {
            int a = i < left.length ? number(left[i]) : 0, b = i < right.length ? number(right[i]) : 0;
            if (a != b) return a > b;
        }
        return false;
    }

    static String updateFileName(String version) {
        String safeVersion = version == null ? "" : version.trim().replaceAll("[^0-9A-Za-z._-]", "_");
        return "album-Android-" + (safeVersion.isEmpty() ? "latest" : safeVersion) + ".apk";
    }

    private static int number(String value) {
        try { return Integer.parseInt(value.replaceAll("[^0-9].*$", "")); }
        catch (Exception ignored) { return 0; }
    }

    private static void markChecked(Activity activity) {
        activity.getSharedPreferences("device_share", Activity.MODE_PRIVATE).edit()
                .putLong("lastUpdateCheck", System.currentTimeMillis()).apply();
    }

    static void downloadEdition(Activity activity, boolean wantFull) {
        if (activity == null) return;
        toast(activity, wantFull ? "正在获取完整增强版下载地址…" : "正在获取极速轻量版下载地址…");
        ExecutorService executor = Executors.newSingleThreadExecutor();
        executor.execute(() -> {
            try {
                JSONObject release = fetchManifest(activity);
                String tag = release.optString("version_name",
                        release.optString("tag_name", currentVersion(activity))).replaceFirst("^[vV]", "");
                String url = wantFull
                        ? release.optString("apk_full_url", "")
                        : firstNonEmpty(release.optString("apk_lite_url", ""), release.optString("apk_url", ""));
                String sha = wantFull
                        ? release.optString("apk_full_sha256", "")
                        : firstNonEmpty(release.optString("apk_lite_sha256", ""), release.optString("sha256", ""));
                String editionVersion = tag + (wantFull ? "-full" : "-lite");
                String notes = wantFull
                        ? "按需安装完整增强版（增加跨网 P2P 直连与本地图片加工，原有相册与设置完整保留）"
                        : "切换为极速轻量版（约 1.5 MB，保留全部日常浏览、分享与传图功能）";
                activity.runOnUiThread(() -> {
                    if (url.isEmpty() || sha.isEmpty()) {
                        toast(activity, wantFull
                                ? "新版本安装包正在云端打包中，请稍后再试"
                                : "轻量版地址暂不可用，请稍后再试");
                    } else {
                        downloadUpdate(activity, editionVersion, url, sha, notes);
                    }
                });
            } catch (Exception error) {
                DiagnosticLog.write(activity, "edition_switch_failed", error.getMessage());
                activity.runOnUiThread(() -> toast(activity, "获取组件版本失败，请确认网络或连接电脑后重试"));
            } finally {
                executor.shutdown();
            }
        });
    }

    static String resolveDefaultUpdateUrl(String liteUrl, String fallbackUrl) {
        return firstNonEmpty(liteUrl, fallbackUrl);
    }

    static String resolveDefaultUpdateSha(String liteSha, String fallbackSha) {
        return firstNonEmpty(liteSha, fallbackSha);
    }

    private static String firstNonEmpty(String a, String b) {
        if (a != null && !a.trim().isEmpty()) return a.trim();
        return b == null ? "" : b.trim();
    }

    static String updateChannelLabel(Activity activity) {
        return "最新正式版 ›";
    }

    private static void markCheckAttempted(Activity activity) {
        activity.getSharedPreferences("device_share", Activity.MODE_PRIVATE).edit()
                .putLong(PREF_LAST_CHECK_ATTEMPT, System.currentTimeMillis()).apply();
    }

    private static void toast(Activity activity, String value) {
        Toast.makeText(activity, value, Toast.LENGTH_SHORT).show();
    }
}
