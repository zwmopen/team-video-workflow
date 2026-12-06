package com.zwm.gallery;

import android.content.ContentResolver;
import android.content.Context;
import android.database.Cursor;
import android.net.Uri;
import android.provider.DocumentsContract;
import android.provider.OpenableColumns;

import org.json.JSONObject;

import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.UUID;
import java.util.zip.CRC32;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

final class TransferClient {
    interface Progress { void update(int percent, String text); }

    private static final long MAX_FOLDER_ZIP_BATCH_BYTES = 1_800_000_000L;
    private static final int MAX_FOLDER_ZIP_BATCH_FILES = 9_500;
    private static final long MAX_SINGLE_FILE_BYTES = 4L * 1024L * 1024L * 1024L;

    private final Context context;
    private final ContentResolver resolver;
    private final File cacheDir;

    TransferClient(Context context) {
        this.context = context.getApplicationContext();
        this.resolver = this.context.getContentResolver();
        this.cacheDir = this.context.getCacheDir();
    }

    void sendFiles(PeerDevice peer, List<Uri> uris, Progress progress) throws Exception {
        sendFiles(peer, uris, "", false, progress);
    }

    void sendFiles(PeerDevice peer, List<Uri> uris, String text, Progress progress)
            throws Exception {
        sendFiles(peer, uris, text, false, progress);
    }

    void sendFiles(
            PeerDevice peer, List<Uri> uris, String text, boolean autoShare,
            Progress progress) throws Exception {
        if (uris.isEmpty()) throw new IOException("没有选择文件");
        ArrayList<Source> sources = new ArrayList<>();
        for (Uri uri : uris) sources.add(source(uri));
        send(peer, sources, text, autoShare, progress);
    }

    void sendLocalFiles(PeerDevice peer, List<File> files, Progress progress) throws Exception {
        sendLocalFiles(peer, files, "", false, progress);
    }

    void sendLocalFiles(
            PeerDevice peer, List<File> files, String text, boolean autoShare,
            Progress progress) throws Exception {
        if (files.isEmpty()) throw new IOException("没有选择文件");
        ArrayList<Source> sources = new ArrayList<>();
        for (File file : files) {
            if (!file.isFile()) throw new IOException("文件不存在：" + file.getName());
            sources.add(new Source(Uri.fromFile(file), file.getName(),
                    mimeForName(file.getName()), file.length(), file));
        }
        send(peer, sources, text, autoShare, progress);
    }

    void sendLocalFiles(PeerDevice peer, List<File> files, List<String> names, String text,
                        Progress progress) throws Exception {
        if (files.isEmpty()) throw new IOException("没有选择文件");
        ArrayList<Source> sources = new ArrayList<>();
        for (int index = 0; index < files.size(); index++) {
            File file = files.get(index);
            if (!file.isFile()) throw new IOException("文件不存在：" + file.getName());
            String name = names != null && index < names.size()
                    && names.get(index) != null && !names.get(index).trim().isEmpty()
                    ? names.get(index).trim() : file.getName();
            sources.add(new Source(Uri.fromFile(file), name,
                    mimeForName(name), file.length(), file));
        }
        send(peer, sources, text, false, progress);
    }

    void sendFolder(PeerDevice peer, Uri tree, Progress progress) throws Exception {
        progress.update(0, "正在扫描文件夹…");
        String rootId = DocumentsContract.getTreeDocumentId(tree);
        String rootName = safe(displayName(DocumentsContract.buildDocumentUriUsingTree(tree, rootId), "文件夹"));
        ArrayList<Doc> files = new ArrayList<>();
        collect(tree, rootId, rootName, files);
        if (files.isEmpty()) throw new IOException("所选文件夹内没有可传送的文件");

        List<List<Doc>> batches = splitFolderBatches(files);
        int totalBatches = batches.size();
        for (int batchIndex = 0; batchIndex < totalBatches; batchIndex++) {
            List<Doc> batch = batches.get(batchIndex);
            int humanIndex = batchIndex + 1;
            int batchStartPct = Math.round((batchIndex * 100f) / totalBatches);
            int batchEndPct = Math.round(((batchIndex + 1) * 100f) / totalBatches);
            String label = totalBatches > 1
                    ? "第 " + humanIndex + "/" + totalBatches + " 批（" + batch.size() + " 个文件）"
                    : batch.size() + " 个文件";
            progress.update(batchStartPct, "正在打包" + label + "…");
            File archive = createFolderArchive(batch, rootName, humanIndex, totalBatches);
            try {
                ArrayList<Source> sources = new ArrayList<>();
                sources.add(new Source(Uri.fromFile(archive), archive.getName(), "application/zip", archive.length(), archive));
                send(peer, sources, "", false, (pct, msg) -> {
                    int overall = batchStartPct + Math.round((pct / 100f) * (batchEndPct - batchStartPct));
                    progress.update(Math.min(100, Math.max(0, overall)),
                            totalBatches > 1 ? "[" + humanIndex + "/" + totalBatches + "] " + msg : msg);
                });
            } finally {
                archive.delete();
            }
        }
    }

