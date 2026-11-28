package com.zwm.gallery;

import android.app.AlertDialog;
import android.content.Context;
import android.content.SharedPreferences;
import android.net.Uri;
import android.widget.LinearLayout;
import android.widget.SeekBar;
import android.widget.TextView;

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
    private static final String[] LABELS = {"曝光", "白平衡", "色调曲线", "纹理", "边缘", "降噪", "锐化",
            "传感器拟真", "镜头暗角", "镜头畸变与色散", "亮度频域"};
    private static final String[] OPERATORS = {"exposure", "white_balance", "crf", "texture", "edges",
            "denoise", "sharpen", "sensor", "vignette", "lens", "luma_frequency"};
    private static final int DEFAULT_OPERATORS = (1 << 0) | (1 << 2);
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

    static boolean enabled(Context context) {
        return NATIVE_AVAILABLE && prefs(context).getBoolean("enabled", false) &&
                prefs(context).getInt("strength", 45) > 0;
    }

    static void settings(Context context) {
        SharedPreferences prefs = prefs(context);
        int current = prefs.getInt("operators", DEFAULT_OPERATORS);
        boolean[] enabled = new boolean[LABELS.length + 1];
        for (int i = 0; i < LABELS.length; i++) enabled[i] = (current & (1 << i)) != 0;
        enabled[LABELS.length] = prefs.getBoolean("strip", false);
        String[] labels = Arrays.copyOf(LABELS, LABELS.length + 1);
        labels[LABELS.length] = "剥离元数据";

        LinearLayout box = new LinearLayout(context);
        box.setOrientation(LinearLayout.VERTICAL);
        int pad = Math.round(20 * context.getResources().getDisplayMetrics().density);
        box.setPadding(pad, pad / 2, pad, 0);
        TextView value = new TextView(context);
        SeekBar strength = new SeekBar(context);
        strength.setMax(100);
        strength.setProgress(prefs.getInt("strength", 45));
        value.setText("加工强度 " + strength.getProgress() + "%");
        strength.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override public void onProgressChanged(SeekBar bar, int progress, boolean user) {
                value.setText("加工强度 " + progress + "%");
            }
            @Override public void onStartTrackingTouch(SeekBar bar) {}
            @Override public void onStopTrackingTouch(SeekBar bar) {}
        });
        box.addView(value);
        box.addView(strength);
        new AlertDialog.Builder(context, ThemePalette.dialogThemeRes(context))
                .setTitle("图片加工")
                .setView(box)
                .setMultiChoiceItems(labels, enabled, (dialog, which, on) -> enabled[which] = on)
                .setNegativeButton("取消", null)
                .setPositiveButton("保存", (dialog, which) -> {
                    int mask = 0;
                    for (int i = 0; i < OPERATORS.length; i++) if (enabled[i]) mask |= 1 << i;
                    prefs.edit().putInt("operators", mask).putInt("strength", strength.getProgress())
                            .putBoolean("strip", enabled[LABELS.length]).apply();
                }).show();
    }

    static synchronized File prepare(Context context, File source) throws Exception {
        if (!enabled(context)) return source;
        if (source.length() <= 0 || source.length() > INPUT_LIMIT) throw new IOException("图片超出手机加工大小限制");
        SharedPreferences options = prefs(context);
        JSONArray operators = new JSONArray();
        int select = options.getInt("operators", DEFAULT_OPERATORS);
        for (int i = 0; i < OPERATORS.length; i++) {
            if ((select & (1 << i)) == 0) continue;
            JSONObject op = new JSONObject().put("id", OPERATORS[i]).put("amount", i == 0 ? 8 : 12);
            if (i == 1) op.put("red", 104).put("blue", 96);
            if (i == 9) op.put("radial", 5).put("dispersion", 3);
            operators.put(op);
        }
        String preset = new JSONObject().put("pipelineVersion", "1.0.0").put("presetSchemaVersion", 1)
                .put("seed", 18031).put("format", "png").put("strength", options.getInt("strength", 45))
                .put("metadata", options.getBoolean("strip", false) ? "strip" : "preserve")
                .put("operators", operators).toString();
        byte[] input = Files.readAllBytes(source.toPath());
        if (input.length > INPUT_LIMIT) throw new IOException("图片超出手机加工大小限制");
        MessageDigest hash = MessageDigest.getInstance("SHA-256");
        byte[] originalHash = hash.digest(input);
        hash.update(originalHash);
        hash.update(preset.getBytes(java.nio.charset.StandardCharsets.UTF_8));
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
        byte[] output = processNative(input, preset);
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

    private static native byte[] processNative(byte[] input, String preset) throws IOException;
}
