package com.zwm.gallery;

import android.animation.ValueAnimator;
import android.app.Activity;
import android.content.ClipData;
import android.content.Intent;
import android.content.pm.ResolveInfo;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Color;
import android.graphics.Matrix;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.view.Gravity;
import android.view.HapticFeedbackConstants;
import android.view.View;
import android.view.ViewGroup;
import android.view.animation.LinearInterpolator;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.InputStream;
import java.util.Collections;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Shared overlay chrome for all full-screen single-image previews across Online Gallery,
 * Local Works, and Phone Gallery:
 * Top-left counter/loading pill, top-right [✦ AI] [LIVE] [🗑️] [✕],
 * side ‹ / › pills, and bottom [存图] [分享].
 */
final class UnifiedPreviewChrome {
    interface Callbacks {
        void onPrev();
        void onNext();
        void onClose();
        void onAiEdit();
        void onDelete();
        void onSave(boolean liveOn);
        void onShare(boolean liveOn);
        void onRetryLoad();
        void onLiveToggled(boolean liveOn);
    }

    interface LiveFrameConsumer {
        void apply(float zoom, float offsetX, float offsetY);
        void clear();
    }

    private static final ExecutorService IO_EXEC = Executors.newSingleThreadExecutor();

    private final Activity activity;
    private final LiveFrameConsumer liveConsumer;
    private final TextView counterLabel;
    private final LinearLayout statusBadge;
    private final ProgressBar badgeSpinner;
    private final TextView badgeLabel;
    private final Button aiEditBtn;
    private final Button liveBtn;
    private final Button trashBtn;
    private final Button sidePrevBtn;
    private final Button sideNextBtn;
    private final Button shareBtn;
    private ValueAnimator liveAnimator;
    private boolean liveOn = false;

    UnifiedPreviewChrome(
            Activity activity,
            FrameLayout root,
            boolean isSourceMode,
            LiveFrameConsumer liveConsumer,
            Callbacks callbacks
    ) {
        this.activity = activity;
        this.liveConsumer = liveConsumer;

        int statusBarHeight = ScreenInsets.getStatusBarHeight(activity);
        int navBarHeight = ScreenInsets.getNavigationBarHeight(activity);
        int safeTopPadding = Math.max(dp(14), statusBarHeight + dp(8));
        int safeBottomPadding = Math.max(dp(22), navBarHeight + dp(12));

        // 1. Top-left counter & optional loading pill
        LinearLayout topLeft = new LinearLayout(activity);
        topLeft.setOrientation(LinearLayout.HORIZONTAL);
        topLeft.setGravity(Gravity.CENTER_VERTICAL);
        FrameLayout.LayoutParams tlLp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT,
                Gravity.TOP | Gravity.START);
        tlLp.setMargins(dp(14), safeTopPadding, 0, 0);
        root.addView(topLeft, tlLp);

        counterLabel = new TextView(activity);
        counterLabel.setTextSize(12);
        counterLabel.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        counterLabel.setTextColor(Color.WHITE);
        counterLabel.setGravity(Gravity.CENTER);
        counterLabel.setBackground(round(Color.argb(150, 22, 22, 26), 15));
        counterLabel.setPadding(dp(12), dp(5), dp(12), dp(5));
        counterLabel.setSingleLine(true);
        topLeft.addView(counterLabel, new LinearLayout.LayoutParams(-2, dp(32)));

        statusBadge = new LinearLayout(activity);
        statusBadge.setOrientation(LinearLayout.HORIZONTAL);
        statusBadge.setGravity(Gravity.CENTER_VERTICAL);
        statusBadge.setBackground(round(Color.argb(150, 22, 22, 26), 15));
        statusBadge.setPadding(dp(10), dp(4), dp(10), dp(4));
        statusBadge.setVisibility(View.GONE);

        badgeSpinner = new ProgressBar(activity, null, android.R.attr.progressBarStyleSmall);
        badgeSpinner.setIndeterminate(true);
        statusBadge.addView(badgeSpinner, new LinearLayout.LayoutParams(dp(14), dp(14)));

