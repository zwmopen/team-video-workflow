package com.zwm.gallery;

import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.content.SharedPreferences;
import android.database.Cursor;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.media.MediaScannerConnection;
import android.provider.MediaStore;
import android.webkit.MimeTypeMap;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * Publishes short-lived copies through the system media library. OEM app-clone
 * profiles handle MediaStore URIs more reliably than an app-private provider.
 */
final class GalleryShareBridge {
    private static final String PREFS = "gallery_share_cache";
    private static final String KEY_ITEMS = "items";
    private static final String SEPARATOR = "\u001f";
    private static final String RELATIVE_PATH = Environment.DIRECTORY_PICTURES + "/相册分享缓存";
    private static final long CACHE_TTL_MS = 60L * 60L * 1000L;

    private GalleryShareBridge() {
    }

    static PreparedShare prepare(Context context, WorkLibrary.WorkEntry work) {
        return prepare(context, work, work.images);
    }

    static PreparedShare prepare(Context context, WorkLibrary.WorkEntry work, List<String> requestedImages) {
        cleanupExpired(context, System.currentTimeMillis());
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q) {
            return new PreparedShare(privateUris(context, work, requestedImages), "private_provider", "");
        }

        ArrayList<Uri> published = new ArrayList<>();
        long startedAt = System.currentTimeMillis();
        try {
            for (String image : requestedImages) {
                if (!work.images.contains(image)) continue;
                published.add(publish(context, new File(work.directory, image), image));
            }
            remember(context, published, System.currentTimeMillis());
            DiagnosticLog.write(context, "share_media_ready", "images=" + published.size()
                    + " ms=" + (System.currentTimeMillis() - startedAt));
            return new PreparedShare(published, "media_store", "");
        } catch (Exception error) {
            deletePublished(context, published);
            DiagnosticLog.write(context, "share_media_prepare_failed", error.getClass().getSimpleName()
                    + ": " + error.getMessage());
            return new PreparedShare(privateUris(context, work, requestedImages), "private_provider_fallback",
                    "系统媒体分享准备失败，已改用普通分享；应用分身可能无法读取图片");
        }
    }

    static void cleanupPreviousDays(Context context, LocalDate today) {
        cleanupExpired(context, System.currentTimeMillis());
    }

    static void cleanupExpired(Context context, long nowMs) {
        SharedPreferences preferences = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        Set<String> stored = preferences.getStringSet(KEY_ITEMS, Collections.emptySet());
        if (stored.isEmpty()) return;
        HashSet<String> retained = new HashSet<>();
        int removed = 0;
        for (String item : stored) {
            int split = item.lastIndexOf(SEPARATOR);
            if (split <= 0 || split >= item.length() - 1) {
                retained.add(item);
                continue;
            }
            try {
                String createdValue = item.substring(split + SEPARATOR.length());
                long createdAt;
                try {
                    createdAt = Long.parseLong(createdValue);
                } catch (NumberFormatException legacy) {
                    LocalDate date = LocalDate.parse(createdValue);
                    createdAt = date.atStartOfDay(java.time.ZoneId.systemDefault()).toInstant().toEpochMilli();
                }
                if (nowMs < createdAt + CACHE_TTL_MS) {
                    retained.add(item);
                    continue;
                }
                Uri uri = Uri.parse(item.substring(0, split));
                if (!"media".equals(uri.getAuthority())) {
                    retained.add(item);
                    continue;
                }
                context.getContentResolver().delete(uri, null, null);
                removed++;
            } catch (Exception error) {
                // A user or the system may already have removed the MediaStore row. Stop retrying
                // an inaccessible stale URI forever; the tracked item is cache, never source data.
                DiagnosticLog.write(context, "share_media_cache_stale", error.getClass().getSimpleName());
            }
        }
        if (!retained.equals(stored)) preferences.edit().putStringSet(KEY_ITEMS, retained).apply();
        if (removed > 0) DiagnosticLog.write(context, "share_media_cleanup", "removed=" + removed);
    }

    static Uri publish(Context context, File source, String requestedName) throws Exception {
        return publishToFolder(context, source, requestedName, "相册分享缓存");
    }

    static Uri savePermanent(Context context, File source, String requestedName) throws Exception {
        return publishToFolder(context, source, requestedName, "工作相册");
    }

    private static Uri publishToFolder(Context context, File source, String requestedName, String folderName) throws Exception {
        if (!source.isFile()) throw new IllegalStateException("图片不存在：" + requestedName);
        // 【DSH-118】RELATIVE_PATH / IS_PENDING / VOLUME_EXTERNAL_PRIMARY 三个字段都是
        // Android 10（API 29）才引入的，而本工程 minSdk = 26。
        // 在 Android 8/9（API 26~28）上访问这些常量会在**运行时**抛 NoSuchFieldError ——
        // 编译期完全不报错（CI 永远发现不了），用户侧就是「一点分享立刻闪退」。
        // 老设备走独立通路：先写完整文件再触发媒体扫描。
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q) {
            return publishLegacy(context, source, requestedName, folderName);
        }
        ContentResolver resolver = context.getContentResolver();
        String mime = mimeType(requestedName);
        ContentValues values = new ContentValues();
        values.put(MediaStore.Images.Media.DISPLAY_NAME, requestedName);
        values.put(MediaStore.Images.Media.MIME_TYPE, mime);
        values.put(MediaStore.Images.Media.RELATIVE_PATH, Environment.DIRECTORY_PICTURES + "/" + folderName);
        values.put(MediaStore.Images.Media.IS_PENDING, 1);
        values.put(MediaStore.Images.Media.DATE_TAKEN, source.lastModified());
        Uri collection = MediaStore.Images.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY);
        Uri destination = resolver.insert(collection, values);
        if (destination == null) throw new IllegalStateException("系统媒体库没有返回文件地址");
        boolean completed = false;
        try {
            // Some OEM clone-space resolvers start reading as soon as IS_PENDING becomes 0.
            // Close the writer first so they never observe a published but incomplete image.
            try (FileInputStream input = new FileInputStream(source);
                 OutputStream output = resolver.openOutputStream(destination, "w")) {
                if (output == null) throw new IllegalStateException("系统媒体库无法写入图片");
                byte[] buffer = new byte[128 * 1024];
                int read;
                while ((read = input.read(buffer)) >= 0) output.write(buffer, 0, read);
                output.flush();
            }
            values.clear();
            values.put(MediaStore.Images.Media.IS_PENDING, 0);
            if (resolver.update(destination, values, null, null) != 1) {
                throw new IllegalStateException("系统媒体库无法发布图片");
            }
            awaitReadable(resolver, destination, source.length());
            resolver.notifyChange(destination, null);
            completed = true;
            return destination;
        } finally {
            if (!completed) resolver.delete(destination, null, null);
        }
    }

    /**
     * Android 8/9（API 26~28）发布通路：直接写公共 Pictures 目录 + 手动触发媒体扫描。
     *
     * <p>这两代系统没有 IS_PENDING，无法「先占位、写完再公开」。因此必须严格
     * 先写完整文件、再 scanFile —— 顺序反了就会让图库索引到半张图。
     *
     * <p>注意：Environment.getExternalStoragePublicDirectory 在 API 29 起被废弃，
     * 但在这里只在 &lt; 29 的分支里使用，不存在兼容问题。
     */
    private static Uri publishLegacy(Context context, File source, String requestedName, String folderName) throws Exception {
        File publicDir = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_PICTURES);
        File target = new File(new File(publicDir, folderName), requestedName);
        File dir = target.getParentFile();
        if (dir != null && !dir.exists() && !dir.mkdirs()) {
            DiagnosticLog.write(context, "share_publish_legacy_failed", "无法创建目录：" + dir);
            throw new IllegalStateException("无法创建公共图片目录：" + dir);
        }
        try (FileInputStream input = new FileInputStream(source);
             FileOutputStream output = new FileOutputStream(target)) {
            byte[] buffer = new byte[128 * 1024];
            int read;
            while ((read = input.read(buffer)) >= 0) output.write(buffer, 0, read);
            output.flush();
        }
        // 写完再扫描：让图库只看到完整文件
        MediaScannerConnection.scanFile(context, new String[]{target.getAbsolutePath()},
                new String[]{mimeType(requestedName)}, null);
        DiagnosticLog.write(context, "share_publish_legacy",
                "SDK " + Build.VERSION.SDK_INT + " | " + requestedName + " | " + target.length() + "B");
        return Uri.fromFile(target);
    }

    private static void awaitReadable(ContentResolver resolver, Uri uri, long expectedBytes) throws Exception {
        long deadline = System.nanoTime() + 1_200_000_000L;
        do {
            boolean indexed = false;
            try (Cursor cursor = resolver.query(uri,
                    new String[]{MediaStore.Images.Media.IS_PENDING, MediaStore.Images.Media.SIZE},
                    null, null, null)) {
                if (cursor != null && cursor.moveToFirst()) {
                    indexed = cursor.getInt(0) == 0 && cursor.getLong(1) == expectedBytes;
                }
            }
            if (indexed) {
                try (InputStream input = resolver.openInputStream(uri)) {
                    if (input != null && (expectedBytes == 0 || input.read() >= 0)) return;
                }
            }
            Thread.sleep(40L);
        } while (System.nanoTime() < deadline);
        throw new IllegalStateException("系统媒体库尚未完成图片索引");
    }

    private static ArrayList<Uri> privateUris(Context context, WorkLibrary.WorkEntry work,
                                               List<String> requestedImages) {
        ArrayList<Uri> result = new ArrayList<>();
        for (String image : requestedImages) {
            if (!work.images.contains(image)) continue;
            result.add(new Uri.Builder()
                    .scheme("content")
                    .authority(context.getPackageName() + ".files")
                    .appendPath("active")
                    .appendPath(work.id)
                    .appendPath(image)
                    .build());
        }
        return result;
    }

    static void remember(Context context, List<Uri> uris, long createdAtMs) {
        SharedPreferences preferences = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        HashSet<String> stored = new HashSet<>(preferences.getStringSet(KEY_ITEMS, Collections.emptySet()));
        for (Uri uri : uris) stored.add(uri + SEPARATOR + createdAtMs);
        if (!preferences.edit().putStringSet(KEY_ITEMS, stored).commit()) {
            DiagnosticLog.write(context, "share_media_cache_record_failed", "count=" + uris.size());
        }
    }

    static void deletePublished(Context context, List<Uri> uris) {
        for (Uri uri : uris) {
            try {
                if ("media".equals(uri.getAuthority())) context.getContentResolver().delete(uri, null, null);
            } catch (Exception ignored) {
            }
        }
    }

    private static String mimeType(String name) {
        int dot = name.lastIndexOf('.');
        String extension = dot >= 0 ? name.substring(dot + 1).toLowerCase() : "";
        String mime = MimeTypeMap.getSingleton().getMimeTypeFromExtension(extension);
        return mime == null || !mime.startsWith("image/") ? "image/jpeg" : mime;
    }

    static final class PreparedShare {
        final ArrayList<Uri> uris;
        final String strategy;
        final String warning;

        PreparedShare(ArrayList<Uri> uris, String strategy, String warning) {
            this.uris = uris;
            this.strategy = strategy;
            this.warning = warning;
        }
    }
}
