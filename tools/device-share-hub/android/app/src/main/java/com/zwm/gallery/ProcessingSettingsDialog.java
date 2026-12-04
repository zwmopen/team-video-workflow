package com.zwm.gallery;

import android.app.Activity;
import android.content.SharedPreferences;
import android.content.res.ColorStateList;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Shader;
import android.os.Bundle;
import android.widget.Button;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.SeekBar;
import android.widget.Switch;
import android.widget.TextView;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class ProcessingSettingsDialog extends SettingsScreen {
    private final Activity ownerActivity;
    ProcessingSettingsDialog(Activity owner) { super(owner); this.ownerActivity = owner; }
    private final ExecutorService previewWorker = Executors.newSingleThreadExecutor();
    private final Switch[] operators = new Switch[ImageProcessing.LABELS.length];
    private Switch enabled;
    private Switch keepLocation;
    private SeekBar strength;
    private SeekBar noise;
    private SeekBar frequency;
    private ImageView resultImage;
    private TextView previewStatus;
    private Button refreshButton;
    private LinearLayout onDemandCard;
    private Bitmap sample;

    @Override protected String title() { return "图片加工"; }

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        boolean ready = ImageProcessing.isAvailable(getContext());
        if (!ready) {
            onDemandCard = section("按需组件（免重装）");
            TextView tip = label("点击下方按钮即可原地加载轻量化图片加工引擎，无需重新安装 App。", 14, false);
            secondary(tip);
            onDemandCard.addView(tip);
            onDemandCard.addView(button("一键加载并启用（免重装）", () -> activateLiteEngine()));
        } else {
            LinearLayout badge = section("当前加工引擎");
            TextView info = label(ImageProcessing.isAvailable()
                    ? "原生高精度 C++ 引擎 · 已就绪"
                    : "轻量化内置引擎 · 已按需加载（免重装）", 14, false);
            secondary(info);
            badge.addView(info);
        }
        SharedPreferences prefs = ImageProcessing.prefs(getContext());
        enabled = toggle(section("分享设置"), "分享时加工图片", prefs.getBoolean("enabled", false));
        strength = adjustment(section("整体效果"), "加工强度", prefs.getInt("strength", 45), 100, "%");
        int selected = prefs.getInt("operators", ImageProcessing.DEFAULT_OPERATORS);
        addOperators("色彩和亮度", 0, 3, selected);
        addOperators("画面细节", 3, 7, selected);
        addOperators("镜头和成像效果", 7, operators.length, selected);

        LinearLayout advanced = section("高级设置");
        keepLocation = toggle(advanced, "保留原有拍摄地点", prefs.getBoolean("keepLocation", true));
        noise = adjustment(advanced, "传感器噪点", prefs.getInt("readNoise", 8), 100, "");
        frequency = adjustment(advanced, "亮度细节调整", prefs.getInt("frequencyGain", 8) + 40, 80, "");

        LinearLayout preview = section("效果预览");
        sample = sampleImage();
        ImageView original = previewImage(preview, "示例原图");
        original.setImageBitmap(sample);
        resultImage = previewImage(preview, "加工结果");
        previewStatus = label(ready
                ? "点「预览当前设置」查看效果"
                : "点击上方「一键加载并启用（免重装）」即可立即预览并用于分享加工", 14, false);
        secondary(previewStatus);
        preview.addView(previewStatus);
        refreshButton = button("预览当前设置", () -> {});
        refreshButton.setEnabled(ready);
        refreshButton.setOnClickListener(v -> preview(refreshButton));
        preview.addView(refreshButton);

        action("取消", this::dismiss);
        action("保存", () -> {
            prefs.edit().putBoolean("enabled", enabled.isChecked()).putInt("strength", strength.getProgress())
                    .putInt("operators", selectedOperators()).putBoolean("keepLocation", keepLocation.isChecked())
                    .putInt("readNoise", noise.getProgress()).putInt("frequencyGain", frequency.getProgress() - 40)
                    .apply();
            dismiss();
        });
    }

    private void addOperators(String heading, int first, int end, int selected) {
        LinearLayout panel = section(heading);
        for (int i = first; i < end; i++) {
            operators[i] = toggle(panel, ImageProcessing.LABELS[i], (selected & (1 << i)) != 0);
        }
    }

    private int selectedOperators() {
        int result = 0;
        for (int i = 0; i < operators.length; i++) if (operators[i].isChecked()) result |= 1 << i;
        return result;
    }

    private SeekBar adjustment(LinearLayout panel, String title, int progress, int max, String unit) {
        TextView caption = label("", 15, false);
        panel.addView(caption);
        SeekBar bar = new SeekBar(getContext());
        bar.setMax(max);
        bar.setProgress(progress);
        ColorStateList tint = ColorStateList.valueOf(ThemePalette.getBrandLightText(getContext()));
        bar.setThumbTintList(tint);
        bar.setProgressTintList(tint);
        bar.setContentDescription(title);
        bar.setMinHeight(dp(48));
        panel.addView(bar, new LinearLayout.LayoutParams(-1, -2));
        int offset = max == 80 ? 40 : 0;
        caption.setText(title + "  " + (bar.getProgress() - offset) + unit);
        bar.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override public void onProgressChanged(SeekBar control, int value, boolean user) {
                caption.setText(title + "  " + (value - offset) + unit);
            }
            @Override public void onStartTrackingTouch(SeekBar control) {}
            @Override public void onStopTrackingTouch(SeekBar control) {}
        });
        return bar;
    }

    private ImageView previewImage(LinearLayout panel, String caption) {
        TextView label = label(caption, 14, false);
        panel.addView(label);
        ImageView image = new ImageView(getContext());
        image.setContentDescription(caption);
        image.setScaleType(ImageView.ScaleType.FIT_CENTER);
        panel.addView(image, new LinearLayout.LayoutParams(-1, dp(132)));
        return image;
    }

    private void activateLiteEngine() {
        ImageProcessing.activateLiteModule(getContext());
        enabled.setChecked(true);
        if (onDemandCard != null) {
            onDemandCard.removeAllViews();
            TextView ok = label("已就地激活轻量化加工引擎（免重装），正在生成效果预览…", 14, false);
            secondary(ok);
            onDemandCard.addView(ok);
        }
        if (refreshButton != null) {
            refreshButton.setEnabled(true);
            preview(refreshButton);
        }
    }

    private void preview(Button action) {
        action.setEnabled(false);
        previewStatus.setText("正在生成预览…");
        int mask = selectedOperators();
        int level = strength.getProgress();
        int readNoise = noise.getProgress();
        int gain = frequency.getProgress() - 40;
        boolean preserveLocation = keepLocation.isChecked();
        final android.content.Context ctx = getContext();
        previewWorker.execute(() -> {
            Bitmap output = null;
            try {
                java.io.ByteArrayOutputStream input = new java.io.ByteArrayOutputStream();
                sample.compress(Bitmap.CompressFormat.PNG, 100, input);
                byte[] bytes = ImageProcessing.preview(ctx, input.toByteArray(), mask, level, preserveLocation, readNoise, gain);
                output = BitmapFactory.decodeByteArray(bytes, 0, bytes.length);
            } catch (Exception ignored) {}
            Bitmap ready = output;
            runOnUiThread(() -> {
                if (!isShowing()) return;
                resultImage.setImageBitmap(ready);
                previewStatus.setText(ready == null ? "预览失败，请重试" : "预览已更新，保存后应用于分享");
                action.setEnabled(true);
            });
        });
    }

    private static Bitmap sampleImage() {
        Bitmap image = Bitmap.createBitmap(480, 260, Bitmap.Config.ARGB_8888);
        Canvas canvas = new Canvas(image);
        Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        paint.setShader(new LinearGradient(0, 0, 480, 260, 0xff315b83, 0xff94b5a0, Shader.TileMode.CLAMP));
        canvas.drawRect(0, 0, 480, 260, paint);
        paint.setShader(null);
        paint.setColor(0xffe8ba74);
        canvas.drawCircle(252, 117, 68, paint);
        paint.setColor(0xff26384b);
        for (int i = 28; i < 440; i += 7) canvas.drawLine(i, 184, i + 7, 221, paint);
        return image;
    }

    @Override protected void onStop() {
        previewWorker.shutdownNow();
        super.onStop();
    }
}