    private void requireChannel(PeerDevice peer) throws IOException {
        RemoteRelayProfile.Channel channel = "USB".equals(peer.transport)
                ? RemoteRelayProfile.Channel.USB : RemoteRelayProfile.Channel.LAN;
        if (!RemoteRelayProfile.isChannelEnabled(context, channel))
            throw new IOException(channel + " 传输已关闭");
    }

    private void send(
            PeerDevice peer, List<Source> sources, String text, boolean autoShare,
            Progress progress) throws Exception {
        String taskId = "android-" + UUID.randomUUID().toString().toLowerCase(Locale.ROOT);
        JSONObject task = new JSONObject().put("taskId", taskId)
                .put("text", text == null ? "" : text)
                .put("autoShare", autoShare)
                .put("fileCount", sources.size());
        requireChannel(peer);
        request(peer, "POST", "/v2/tasks", "application/json", task.toString().getBytes(StandardCharsets.UTF_8), null);
        long total = 0;
        for (Source source : sources) total += source.size;
        long completed = 0;
        try {
            for (int index = 0; index < sources.size(); index++) {
                Source source = sources.get(index);
                String sha = sha256(source);
                URL url = new URL("http", peer.ip, peer.port, "/v2/tasks/" + taskId + "/files/" + index);
                HttpURLConnection connection = (HttpURLConnection) url.openConnection();
                connection.setConnectTimeout(8000);
                connection.setReadTimeout(30000);
                connection.setRequestMethod("PUT");
                connection.setDoOutput(true);
                connection.setFixedLengthStreamingMode(source.size);
                connection.setRequestProperty("Content-Type", source.mime);
                connection.setRequestProperty("X-File-Name", Uri.encode(source.name));
                connection.setRequestProperty("X-File-Mime", source.mime);
                connection.setRequestProperty("X-File-Sha256", sha);
                if (peer.isPc) OnlineGalleryClient.signLanConnection(context, connection, url, "PUT", null);
                requireChannel(peer);
                long base = completed;
                try (InputStream input = source.open(resolver);
                     OutputStream output = connection.getOutputStream()) {
                    byte[] buffer = new byte[128 * 1024];
                    long sent = 0;
                    int count;
                    while ((count = input.read(buffer)) >= 0) {
                        if (count == 0) continue;
                        requireChannel(peer);
                        output.write(buffer, 0, count);
                        sent += count;
                        int percent = total == 0 ? 100 : (int) Math.min(100, (base + sent) * 100 / total);
                        progress.update(percent, peer.transport + " 传送中 · “" + peer.name + "” " + percent + "%");
                    }
                }
                check(connection);
                completed += source.size;
            }
            requireChannel(peer);
            request(peer, "POST", "/v2/tasks/" + taskId + "/commit", "text/plain", new byte[0], null);
            progress.update(100, peer.transport + " 传送完成 · “" + peer.name + "”");
        } catch (Exception error) {
            try { request(peer, "POST", "/v2/tasks/" + taskId + "/cancel", "text/plain", new byte[0], null); }
            catch (Exception ignored) { }
            // 【DSH-118】整批传送失败此前**只 throw 不留痕**：用户在界面上看到
            // 「传送失败」，而到底卡在建连 / 写盘 / commit 哪一步完全无从查起。
            DiagnosticLog.write("transfer_send_failed",
                    (peer != null ? peer.name : "<null peer>") + " | task=" + taskId
                            + " | " + error.getClass().getSimpleName() + ": " + error.getMessage());
            throw error;
        }
    }

