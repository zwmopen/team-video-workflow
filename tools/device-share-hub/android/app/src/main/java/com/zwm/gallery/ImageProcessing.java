package com.zwm.gallery;

import android.content.Context;
import android.content.SharedPreferences;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.net.Uri;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.Comparator;

final class ImageProcessing {
    private static final int INPUT_LIMIT = 12 * 1024 * 1024;
    private static final long CACHE_LIMIT = 500_000_000L;
    static final String[] LABELS = {"曝光", "白平衡", "色调曲线", "纹理", "边缘", "降噪", "锐化",
            "传感器拟真", "镜头暗角", "镜头畸变与色散", "亮度频域"};
    private static final String[] OPERATORS = {"exposure", "white_balance", "crf", "texture", "edges",
            "denoise", "sharpen", "sensor", "vignette", "lens", "luma_frequency"};
    static final int DEFAULT_OPERATORS = (1 << 0) | (1 << 2);
    private static final boolean NATIVE_AVAILABLE = loadNative();

    private ImageProcessing() {}

    private static boolean loadNative() {
        try {
            System.loadLibrary("image_processing_jni");
            return true;
        } catch (UnsatisfiedLinkError error) {
            return false;
        }
    }

    static SharedPreferences prefs(Context context) {
        return context.getSharedPreferences("image_processing_v1", Context.MODE_PRIVATE);
    }

    static boolean isAvailable() {
        return NATIVE_AVAILABLE;
    }

    static boolean isLiteModuleReady(Context context) {
        return NATIVE_AVAILABLE || (context != null && prefs(context).getBoolean("lite_module_ready", false));
    }

    static boolean isAvailable(Context context) {
        return NATIVE_AVAILABLE || isLiteModuleReady(context);
    }

    static void activateLiteModule(Context context) {
        if (context == null) return;
        prefs(context).edit().putBoolean("lite_module_ready", true).apply();
    }

    static boolean enabled(Context context) {
        return isAvailable(context) && prefs(context).getBoolean("enabled", false) &&
                prefs(context).getInt("strength", 45) > 0;
    }

    private static String preset(int select, int strength, boolean keepLocation, int noise, int gain) throws Exception {
        JSONArray operators = new JSONArray();
        for (int i = 0; i < OPERATORS.length; i++) {
            if ((select & (1 << i)) == 0) continue;
            JSONObject op = new JSONObject().put("id", OPERATORS[i]).put("amount", i == 0 ? 8 : 12);
            if (i == 1) op.put("red", 104).put("blue", 96);
            if (i == 7) op.put("readNoise", noise);
            if (i == 9) op.put("radial", 5).put("dispersion", 3);
            if (i == 10) op.put("gain", gain);
            operators.put(op);
        }
        return new JSONObject().put("pipelineVersion", "1.1.0").put("presetSchemaVersion", 1)
                .put("seed", 18031).put("format", "png").put("strength", strength)
                .put("metadata", "preserve").put("preserveSourceLocation", keepLocation)
                .put("operators", operators).toString();
    }

    static synchronized byte[] preview(byte[] source, int mask, int strength, boolean keepLocation, int noise, int gain)
            throws Exception {
        return preview(null, source, mask, strength, keepLocation, noise, gain);
    }

    static synchronized byte[] preview(Context context, byte[] source, int mask, int strength,
                                       boolean keepLocation, int noise, int gain) throws Exception {
        if (NATIVE_AVAILABLE) {
            return processNative(source, preset(mask, strength, keepLocation, noise, gain));
        }
        if (isLiteModuleReady(context)) {
            return processPureJava(source, mask, strength, noise, gain);
        }
        throw new IOException("图片加工暂不可用");
    }

