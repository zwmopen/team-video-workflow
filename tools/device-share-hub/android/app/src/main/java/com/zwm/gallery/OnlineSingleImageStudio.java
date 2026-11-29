package com.zwm.gallery;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.Dialog;
import android.content.ClipData;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Color;
import android.net.Uri;
import android.view.Gravity;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.SeekBar;
import android.widget.TextView;

import java.io.File;
import java.io.IOException;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Single-image session. Downloads the exact asset first and edits a separate cached copy. */
final class OnlineSingleImageStudio {
    private final Activity owner;
    private final OnlineGalleryClient client;
    private final String workId;
    private final String path;
    private final String title;
    private final Dialog dialog;
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private ImageView image;
    private TextView status;
    private Bitmap originalPreview;
    private Bitmap processedPreview;
    private File original;
    private File processed;
    private int operators = ImageProcessing.DEFAULT_OPERATORS;
    private int strength = 45;
    private boolean working;
    private boolean comparingOriginal = true;

    OnlineSingleImageStudio(Activity owner, OnlineGalleryClient client, String workId, String path, String title,
                            Bitmap placeholder) {
        this.owner = owner;
        this.client = client;
        this.workId = workId;
        this.path = path;
        this.title = title;
        this.originalPreview = placeholder;
        dialog = new Dialog(owner, android.R.style.Theme_Black_NoTitleBar_Fullscreen);
    }

    void show() {
        LinearLayout root = new LinearLayout(owner);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.BLACK);
        root.setPadding(dp(12), dp(8), dp(12), dp(8));
        root.setOnApplyWindowInsetsListener((view, insets) -> {
            view.setPadding(dp(12) + insets.getSystemWindowInsetLeft(), dp(8),
                    dp(12) + insets.getSystemWindowInsetRight(), dp(8) + insets.getSystemWindowInsetBottom());
            return insets;
        });

        LinearLayout header = row();
        header.addView(button("‹ 返回", dialog::dismiss));
        TextView heading = label(title);
        heading.setTextSize(18);
        header.addView(heading, new LinearLayout.LayoutParams(0, -2, 1));
        root.addView(header);

        image = new ImageView(owner);
        image.setContentDescription(title);
        image.setScaleType(ImageView.ScaleType.FIT_CENTER);
        image.setImageBitmap(originalPreview);
        root.addView(image, new LinearLayout.LayoutParams(-1, 0, 1));
        status = label("");
        status.setTextColor(0xFFD0D0D0);
        root.addView(status);