    private void request(PeerDevice peer, String method, String path, String type, byte[] body,
                         java.util.Map<String, String> headers) throws Exception {
        URL url = new URL("http", peer.ip, peer.port, path);
        HttpURLConnection connection = (HttpURLConnection) url.openConnection();
        connection.setConnectTimeout(8000);
        connection.setReadTimeout(20000);
        connection.setRequestMethod(method);
        connection.setRequestProperty("Content-Type", type);
        if (headers != null) for (java.util.Map.Entry<String, String> header : headers.entrySet())
            connection.setRequestProperty(header.getKey(), header.getValue());
        if (peer.isPc) OnlineGalleryClient.signLanConnection(context, connection, url, method, body);
        connection.setDoOutput(true);
        connection.setFixedLengthStreamingMode(body.length);
        try (OutputStream output = connection.getOutputStream()) { output.write(body); }
        check(connection);
    }

    private static void check(HttpURLConnection connection) throws IOException {
        int status = connection.getResponseCode();
        if (status >= 200 && status < 300) { connection.disconnect(); return; }
        InputStream stream = connection.getErrorStream();
        String detail = stream == null ? "" : new String(readLimited(stream, 4096), StandardCharsets.UTF_8).trim();
        connection.disconnect();
        throw new IOException(detail.isEmpty() ? "对方返回错误 " + status : detail);
    }

    private Source source(Uri uri) throws IOException {
        String name = "文件";
        long size = -1;
        String mime = resolver.getType(uri);
        try (Cursor cursor = resolver.query(uri, new String[]{OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE}, null, null, null)) {
            if (cursor != null && cursor.moveToFirst()) {
                name = cursor.getString(0);
                if (!cursor.isNull(1)) size = cursor.getLong(1);
            }
        }
        if (size < 0) {
            try (InputStream input = resolver.openInputStream(uri)) {
                if (input == null) throw new IOException("无法读取“" + name + "”");
                size = 0;
                byte[] buffer = new byte[128 * 1024];
                int count;
                while ((count = input.read(buffer)) >= 0) size += count;
            }
        }
        return new Source(uri, name, mime == null ? "application/octet-stream" : mime, size, null);
    }

    private String sha256(Source source) throws Exception {
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        try (InputStream input = source.open(resolver)) {
            byte[] buffer = new byte[128 * 1024];
            int count;
            while ((count = input.read(buffer)) >= 0) if (count > 0) digest.update(buffer, 0, count);
        }
        StringBuilder result = new StringBuilder();
        for (byte value : digest.digest()) result.append(String.format(Locale.US, "%02x", value));
        return result.toString();
    }

    private List<List<Doc>> splitFolderBatches(List<Doc> files) throws IOException {
        ArrayList<List<Doc>> batches = new ArrayList<>();
        ArrayList<Doc> current = new ArrayList<>();
        long currentBytes = 0L;
        for (Doc file : files) {
            if (file.size > MAX_SINGLE_FILE_BYTES) {
                throw new IOException("单个文件超过 4GB，无法打包传送：" + file.path);
            }
            long itemBytes = Math.max(0L, file.size);
            boolean overflowBytes = !current.isEmpty() && (currentBytes + itemBytes > MAX_FOLDER_ZIP_BATCH_BYTES);
            boolean overflowCount = current.size() >= MAX_FOLDER_ZIP_BATCH_FILES;
            if (overflowBytes || overflowCount) {
                batches.add(current);
                current = new ArrayList<>();
                currentBytes = 0L;
            }
            current.add(file);
            currentBytes += itemBytes;
        }
        if (!current.isEmpty()) batches.add(current);
        return batches;
    }