    static synchronized File prepare(Context context, File source) throws Exception {
        if (!enabled(context)) return source;
        if (source.length() <= 0 || source.length() > INPUT_LIMIT) throw new IOException("图片超出手机加工大小限制");
        SharedPreferences options = prefs(context);
        int mask = options.getInt("operators", DEFAULT_OPERATORS);
        int strengthVal = options.getInt("strength", 45);
        boolean keepLocation = options.getBoolean("keepLocation", true);
        int readNoiseVal = options.getInt("readNoise", 8);
        int freqGainVal = options.getInt("frequencyGain", 8);
        String preset = preset(mask, strengthVal, keepLocation, readNoiseVal, freqGainVal);
        byte[] input = Files.readAllBytes(source.toPath());
        if (input.length > INPUT_LIMIT) throw new IOException("图片超出手机加工大小限制");
        MessageDigest hash = MessageDigest.getInstance("SHA-256");
        byte[] originalHash = hash.digest(input);
        hash.update(originalHash);
        hash.update(preset.getBytes(java.nio.charset.StandardCharsets.UTF_8));
        hash.update((byte) (NATIVE_AVAILABLE ? 1 : 2));
        StringBuilder key = new StringBuilder(64);
        for (byte value : hash.digest()) key.append(Character.forDigit((value >> 4) & 15, 16))
                .append(Character.forDigit(value & 15, 16));

        File directory = new File(context.getCacheDir(), "image-processing-v1");
        if (!directory.isDirectory() && !directory.mkdirs()) throw new IOException("无法创建加工缓存");
        File target = new File(directory, key + ".png");
        if (target.isFile() && target.length() > 0) {
            target.setLastModified(System.currentTimeMillis());
            return target;
        }
        byte[] output = NATIVE_AVAILABLE
                ? processNative(input, preset)
                : processPureJava(input, mask, strengthVal, readNoiseVal, freqGainVal);
        if (output == null || output.length == 0) throw new IOException("图片加工没有输出");
        if (!Arrays.equals(originalHash, sha256(source))) throw new IOException("原图在加工期间发生变动");
        evict(directory, output.length);
        File pending = File.createTempFile("ipc-", ".pending", directory);
        try {
            Files.write(pending.toPath(), output);
            Files.move(pending.toPath(), target.toPath(), StandardCopyOption.ATOMIC_MOVE);
        } finally {
            Files.deleteIfExists(pending.toPath());
        }
        return target;
    }

    static File prepare(Context context, Uri source) throws Exception {
        File temporary = File.createTempFile("ipc-source-", ".image", context.getCacheDir());
        try {
            try (java.io.InputStream input = context.getContentResolver().openInputStream(source);
                 java.io.OutputStream output = new java.io.FileOutputStream(temporary)) {
                if (input == null) throw new IOException("无法读取原图");
                byte[] chunk = new byte[65536];
                int count;
                int total = 0;
                while ((count = input.read(chunk)) != -1) {
                    total += count;
                    if (total > INPUT_LIMIT) throw new IOException("图片超出手机加工大小限制");
                    output.write(chunk, 0, count);
                }
            }
            File result = prepare(context, temporary);
            if (result.equals(temporary)) throw new IOException("图片加工配置已更改，请重新发起分享");
            return result;
        } finally {
            Files.deleteIfExists(temporary.toPath());
        }
    }

    private static byte[] sha256(File file) throws Exception {
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        try (java.io.FileInputStream input = new java.io.FileInputStream(file)) {
            byte[] buffer = new byte[65536];
            int count;
            while ((count = input.read(buffer)) != -1) digest.update(buffer, 0, count);
        }
        return digest.digest();
    }

    private static void evict(File directory, long required) throws IOException {
        File[] files = directory.listFiles(File::isFile);
        if (files == null) throw new IOException("无法检查加工缓存");
        long total = required;
        for (File file : files) total += file.length();
        Arrays.sort(files, Comparator.comparingLong(File::lastModified));
        for (File file : files) {
            if (total <= CACHE_LIMIT) return;
            long size = file.length();
            if (file.delete()) total -= size;
        }
        if (total > CACHE_LIMIT) throw new IOException("加工缓存空间不足");
    }