        LinearLayout tools = row();
        addTool(tools, "加工", this::edit);
        addTool(tools, "对比", this::compare);
        addTool(tools, "详情", this::details);
        addTool(tools, "分享", this::share);
        root.addView(tools);
        dialog.setContentView(root);
        dialog.setOnDismissListener(ignored -> worker.shutdownNow());
        dialog.show();
        if (dialog.getWindow() != null) dialog.getWindow().setLayout(-1, -1);
        root.requestApplyInsets();
        loadOriginal();
    }

    private void loadOriginal() {
        if (working) return;
        working = true;
        status.setText("正在下载原始文件…");
        client.downloadWorkImages(workId, Collections.singletonList(path), new OnlineGalleryClient.Callback<List<File>>() {
            @Override public void onSuccess(List<File> files) {
                if (!dialog.isShowing()) return;
                if (files.isEmpty()) { loadFailed(); return; }
                File file = files.get(0);
                worker.execute(() -> {
                    Bitmap preview = preview(file);
                    owner.runOnUiThread(() -> {
                        if (!dialog.isShowing()) return;
                        if (preview == null) { loadFailed(); return; }
                        working = false;
                        original = file;
                        originalPreview = preview;
                        restore();
                    });
                });
            }
            @Override public void onError(Exception error) {
                if (dialog.isShowing()) loadFailed();
            }
        });
    }

    private void loadFailed() {
        working = false;
        status.setText("原始文件读取失败，点击详情重试");
    }

    private boolean ready() {
        if (working) return false;
        if (original != null) return true;
        loadOriginal();
        return false;
    }

    private void edit() {
        if (!ready()) return;
        ScrollView scroll = new ScrollView(owner);
        LinearLayout options = new LinearLayout(owner);
        options.setPadding(dp(16), 0, dp(16), dp(8));
        options.setOrientation(LinearLayout.VERTICAL);
        scroll.addView(options);
        int[] index = {0, 1, 2, 3, 5, 6};
        CheckBox[] boxes = new CheckBox[index.length];
        TextView amount = new TextView(owner);
        amount.setTextColor(ThemePalette.getTextPrimary(owner));
        amount.setText("加工强度 " + strength + "%");
        options.addView(amount);
        SeekBar slider = new SeekBar(owner);
        slider.setContentDescription("加工强度");
        android.content.res.ColorStateList accent = android.content.res.ColorStateList.valueOf(ThemePalette.getPillSelectedBg(owner));
        slider.setProgressTintList(accent);
        slider.setThumbTintList(accent);
        slider.setMax(100);
        slider.setProgress(strength);
        slider.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override public void onProgressChanged(SeekBar bar, int value, boolean user) {
                amount.setText("加工强度 " + value + "%");
            }
            @Override public void onStartTrackingTouch(SeekBar bar) {}
            @Override public void onStopTrackingTouch(SeekBar bar) {}
        });
        options.addView(slider);
        for (int n = 0; n < index.length; n++) {
            CheckBox box = new CheckBox(owner);
            box.setText(ImageProcessing.LABELS[index[n]]);
            box.setTextColor(ThemePalette.getTextPrimary(owner));
            box.setButtonTintList(accent);
            box.setChecked((operators & (1 << index[n])) != 0);
            box.setMinimumHeight(dp(48));
            boxes[n] = box;
            options.addView(box);
        }
        new AlertDialog.Builder(owner, ThemePalette.dialogThemeRes(owner))
                .setTitle("调整当前图片").setView(scroll)
                .setNegativeButton("取消", null)
                .setNeutralButton("恢复原图", (d, which) -> restore())
                .setPositiveButton("生成副本", (d, which) -> {
                    int selected = 0;
                    for (int n = 0; n < index.length; n++) if (boxes[n].isChecked()) selected |= 1 << index[n];
                    render(selected, slider.getProgress());
                }).show();
    }

    private void render(int selected, int amount) {
        operators = selected;
        strength = amount;
        if (selected == 0 || amount == 0) { restore(); return; }
        working = true;
        status.setText("正在生成加工副本…");
        File input = original;
        boolean keepLocation = ImageProcessing.prefs(owner).getBoolean("keepLocation", true);
        worker.execute(() -> {
            try {
                File output = ImageProcessing.prepare(owner, input, selected, amount, keepLocation, 8, 8);
                Bitmap preview = preview(output);
                String sourceSize = dimensions(input);
                if (preview == null || "尺寸未知".equals(sourceSize) || !sourceSize.equals(dimensions(output))) {
                    throw new IOException("图片尺寸校验失败");
                }
                owner.runOnUiThread(() -> {
                    if (!dialog.isShowing()) return;
                    working = false;
                    processed = output;
                    processedPreview = preview;
                    comparingOriginal = false;
                    image.setImageBitmap(preview);
                    status.setText("加工副本 · " + dimensions(output));
                });
            } catch (Exception error) {
                owner.runOnUiThread(() -> {
                    if (!dialog.isShowing()) return;
                    working = false;
                    restore();
                    status.setText("加工失败，已回到原图");
                });
            }
        });
    }

    private void restore() {
        processed = null;
        processedPreview = null;
        comparingOriginal = true;
        image.setImageBitmap(originalPreview);
        status.setText("原图 · " + dimensions(original));
    }

    private void compare() {
        if (!ready()) return;
        if (processed == null) { status.setText("先生成加工副本"); return; }
        comparingOriginal = !comparingOriginal;
        image.setImageBitmap(comparingOriginal ? originalPreview : processedPreview);
        status.setText(comparingOriginal ? "加工前" : "加工后");
    }

    private void details() {
        if (!ready()) return;
        String description = path.replace("__src__:", "") + "\n" + dimensions(original) + " · "
                + android.text.format.Formatter.formatFileSize(owner, original.length());
        try {
            android.media.ExifInterface exif = new android.media.ExifInterface(original.getPath());
            String model = exif.getAttribute(android.media.ExifInterface.TAG_MODEL);
            String date = exif.getAttribute(android.media.ExifInterface.TAG_DATETIME_ORIGINAL);
            description += "\n拍摄设备 · " + (model == null ? "未记录" : model)
                    + "\n拍摄时间 · " + (date == null ? "未记录" : date);
        } catch (IOException ignored) {
            description += "\n拍摄信息 · 未记录";
        }
        if (processed != null) {
            description += "\n加工副本 · PNG · "
                    + android.text.format.Formatter.formatFileSize(owner, processed.length());
        }
        new AlertDialog.Builder(owner, ThemePalette.dialogThemeRes(owner))
                .setTitle("图片详情").setMessage(description).setPositiveButton("完成", null).show();
    }

    private void share() {
        if (!ready()) return;
        String[] options = processed == null ? new String[]{"分享原始文件", "分享实况照片"}
                : new String[]{"分享原始文件", "分享加工副本", "分享实况照片"};
        new AlertDialog.Builder(owner, ThemePalette.dialogThemeRes(owner))
                .setTitle("分享当前图片").setItems(options, (d, choice) -> {
                    if (choice == options.length - 1) {
                        publish(processed == null ? original : processed, "实况照片.jpg", true);
                        return;
                    }
                    File file = choice == 0 ? original : processed;
                    if (file != null) publish(file, choice == 0 ? path.replace("__src__:", "") : "加工副本.png", false);
                }).setNegativeButton("取消", null).show();
    }

    private void publish(File file, String shareName, boolean live) {
        working = true;
        if (live) status.setText("正在制作实况照片…");
        worker.execute(() -> {
            File temporary = null;
            try {
                File item = file;
                if (live && !LiveLocalConverter.isAlreadyMotionPhoto(file)) {
                    temporary = File.createTempFile("studio-live-", ".jpg", owner.getCacheDir());
                    item = LiveLocalConverter.convertFileToFile(owner, file, temporary,
                            OnlineService.getAutoLiveMotionMode(owner), OnlineService.getAutoLiveRatio(owner),
                            OnlineService.getAutoLiveDuration(owner), true);
                }
                Uri uri = GalleryShareBridge.publish(owner, item, new File(shareName.replace('\\', '/')).getName());
                if (uri == null) throw new IOException("图片不可分享");
                GalleryShareBridge.remember(owner, Collections.singletonList(uri), System.currentTimeMillis());
                owner.runOnUiThread(() -> {
                    if (!dialog.isShowing()) return;
                    working = false;
                    Intent send = new Intent(Intent.ACTION_SEND).setType("image/*")
                            .putExtra(Intent.EXTRA_STREAM, uri).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                    send.setClipData(ClipData.newUri(owner.getContentResolver(), "作品图片", uri));
                    try {
                        owner.startActivity(Intent.createChooser(send, "分享当前图片"));
                    } catch (android.content.ActivityNotFoundException error) {
                        status.setText("没有可用的分享应用");
                    }
                });
            } catch (Exception error) {
                owner.runOnUiThread(() -> {
                    if (!dialog.isShowing()) return;
                    working = false;
                    status.setText("分享准备失败，原图可继续分享");
                });
            } finally {
                if (temporary != null) temporary.delete();
            }
        });
    }

    private static Bitmap preview(File file) {
        if (android.os.Build.VERSION.SDK_INT >= 28) {
            try {
                return android.graphics.ImageDecoder.decodeBitmap(android.graphics.ImageDecoder.createSource(file),
                        (decoder, info, source) -> {
                            int edge = Math.max(info.getSize().getHeight(), info.getSize().getWidth());
                            decoder.setTargetSampleSize(Math.max(1, (edge + 2399) / 2400));
                        });
            } catch (IOException error) {
                return null;
            }
        }
        BitmapFactory.Options options = new BitmapFactory.Options();
        options.inJustDecodeBounds = true;
        BitmapFactory.decodeFile(file.getPath(), options);
        options.inSampleSize = 1;
        while (Math.max(options.outWidth, options.outHeight) / options.inSampleSize > 2400) options.inSampleSize *= 2;
        options.inJustDecodeBounds = false;
        return BitmapFactory.decodeFile(file.getPath(), options);
    }

    private static String dimensions(File file) {
        BitmapFactory.Options options = new BitmapFactory.Options();
        options.inJustDecodeBounds = true;
        BitmapFactory.decodeFile(file.getPath(), options);
        if (options.outWidth < 1 || options.outHeight < 1) return "尺寸未知";
        int width = options.outWidth, height = options.outHeight;
        try {
            android.media.ExifInterface exif = new android.media.ExifInterface(file.getPath());
            int orientation = exif.getAttributeInt(android.media.ExifInterface.TAG_ORIENTATION, 1);
            if (orientation >= 5 && orientation <= 8) {
                width = options.outHeight;
                height = options.outWidth;
            }
        } catch (IOException ignored) {}
        return width + " × " + height;
    }

    private LinearLayout row() {
        LinearLayout row = new LinearLayout(owner);
        row.setGravity(Gravity.CENTER_VERTICAL);
        return row;
    }

    private void addTool(LinearLayout row, String title, Runnable action) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1);
        params.setMargins(dp(3), dp(4), dp(3), 0);
        row.addView(button(title, action), params);
    }

    private Button button(String title, Runnable action) {
        Button button = new Button(owner);
        button.setAllCaps(false);
        button.setText(title);
        button.setTextColor(Color.WHITE);
        button.setTextSize(14);
        button.setMinWidth(0);
        button.setMinimumWidth(0);
        button.setMinimumHeight(dp(48));
        button.setPadding(dp(8), 0, dp(8), 0);
        button.setBackground(ThemePalette.round(0xFF333335, 17, owner.getResources().getDisplayMetrics().density));
        button.setOnClickListener(view -> action.run());
        return button;
    }

    private TextView label(String text) {
        TextView label = new TextView(owner);
        label.setTextColor(Color.WHITE);
        label.setText(text);
        label.setGravity(Gravity.CENTER);
        return label;
    }

    private int dp(int value) {
        return Math.round(value * owner.getResources().getDisplayMetrics().density);
    }
}