    private File createFolderArchive(List<Doc> files, String rootName, int partIndex, int totalParts) throws Exception {
        String suffix = totalParts > 1 ? "-part" + partIndex + "of" + totalParts : "";
        File output = new File(cacheDir, "album-folder-" + rootName + suffix + "-" + UUID.randomUUID() + ".zip");
        try (ZipOutputStream zip = new ZipOutputStream(new BufferedOutputStream(new FileOutputStream(output)))) {
            zip.setMethod(ZipOutputStream.STORED);
            for (Doc file : files) {
                CRC32 crc = new CRC32();
                long size = 0;
                try (InputStream input = resolver.openInputStream(file.uri)) {
                    if (input == null) throw new IOException("无法读取“" + file.path + "”");
                    byte[] buffer = new byte[128 * 1024];
                    int count;
                    while ((count = input.read(buffer)) >= 0) if (count > 0) { crc.update(buffer, 0, count); size += count; }
                }
                if (size > MAX_SINGLE_FILE_BYTES) throw new IOException("单个文件超过 4GB：" + file.path);
                ZipEntry entry = new ZipEntry(file.path);
                entry.setMethod(ZipEntry.STORED);
                entry.setSize(size);
                entry.setCompressedSize(size);
                entry.setCrc(crc.getValue());
                zip.putNextEntry(entry);
                try (InputStream input = resolver.openInputStream(file.uri)) {
                    byte[] buffer = new byte[128 * 1024];
                    int count;
                    while ((count = input.read(buffer)) >= 0) if (count > 0) zip.write(buffer, 0, count);
                }
                zip.closeEntry();
            }
        }
        return output;
    }

    private void collect(Uri tree, String parentId, String relative, List<Doc> files) throws Exception {
        Uri children = DocumentsContract.buildChildDocumentsUriUsingTree(tree, parentId);
        String[] columns = {
                DocumentsContract.Document.COLUMN_DOCUMENT_ID,
                DocumentsContract.Document.COLUMN_DISPLAY_NAME,
                DocumentsContract.Document.COLUMN_MIME_TYPE,
                DocumentsContract.Document.COLUMN_SIZE
        };
        try (Cursor cursor = resolver.query(children, columns, null, null, null)) {
            if (cursor == null) throw new IOException("无法读取所选文件夹");
            while (cursor.moveToNext()) {
                String id = cursor.getString(0);
                String name = safe(cursor.getString(1));
                String mime = cursor.getString(2);
                long size = cursor.isNull(3) ? 0L : Math.max(0L, cursor.getLong(3));
                if (DocumentsContract.Document.MIME_TYPE_DIR.equals(mime)) collect(tree, id, relative + "/" + name, files);
                else files.add(new Doc(DocumentsContract.buildDocumentUriUsingTree(tree, id), relative + "/" + name, size));
            }
        }
    }

    private String displayName(Uri uri, String fallback) {
        try (Cursor cursor = resolver.query(uri, new String[]{DocumentsContract.Document.COLUMN_DISPLAY_NAME}, null, null, null)) {
            if (cursor != null && cursor.moveToFirst()) return cursor.getString(0);
        } catch (Exception ignored) { }
        return fallback;
    }

    private static String safe(String name) {
        String value = name == null ? "未命名" : name.replace('/', '_').replace('\\', '_').trim();
        return value.isEmpty() ? "未命名" : value;
    }

    private static byte[] readLimited(InputStream input, int max) throws IOException {
        java.io.ByteArrayOutputStream output = new java.io.ByteArrayOutputStream();
        byte[] buffer = new byte[1024];
        int count;
        while (output.size() < max && (count = input.read(buffer, 0, Math.min(buffer.length, max - output.size()))) > 0)
            output.write(buffer, 0, count);
        return output.toByteArray();
    }

    private static String mimeForName(String name) {
        String lower = name.toLowerCase(Locale.ROOT);
        if (lower.endsWith(".jpg") || lower.endsWith(".jpeg")) return "image/jpeg";
        if (lower.endsWith(".png")) return "image/png";
        if (lower.endsWith(".webp")) return "image/webp";
        if (lower.endsWith(".gif")) return "image/gif";
        if (lower.endsWith(".txt")) return "text/plain";
        return "application/octet-stream";
    }

    private static final class Doc {
        final Uri uri; final String path; final long size;
        Doc(Uri uri, String path, long size) { this.uri = uri; this.path = path; this.size = size; }
    }

    private static final class Source {
        final Uri uri; final String name; final String mime; final long size; final File file;
        Source(Uri uri, String name, String mime, long size, File file) {
            this.uri = uri; this.name = name; this.mime = mime; this.size = size; this.file = file;
        }
        InputStream open(ContentResolver resolver) throws IOException {
            InputStream input = file == null ? resolver.openInputStream(uri) : new FileInputStream(file);
            if (input == null) throw new IOException("无法读取“" + name + "”");
            return new BufferedInputStream(input);
        }
    }
}