    private static byte[] processPureJava(byte[] input, int mask, int strength, int readNoise, int frequencyGain)
            throws IOException {
        BitmapFactory.Options bounds = new BitmapFactory.Options();
        bounds.inJustDecodeBounds = true;
        BitmapFactory.decodeByteArray(input, 0, input.length, bounds);
        int sampleSize = 1;
        while ((bounds.outWidth / sampleSize) * (bounds.outHeight / sampleSize) > 9_000_000) {
            sampleSize *= 2;
        }
        BitmapFactory.Options opts = new BitmapFactory.Options();
        opts.inSampleSize = sampleSize;
        opts.inPreferredConfig = Bitmap.Config.ARGB_8888;
        Bitmap decoded = BitmapFactory.decodeByteArray(input, 0, input.length, opts);
        if (decoded == null) throw new IOException("无法解码图片");
        int w = decoded.getWidth();
        int h = decoded.getHeight();
        int[] src = new int[w * h];
        decoded.getPixels(src, 0, w, 0, 0, w, h);
        decoded.recycle();

        int[] out = new int[w * h];
        float s = Math.max(0f, Math.min(1f, strength / 100f));
        boolean opExposure = (mask & (1 << 0)) != 0;
        boolean opWb = (mask & (1 << 1)) != 0;
        boolean opCrf = (mask & (1 << 2)) != 0;
        boolean opTexture = (mask & (1 << 3)) != 0;
        boolean opEdges = (mask & (1 << 4)) != 0;
        boolean opDenoise = (mask & (1 << 5)) != 0;
        boolean opSharpen = (mask & (1 << 6)) != 0;
        boolean opSensor = (mask & (1 << 7)) != 0;
        boolean opVignette = (mask & (1 << 8)) != 0;
        boolean opLens = (mask & (1 << 9)) != 0;
        boolean opFreq = (mask & (1 << 10)) != 0;

        float expMul = opExposure ? (1.0f + 0.14f * s) : 1.0f;
        float rGain = opWb ? (1.0f + 0.06f * s) : 1.0f;
        float bGain = opWb ? (1.0f - 0.05f * s) : 1.0f;
        float freqDelta = opFreq ? (frequencyGain / 40.0f) * 0.18f * s : 0f;
        float halfW = w * 0.5f;
        float halfH = h * 0.5f;
        float invMaxR2 = 1.0f / Math.max(1f, halfW * halfW + halfH * halfH);
        int rng = 18031;

        for (int y = 0; y < h; y++) {
            int ym = Math.max(0, y - 1);
            int yp = Math.min(h - 1, y + 1);
            float dy = y - halfH;
            for (int x = 0; x < w; x++) {
                int idx = y * w + x;
                int px = src[idx];
                int a = (px >>> 24) & 0xff;
                float r = ((px >>> 16) & 0xff);
                float g = ((px >>> 8) & 0xff);
                float b = (px & 0xff);

                if (opDenoise || opSharpen || opTexture || opEdges) {
                    int xm = Math.max(0, x - 1);
                    int xp = Math.min(w - 1, x + 1);
                    int n1 = src[ym * w + x];
                    int n2 = src[yp * w + x];
                    int n3 = src[y * w + xm];
                    int n4 = src[y * w + xp];
                    float avgR = (((n1 >>> 16) & 0xff) + ((n2 >>> 16) & 0xff) + ((n3 >>> 16) & 0xff) + ((n4 >>> 16) & 0xff)) * 0.25f;
                    float avgG = (((n1 >>> 8) & 0xff) + ((n2 >>> 8) & 0xff) + ((n3 >>> 8) & 0xff) + ((n4 >>> 8) & 0xff)) * 0.25f;
                    float avgB = ((n1 & 0xff) + (n2 & 0xff) + (n3 & 0xff) + (n4 & 0xff)) * 0.25f;
                    if (opDenoise) {
                        float blend = 0.35f * s;
                        r += (avgR - r) * blend;
                        g += (avgG - g) * blend;
                        b += (avgB - b) * blend;
                    }
                    if (opSharpen || opTexture || opEdges) {
                        float boost = (opSharpen ? 0.38f : 0f) + (opTexture ? 0.22f : 0f) + (opEdges ? 0.28f : 0f);
                        float detail = boost * s;
                        r += (r - avgR) * detail;
                        g += (g - avgG) * detail;
                        b += (b - avgB) * detail;
                    }
                }

                r *= expMul * rGain;
                g *= expMul;
                b *= expMul * bGain;

                if (opCrf) {
                    float crfAmt = 0.28f * s;
                    r = applyScurve(r, crfAmt);
                    g = applyScurve(g, crfAmt);
                    b = applyScurve(b, crfAmt);
                }
                if (opFreq && freqDelta != 0f) {
                    float luma = 0.299f * r + 0.587f * g + 0.114f * b;
                    float shift = (luma - 128f) * freqDelta;
                    r += shift;
                    g += shift;
                    b += shift;
                }
                if (opVignette || opLens) {
                    float dx = x - halfW;
                    float r2 = (dx * dx + dy * dy) * invMaxR2;
                    if (opVignette) {
                        float vig = 1.0f - (0.24f * s) * r2;
                        r *= vig;
                        g *= vig;
                        b *= vig;
                    }
                    if (opLens) {
                        r *= (1.0f + 0.03f * s * r2);
                        b *= (1.0f - 0.03f * s * r2);
                    }
                }
                if (opSensor && readNoise > 0) {
                    rng = rng * 1664525 + 1013904223;
                    float n = (((rng >>> 16) & 0xff) - 127.5f) * (readNoise / 100.0f) * 0.14f * s;
                    r += n;
                    g += n;
                    b += n;
                }

                int ri = Math.max(0, Math.min(255, Math.round(r)));
                int gi = Math.max(0, Math.min(255, Math.round(g)));
                int bi = Math.max(0, Math.min(255, Math.round(b)));
                out[idx] = (a << 24) | (ri << 16) | (gi << 8) | bi;
            }
        }

        Bitmap resultBmp = Bitmap.createBitmap(out, w, h, Bitmap.Config.ARGB_8888);
        java.io.ByteArrayOutputStream png = new java.io.ByteArrayOutputStream();
        try {
            if (!resultBmp.compress(Bitmap.CompressFormat.PNG, 100, png)) {
                throw new IOException("无法编码加工图片");
            }
        } finally {
            resultBmp.recycle();
        }
        return png.toByteArray();
    }

    private static float applyScurve(float v, float amount) {
        float t = Math.max(0f, Math.min(1f, v / 255f));
        float smooth = t * t * (3f - 2f * t);
        return (t + (smooth - t) * amount) * 255f;
    }

    private static native byte[] processNative(byte[] input, String preset) throws IOException;
}