        badgeLabel = new TextView(activity);
        badgeLabel.setTextSize(11);
        badgeLabel.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        badgeLabel.setTextColor(Color.WHITE);
        LinearLayout.LayoutParams blLp = new LinearLayout.LayoutParams(-2, -2);
        blLp.leftMargin = dp(5);
        statusBadge.addView(badgeLabel, blLp);

        LinearLayout.LayoutParams sbLp = new LinearLayout.LayoutParams(-2, dp(32));
        sbLp.leftMargin = dp(8);
        topLeft.addView(statusBadge, sbLp);

        // 2. Top-right controls: [✦ AI] [LIVE] [🗑️] [✕]
        LinearLayout topRight = new LinearLayout(activity);
        topRight.setOrientation(LinearLayout.HORIZONTAL);
        topRight.setGravity(Gravity.CENTER_VERTICAL);
        FrameLayout.LayoutParams trLp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT,
                Gravity.TOP | Gravity.END);
        trLp.setMargins(0, safeTopPadding, dp(14), 0);
        root.addView(topRight, trLp);

        aiEditBtn = pillButton("✦ AI", 12, Color.rgb(141, 186, 255), Color.argb(180, 25, 35, 55), 16);
        aiEditBtn.setPadding(dp(10), 0, dp(10), 0);
        aiEditBtn.setContentDescription("AI 改图");
        LinearLayout.LayoutParams aiLp = new LinearLayout.LayoutParams(-2, dp(32));
        aiLp.rightMargin = dp(8);
        if (isSourceMode) aiEditBtn.setVisibility(View.GONE);
        topRight.addView(aiEditBtn, aiLp);

        liveBtn = pillButton("LIVE", 11, Color.rgb(226, 232, 240), Color.argb(165, 30, 41, 59), 16);
        liveBtn.setPadding(dp(10), 0, dp(10), 0);
        liveBtn.setContentDescription("切换实况动图预览");
        LinearLayout.LayoutParams liveLp = new LinearLayout.LayoutParams(-2, dp(32));
        liveLp.rightMargin = dp(8);
        topRight.addView(liveBtn, liveLp);

        trashBtn = pillButton("🗑️", 15, Color.WHITE, Color.argb(155, 25, 25, 28), 16);
        trashBtn.setPadding(0, 0, 0, 0);
        trashBtn.setContentDescription("删除当前图片");
        LinearLayout.LayoutParams trBtnLp = new LinearLayout.LayoutParams(dp(32), dp(32));
        trBtnLp.rightMargin = dp(8);
        if (isSourceMode) trashBtn.setVisibility(View.GONE);
        topRight.addView(trashBtn, trBtnLp);

        Button closeBtn = pillButton("✕", 16, Color.WHITE, Color.argb(155, 25, 25, 28), 16);
        closeBtn.setPadding(0, 0, 0, 0);
        closeBtn.setContentDescription("关闭全屏预览");
        topRight.addView(closeBtn, new LinearLayout.LayoutParams(dp(32), dp(32)));

        // 3. Side prev / next pills
        sidePrevBtn = pillButton("‹", 22, Color.WHITE, Color.argb(115, 25, 25, 28), 18);
        sidePrevBtn.setPadding(0, 0, 0, 0);
        FrameLayout.LayoutParams prevLp = new FrameLayout.LayoutParams(dp(36), dp(36), Gravity.START | Gravity.CENTER_VERTICAL);
        prevLp.leftMargin = dp(10);
        root.addView(sidePrevBtn, prevLp);

        sideNextBtn = pillButton("›", 22, Color.WHITE, Color.argb(115, 25, 25, 28), 18);
        sideNextBtn.setPadding(0, 0, 0, 0);
        FrameLayout.LayoutParams nextLp = new FrameLayout.LayoutParams(dp(36), dp(36), Gravity.END | Gravity.CENTER_VERTICAL);
        nextLp.rightMargin = dp(10);
        root.addView(sideNextBtn, nextLp);

        // 4. Bottom 2-button bar: [存图] [分享]
        LinearLayout bottomBar = new LinearLayout(activity);
        bottomBar.setOrientation(LinearLayout.HORIZONTAL);
        bottomBar.setGravity(Gravity.CENTER_VERTICAL);
        FrameLayout.LayoutParams botLp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT,
                Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
        botLp.setMargins(dp(24), 0, dp(24), safeBottomPadding);
        root.addView(bottomBar, botLp);

        Button saveBtn = pillButton("存图", 14, Color.WHITE, Color.argb(215, 36, 40, 48), 22);
        saveBtn.setContentDescription("保存图片到手机相册");
        LinearLayout.LayoutParams svLp = new LinearLayout.LayoutParams(0, dp(44), 1f);
        svLp.rightMargin = dp(12);
        bottomBar.addView(saveBtn, svLp);

        shareBtn = pillButton("分享", 14, Color.WHITE, Color.rgb(38, 145, 94), 22);
        shareBtn.setContentDescription("分享图片");
        LinearLayout.LayoutParams shLp = new LinearLayout.LayoutParams(0, dp(44), 1f);
        bottomBar.addView(shareBtn, shLp);

        // Wire callbacks
        sidePrevBtn.setOnClickListener(v -> {
            v.performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP);
            callbacks.onPrev();
        });
        sideNextBtn.setOnClickListener(v -> {
            v.performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP);
            callbacks.onNext();
        });
        closeBtn.setOnClickListener(v -> {
            v.performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP);
            stopLive();
            callbacks.onClose();
        });
        aiEditBtn.setOnClickListener(v -> {
            v.performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP);
            callbacks.onAiEdit();
        });
        liveBtn.setOnClickListener(v -> {
            v.performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP);
            setLiveState(!liveOn);
            callbacks.onLiveToggled(liveOn);
        });
        trashBtn.setOnClickListener(v -> {
            v.performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP);
            callbacks.onDelete();
        });
        saveBtn.setOnClickListener(v -> {
            v.performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP);
            callbacks.onSave(liveOn);
        });
        shareBtn.setOnClickListener(v -> {
            v.performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP);
            callbacks.onShare(liveOn);
        });
        statusBadge.setOnClickListener(v -> {
            v.performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP);
            callbacks.onRetryLoad();
        });
        setLiveState(false);
    }

    void updateCounter(String text, boolean hasPrev, boolean hasNext) {
        counterLabel.setText(text);
        sidePrevBtn.setEnabled(hasPrev);
        sidePrevBtn.setAlpha(hasPrev ? 1f : 0.25f);
        sideNextBtn.setEnabled(hasNext);
        sideNextBtn.setAlpha(hasNext ? 1f : 0.25f);
    }

    void setLoadingStatus(boolean visible, boolean spinning, String text) {
        statusBadge.setVisibility(visible ? View.VISIBLE : View.GONE);
        badgeSpinner.setVisibility(spinning ? View.VISIBLE : View.GONE);
        if (text != null) badgeLabel.setText(text);
    }

    void setShareButtonLabel(String label) {
        if (label != null && !label.isEmpty()) {
            shareBtn.setText(label);
            shareBtn.setContentDescription(label);
        }
    }

    void setLiveControlsVisible(boolean visible) {
        liveBtn.setVisibility(visible ? View.VISIBLE : View.GONE);
    }

    void setLiveState(boolean enabled) {
        liveOn = enabled;
        if (liveAnimator != null) {
            liveAnimator.cancel();
            liveAnimator = null;
        }
        if (enabled) {
            liveBtn.setText("● LIVE");
            liveBtn.setTextColor(Color.rgb(167, 243, 208));
            liveBtn.setBackground(round(Color.argb(215, 6, 95, 70), 16));
            startLiveAnimator();
        } else {
            liveBtn.setText("LIVE");
            liveBtn.setTextColor(Color.rgb(226, 232, 240));
            liveBtn.setBackground(round(Color.argb(165, 30, 41, 59), 16));
            if (liveConsumer != null) liveConsumer.clear();
        }
    }

    boolean isLiveOn() {
        return liveOn;
    }

    void stopLive() {
        if (liveAnimator != null) {
            liveAnimator.cancel();
            liveAnimator = null;
        }
        if (liveConsumer != null) liveConsumer.clear();
    }

    private void startLiveAnimator() {
        if (liveConsumer == null) return;
        final String mode = OnlineService.getAutoLiveMotionMode(activity);
        final float baseRatio = OnlineService.getAutoLiveRatio(activity);
        final float previewRatio = baseRatio < 1.028f ? 1.028f : baseRatio;
        final long durMs = Math.max(1000L, Math.round(OnlineService.getAutoLiveDuration(activity) * 1000f));
        ValueAnimator anim = ValueAnimator.ofFloat(0f, 1f);
        anim.setDuration(durMs);
        anim.setRepeatCount(ValueAnimator.INFINITE);
        anim.setRepeatMode(ValueAnimator.REVERSE);
        anim.setInterpolator(new LinearInterpolator());
        anim.addUpdateListener(va -> {
            float f = (float) va.getAnimatedValue();
            int frame = Math.round(f * 59f);
            LiveMotionPreset.FrameTransform tf = LiveMotionPreset.computeFrame(mode, previewRatio, frame, 60);
            liveConsumer.apply(tf.zoom, tf.offsetX, tf.offsetY);
        });
        anim.start();
        liveAnimator = anim;
    }

    static byte[] compressUriForAiUpload(Activity activity, Uri uri, int maxSide) throws Exception {
        byte[] raw;
        try (InputStream is = activity.getContentResolver().openInputStream(uri)) {
            if (is == null) throw new IllegalStateException("无法读取图片内容");
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            byte[] buf = new byte[32 * 1024];
            int n;
            while ((n = is.read(buf)) >= 0) bos.write(buf, 0, n);
            raw = bos.toByteArray();
        }
        return compressBytesForAiUpload(raw, maxSide);
    }

    static byte[] compressFileForAiUpload(File file, int maxSide) throws Exception {
        byte[] raw;
        try (java.io.FileInputStream fis = new java.io.FileInputStream(file)) {
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            byte[] buf = new byte[32 * 1024];
            int n;
            while ((n = fis.read(buf)) >= 0) bos.write(buf, 0, n);
            raw = bos.toByteArray();
        }
        return compressBytesForAiUpload(raw, maxSide);
    }

    private static byte[] compressBytesForAiUpload(byte[] raw, int maxSide) throws Exception {
        BitmapFactory.Options bounds = new BitmapFactory.Options();
        bounds.inJustDecodeBounds = true;
        BitmapFactory.decodeByteArray(raw, 0, raw.length, bounds);
        int sample = 1;
        while (bounds.outWidth / sample > maxSide * 2 || bounds.outHeight / sample > maxSide * 2) {
            sample *= 2;
        }
        BitmapFactory.Options opts = new BitmapFactory.Options();
        opts.inSampleSize = sample;
        Bitmap bmp = BitmapFactory.decodeByteArray(raw, 0, raw.length, opts);
        if (bmp == null) throw new IllegalStateException("图片解码失败");
        int orient = LiveExifOrientation.readJpegOrientation(raw);
        bmp = LiveExifOrientation.applyOrientation(bmp, orient);
        int w = bmp.getWidth();
        int h = bmp.getHeight();
        int longest = Math.max(w, h);
        if (longest > maxSide) {
            float sc = (float) maxSide / (float) longest;
            Bitmap scaled = Bitmap.createScaledBitmap(bmp, Math.max(1, Math.round(w * sc)), Math.max(1, Math.round(h * sc)), true);
            if (scaled != bmp) bmp.recycle();
            bmp = scaled;
        }
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        bmp.compress(Bitmap.CompressFormat.JPEG, 88, out);
        bmp.recycle();
        return out.toByteArray();
    }

    static void saveImageFileToGallery(Activity activity, File sourceFile, String displayName, boolean asLive) {
        Toast.makeText(activity, asLive ? "正在保存实况图到相册…" : "正在保存图片到相册…", Toast.LENGTH_SHORT).show();
        IO_EXEC.execute(() -> {
            try {
                File toSave = sourceFile;
                String saveName = (displayName == null || displayName.isEmpty()) ? sourceFile.getName() : displayName;
                if (asLive && !LiveLocalConverter.isAlreadyMotionPhoto(sourceFile)) {
                    File cache = new File(activity.getCacheDir(), "preview_live_cache");
                    if (!cache.exists()) cache.mkdirs();
                    String mode = OnlineService.getAutoLiveMotionMode(activity);
                    File liveFile = new File(cache, "LIVE_" + System.currentTimeMillis() + ".jpg");
                    toSave = LiveLocalConverter.convertFileToFile(
                            activity, sourceFile, liveFile, mode,
                            OnlineService.getAutoLiveRatio(activity),
                            OnlineService.getAutoLiveDuration(activity),
                            OnlineService.isAutoLiveSkipExisting(activity));
                    saveName = liveFile.getName();
                }
                GalleryShareBridge.savePermanent(activity, toSave, saveName);
                activity.runOnUiThread(() ->
                        Toast.makeText(activity, asLive ? "✅ 已保存实况图到系统相册" : "✅ 已保存到系统相册", Toast.LENGTH_SHORT).show());
            } catch (Exception e) {
                activity.runOnUiThread(() ->
                        Toast.makeText(activity, "存图失败：" + e.getMessage(), Toast.LENGTH_LONG).show());
            }
        });
    }

    static void shareImageFileToSystem(Activity activity, File sourceFile, String displayName, boolean asLive) {
        Toast.makeText(activity, asLive ? "正在准备实况分享…" : "正在准备分享…", Toast.LENGTH_SHORT).show();
        IO_EXEC.execute(() -> {
            try {
                File toShare = sourceFile;
                String shareName = (displayName == null || displayName.isEmpty()) ? sourceFile.getName() : displayName;
                if (asLive && !LiveLocalConverter.isAlreadyMotionPhoto(sourceFile)) {
                    File cache = new File(activity.getCacheDir(), "preview_live_cache");
                    if (!cache.exists()) cache.mkdirs();
                    String mode = OnlineService.getAutoLiveMotionMode(activity);
                    File liveFile = new File(cache, "LIVE_" + System.currentTimeMillis() + ".jpg");
                    toShare = LiveLocalConverter.convertFileToFile(
                            activity, sourceFile, liveFile, mode,
                            OnlineService.getAutoLiveRatio(activity),
                            OnlineService.getAutoLiveDuration(activity),
                            OnlineService.isAutoLiveSkipExisting(activity));
                    shareName = liveFile.getName();
                }
                Uri pub = GalleryShareBridge.publish(activity, toShare, shareName);
                GalleryShareBridge.remember(activity, Collections.singletonList(pub), System.currentTimeMillis());
                activity.runOnUiThread(() -> launchShareUri(activity, pub, asLive ? "分享实况图" : "分享图片"));
            } catch (Exception e) {
                activity.runOnUiThread(() ->
                        Toast.makeText(activity, "分享失败：" + e.getMessage(), Toast.LENGTH_LONG).show());
            }
        });
    }

    static void launchShareUri(Activity activity, Uri uri, String title) {
        Intent send = new Intent(Intent.ACTION_SEND);
        send.setType("image/*");
        send.putExtra(Intent.EXTRA_STREAM, uri);
        send.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        send.setClipData(ClipData.newUri(activity.getContentResolver(), "分享图片", uri));
        for (ResolveInfo target : activity.getPackageManager().queryIntentActivities(send, 0)) {
            if (target.activityInfo != null && target.activityInfo.packageName != null) {
                try {
                    activity.grantUriPermission(target.activityInfo.packageName, uri, Intent.FLAG_GRANT_READ_URI_PERMISSION);
                } catch (SecurityException ignored) {
                }
            }
        }
        Intent chooser = Intent.createChooser(send, title);
        chooser.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        activity.startActivity(chooser);
    }

    private Button pillButton(String label, int sp, int textColor, int bgColor, int radiusDp) {
        Button b = new Button(activity);
        b.setText(label);
        b.setTextSize(sp);
        b.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        b.setTextColor(textColor);
        b.setGravity(Gravity.CENTER);
        b.setIncludeFontPadding(false);
        b.setMinWidth(0);
        b.setMinimumWidth(0);
        b.setMinHeight(0);
        b.setMinimumHeight(0);
        b.setAllCaps(false);
        b.setBackground(round(bgColor, radiusDp));
        return b;
    }

    private GradientDrawable round(int color, int radiusDp) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(color);
        d.setCornerRadius(dp(radiusDp));
        return d;
    }

    private int dp(int v) {
        return Math.round(v * activity.getResources().getDisplayMetrics().density);
    }
}
