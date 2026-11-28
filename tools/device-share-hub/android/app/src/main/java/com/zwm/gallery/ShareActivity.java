package com.zwm.gallery;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.ResolveInfo;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.graphics.Color;
import android.view.Gravity;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;

import java.util.ArrayList;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class ShareActivity extends Activity {
    public static final String EXTRA_WORK_ID = "workId";
    public static final String EXTRA_IMAGE_NAMES = "imageNames";
    public static final String EXTRA_PLATFORM = "platform";
    /** 调用方按按钮抽好的文案；存在时优先于按 platform 回查。 */
    public static final String EXTRA_COPY_TEXT = "copyText";
    private static final int REQUEST_SHARE = 501;
    private static final String ACTION_TARGET_CHOSEN = "com.zwm.gallery.SHARE_TARGET_CHOSEN";
    private static final long CHOSEN_CALLBACK_GRACE_MS = 1_200L;
    // Clone-space routers on low-memory VIVO devices can need well over ten seconds
    // to warm the real editor after their lightweight routing activity returns.
    private static final long DEFERRED_TARGET_WAIT_MS = 20_000L;

    private WorkLibrary library;
    private String workId;
    private String platform;
    private boolean launched;
    private boolean waitingForDeferredTarget;
    private boolean shareFlowFinished;
    private boolean chosenReceiverRegistered;
    private int pendingResultCode;
    private final ShareOutcomeDecider outcomeDecider = new ShareOutcomeDecider();
    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final BroadcastReceiver chosenReceiver = new BroadcastReceiver() {
        @Override public void onReceive(Context context, Intent intent) {
            android.content.ComponentName component = intent.getParcelableExtra(Intent.EXTRA_CHOSEN_COMPONENT);
            DiagnosticLog.write(ShareActivity.this, "share_target_chosen",
                    component == null ? "unknown" : component.getPackageName());
            ShareOutcomeDecider.Action action =
                    outcomeDecider.onTargetChosen(SystemClock.elapsedRealtime());
            if (action == ShareOutcomeDecider.Action.MARK_SHARED) {
                DiagnosticLog.write(ShareActivity.this, "share_target_chosen_late", workId);
                finishShareFlow(pendingResultCode, "late_chosen_callback");
            }
        }
    };

    @Override
    @SuppressLint("UnspecifiedRegisterReceiverFlag") // Flag overload only exists on API 33+; older releases use the legacy API.
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        try {
            workId = getIntent().getStringExtra(EXTRA_WORK_ID);
            if (workId == null || workId.isEmpty()) throw new IllegalStateException("没有指定作品");
            platform = getIntent().getStringExtra(EXTRA_PLATFORM);
            if (platform == null || platform.isEmpty()) platform = "legacy";
            library = new WorkLibrary(new java.io.File(getFilesDir(), "work-library"));
            IntentFilter chosenFilter = new IntentFilter(ACTION_TARGET_CHOSEN);
            if (Build.VERSION.SDK_INT >= 33) {
                registerReceiver(chosenReceiver, chosenFilter, Context.RECEIVER_NOT_EXPORTED);
            } else {
                registerReceiver(chosenReceiver, chosenFilter);
            }
            chosenReceiverRegistered = true;
            WorkLibrary.WorkEntry work = library.getActive(workId);
            if (work == null) throw new IllegalStateException("作品不存在或已进入回收站");
            DiagnosticLog.write(this, "share_activity_open", workId);
            setContentView(ScreenInsets.protect(preparingView()));
            // DSH-193：系统栏（状态栏/导航栏）必须跟着主题走。
            // 之前只有 MainActivity / SettingsActivity 调过 applySystemBarAppearance，
            // 其余界面在深色模式下会出现「内容深色 + 上下两条浅色系统栏」的白边。
            ThemePalette.applySystemBarAppearance(this);
            prepareShare(work);
        } catch (Exception error) {
            DiagnosticLog.write(this, "share_activity_failed", error.getMessage());
            Toast.makeText(this, "无法打开作品：" + error.getMessage(), Toast.LENGTH_LONG).show();
            finish();
        }
    }

    private void prepareShare(WorkLibrary.WorkEntry work) {
        if (launched) return;
        launched = true;
        worker.execute(() -> {
            try {
                PlatformCopyParser.Platform selectedPlatform = platformFor(platform);
                // 【2026-09-21 修复】优先使用调用方已按按钮抽好的文案。
                // 多版本文案（MULTI）下 parse() 认不出「点的是哪一版」，只能报缺失/返原文；
                // 由 MainActivity 直传成品文案，从构造上保证「按钮标签 == 剪贴板内容」。
                String supplied = getIntent().getStringExtra(EXTRA_COPY_TEXT);
                PlatformCopyParser.Result parsed = (supplied != null && !supplied.trim().isEmpty())
                        ? new PlatformCopyParser.Result(PlatformCopyParser.Status.OK, supplied)
                        : PlatformCopyParser.parse(work.text, selectedPlatform);
                if (parsed.status == PlatformCopyParser.Status.MISSING) {
                    throw new IllegalStateException("当前作品未找到" + selectedPlatform.displayName + "文案");
                }
                if (parsed.status == PlatformCopyParser.Status.UNREADABLE) {
                    throw new IllegalStateException("文案读取失败");
                }
                ArrayList<String> requested = getIntent().getStringArrayListExtra(EXTRA_IMAGE_NAMES);
                java.util.List<String> sourceNames = (requested == null || requested.isEmpty()) ? work.images : requested;
                GalleryShareBridge.PreparedShare prepared;
                final boolean processImages = ImageProcessing.enabled(this);
                final boolean autoLive = OnlineService.isAutoLiveOnShareEnabled(this);
                if (processImages || autoLive) {
                    String mode = OnlineService.getAutoLiveMotionMode(this);
                    float ratio = OnlineService.getAutoLiveRatio(this);
                    float duration = OnlineService.getAutoLiveDuration(this);
                    boolean skipExisting = OnlineService.isAutoLiveSkipExisting(this);
                    java.io.File cacheRoot = new java.io.File(getCacheDir(), "local_work_live/" + work.id);
                    ArrayList<Uri> liveUris = new ArrayList<>();
                    try {
                        for (String imageName : sourceNames) {
                            if (!work.images.contains(imageName)) continue;
                            java.io.File srcFile = new java.io.File(work.directory, imageName);
                            java.io.File finalFile = srcFile;
                            if (processImages && !imageName.endsWith(".live.jpg")) {
                                finalFile = ImageProcessing.prepare(this, srcFile);
                            }
                            if (autoLive) {
                                java.io.File outFile = new java.io.File(cacheRoot, mode + "_" + finalFile.getName() + ".live.jpg");
                                finalFile = LiveLocalConverter.convertFileToFile(
                                        this, finalFile, outFile, mode, ratio, duration, skipExisting);
                            }
                            liveUris.add(GalleryShareBridge.publish(this, finalFile, finalFile.getName()));
                        }
                    } catch (Exception error) {
                        GalleryShareBridge.deletePublished(this, liveUris);
                        throw error;
                    }
                    GalleryShareBridge.remember(this, liveUris, System.currentTimeMillis());
                    prepared = new GalleryShareBridge.PreparedShare(liveUris,
                            autoLive ? "media_store_local_live" : "media_store_local_processed", "");
                } else {
                    prepared = requested == null || requested.isEmpty()
                            ? GalleryShareBridge.prepare(this, work)
                            : GalleryShareBridge.prepare(this, work, requested);
                }
                runOnUiThread(() -> {
                    try {
                        launchShare(work, prepared, parsed.text, selectedPlatform);
                    } catch (Exception error) {
                        DiagnosticLog.write(this, "share_launch_failed", error.getMessage());
                        Toast.makeText(this, "无法打开分享：" + error.getMessage(), Toast.LENGTH_LONG).show();
                        finish();
                    }
                });
            } catch (Exception error) {
                DiagnosticLog.write(this, "share_prepare_failed", error.getMessage());
                runOnUiThread(() -> {
                    Toast.makeText(this, "图片准备失败：" + error.getMessage(), Toast.LENGTH_LONG).show();
                    finish();
                });
            }
        });
    }

    private void launchShare(WorkLibrary.WorkEntry work, GalleryShareBridge.PreparedShare prepared,
                             String copyText, PlatformCopyParser.Platform selectedPlatform) throws Exception {
        ArrayList<Uri> uris = prepared.uris;
        if (uris.isEmpty()) throw new IllegalStateException("作品中没有图片");

        ClipboardManager clipboard = getSystemService(ClipboardManager.class);
        clipboard.setPrimaryClip(ClipData.newPlainText("作品文案", copyText));
        Toast.makeText(this, "文案复制成功", Toast.LENGTH_SHORT).show();

        Intent send = new Intent(uris.size() == 1 ? Intent.ACTION_SEND : Intent.ACTION_SEND_MULTIPLE);
        send.setType("image/*");
        send.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        if (!copyText.trim().isEmpty()) send.putExtra(Intent.EXTRA_TEXT, copyText);
        if (uris.size() == 1) send.putExtra(Intent.EXTRA_STREAM, uris.get(0));
        else send.putParcelableArrayListExtra(Intent.EXTRA_STREAM, uris);
        ClipData clipData = ClipData.newUri(getContentResolver(), "作品图片", uris.get(0));
        for (int index = 1; index < uris.size(); index++) clipData.addItem(new ClipData.Item(uris.get(index)));
        send.setClipData(clipData);

        // Several OEM clone-space resolvers fail to forward an implicit URI grant.
        // Grant every visible share handler as well; MediaStore remains the primary bridge on Android 10+.
        for (ResolveInfo target : getPackageManager().queryIntentActivities(send, 0)) {
            if (target.activityInfo == null || target.activityInfo.packageName == null) continue;
            for (Uri uri : uris) {
                try {
                    grantUriPermission(target.activityInfo.packageName, uri, Intent.FLAG_GRANT_READ_URI_PERMISSION);
                } catch (SecurityException error) {
                    DiagnosticLog.write(this, "share_explicit_grant_skipped",
                            target.activityInfo.packageName + " " + error.getMessage());
                }
            }
        }

        DiagnosticLog.write(this, "share_sheet_launch", workId + " images=" + uris.size()
                + " strategy=" + prepared.strategy);
        long deleteAfterMs = CleanupSettings.read(this).deleteAfterMs();
        WorkLibrary.WorkEntry updated = library.markPlatformShareAttempt(
                workId, platform, System.currentTimeMillis(), deleteAfterMs);
        DiagnosticLog.write(this, "share_tap_recorded",
                workId + " platform=" + platform + " count=" + updated.shareCount);
        sendBroadcast(new Intent(OnlineService.ACTION_TASK_READY).setPackage(getPackageName()));
        if (!prepared.warning.isEmpty()) Toast.makeText(this, prepared.warning, Toast.LENGTH_LONG).show();
        startService(new Intent(this, OnlineService.class)
                .setAction(OnlineService.ACTION_SHARE_OPENED)
                .putExtra(EXTRA_WORK_ID, workId));
        Intent callback = new Intent(ACTION_TARGET_CHOSEN).setPackage(getPackageName());
        int pendingFlags = PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_ONE_SHOT;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) pendingFlags |= PendingIntent.FLAG_MUTABLE;
        PendingIntent chosenCallback = PendingIntent.getBroadcast(this, REQUEST_SHARE, callback, pendingFlags);
        Intent chooser = Intent.createChooser(send, "选择要发布的平台", chosenCallback.getIntentSender());
        // VIVO and some other OEM clone-space forwarders inspect the outer chooser intent.
        // Carry the same read grant and ClipData there instead of relying on inner-intent forwarding.
        chooser.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        chooser.setClipData(clipData);
        startActivityForResult(chooser, REQUEST_SHARE);
    }

    private static PlatformCopyParser.Platform platformFor(String value) {
        if ("douyin".equalsIgnoreCase(value)) {
            return PlatformCopyParser.Platform.DOUYIN;
        } else if ("xhs2".equalsIgnoreCase(value) || "xhs_2".equalsIgnoreCase(value)) {
            return PlatformCopyParser.Platform.XHS_2;
        } else if ("xhs3".equalsIgnoreCase(value) || "xhs_3".equalsIgnoreCase(value)) {
            return PlatformCopyParser.Platform.XHS_3;
        } else if ("wechat".equalsIgnoreCase(value)) {
            return PlatformCopyParser.Platform.WECHAT;
        } else if ("hr".equalsIgnoreCase(value)) {
            return PlatformCopyParser.Platform.HR;
        } else if ("general".equalsIgnoreCase(value)) {
            return PlatformCopyParser.Platform.GENERAL;
        }
        return PlatformCopyParser.Platform.XHS;
    }

    private LinearLayout preparingView() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setGravity(Gravity.CENTER);
        root.setPadding(48, 48, 48, 48);
        root.setBackgroundColor(ThemePalette.getBgPrimary(ShareActivity.this));
        ProgressBar progress = new ProgressBar(this);
        root.addView(progress);
        TextView label = new TextView(this);
        label.setText("正在准备图片…");
        label.setTextSize(16);
        label.setTextColor(ThemePalette.getTextPrimary(ShareActivity.this));
        label.setGravity(Gravity.CENTER);
        label.setPadding(0, 24, 0, 0);
        root.addView(label);
        return root;
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode != REQUEST_SHARE) return;
        pendingResultCode = resultCode;
        ShareOutcomeDecider.Action action =
                outcomeDecider.onChooserResult(SystemClock.elapsedRealtime());
        if (action == ShareOutcomeDecider.Action.WAIT_FOR_CHOSEN_CALLBACK) {
            setContentView(ScreenInsets.protect(confirmingView()));
            // DSH-193：系统栏（状态栏/导航栏）必须跟着主题走。
            // 之前只有 MainActivity / SettingsActivity 调过 applySystemBarAppearance，
            // 其余界面在深色模式下会出现「内容深色 + 上下两条浅色系统栏」的白边。
            ThemePalette.applySystemBarAppearance(this);
            DiagnosticLog.write(this, "share_waiting_chosen_callback", workId);
            mainHandler.postDelayed(this::finishChosenCallbackWait, CHOSEN_CALLBACK_GRACE_MS);
        } else if (action == ShareOutcomeDecider.Action.WAIT_FOR_DEFERRED_TARGET) {
            beginDeferredTargetWait(resultCode);
        } else if (action == ShareOutcomeDecider.Action.MARK_SHARED) {
            finishShareFlow(resultCode, "target_returned");
        }
    }

    private void finishChosenCallbackWait() {
        if (shareFlowFinished) return;
        if (outcomeDecider.onChosenCallbackTimeout() != ShareOutcomeDecider.Action.CANCEL) return;
        DiagnosticLog.write(this, "share_chooser_cancelled", workId + " callback_timeout");
        finishShareFlow(pendingResultCode, "chooser_cancelled");
    }

    private void beginDeferredTargetWait(int resultCode) {
        waitingForDeferredTarget = true;
        pendingResultCode = resultCode;
        setContentView(ScreenInsets.protect(waitingView()));
        DiagnosticLog.write(this, "share_target_returned_early", workId);
        mainHandler.postDelayed(this::finishDeferredWait, DEFERRED_TARGET_WAIT_MS);
    }

    @Override
    protected void onPause() {
        super.onPause();
        if (!waitingForDeferredTarget || shareFlowFinished) return;
        // Some OEM clone apps return from their lightweight router, then open the real editor shortly after.
        // A second pause during this window is the reliable signal that the editor actually took over.
        mainHandler.postDelayed(() -> {
            if (waitingForDeferredTarget && !shareFlowFinished && !hasWindowFocus()) {
                finishShareFlow(pendingResultCode, "deferred_target_opened");
            }
        }, 250L);
    }

    private void finishDeferredWait() {
        if (!waitingForDeferredTarget || shareFlowFinished) return;
        waitingForDeferredTarget = false;
        DiagnosticLog.write(this, "share_target_open_failed", workId + " clone_cold_start");
        Toast.makeText(this, "目标应用启动较慢；本次点击已记录，可稍后重试", Toast.LENGTH_LONG).show();
        finishShareFlow(pendingResultCode, "target_open_failed");
    }

    private void finishShareFlow(int resultCode, String outcome) {
        if (shareFlowFinished) return;
        shareFlowFinished = true;
        waitingForDeferredTarget = false;
        mainHandler.removeCallbacksAndMessages(null);
        DiagnosticLog.write(this, "share_flow_finished", workId + " result=" + resultCode
                + " outcome=" + outcome);
        startService(new Intent(this, OnlineService.class)
                .setAction(OnlineService.ACTION_SHARE_FINISHED)
                .putExtra(EXTRA_WORK_ID, workId));
        sendBroadcast(new Intent(OnlineService.ACTION_TASK_READY).setPackage(getPackageName()));
        finish();
    }

    private LinearLayout waitingView() {
        LinearLayout root = preparingView();
        TextView label = (TextView) root.getChildAt(1);
        label.setText("正在等待分身打开…");
        return root;
    }

    private LinearLayout confirmingView() {
        LinearLayout root = preparingView();
        TextView label = (TextView) root.getChildAt(1);
        label.setText("正在确认分享…");
        return root;
    }

    @Override
    protected void onDestroy() {
        mainHandler.removeCallbacksAndMessages(null);
        if (chosenReceiverRegistered) {
            try {
                unregisterReceiver(chosenReceiver);
            } catch (IllegalArgumentException ignored) {
            }
            chosenReceiverRegistered = false;
        }
        worker.shutdownNow();
        super.onDestroy();
    }
}
