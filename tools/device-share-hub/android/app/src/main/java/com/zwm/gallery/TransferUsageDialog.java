package com.zwm.gallery;

import android.app.Activity;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.text.DateFormat;
import java.util.Date;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;

public final class TransferUsageDialog extends SettingsScreen {
    TransferUsageDialog(Activity owner) { super(owner); }
    private static final long TIMEOUT_MS = 9_000;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final ExecutorService worker = Executors.newFixedThreadPool(2);
    private Future<?> pcTask;
    private Future<?> cloudTask;
    private TextView pcStatus, cloudStatus, access, updated;
    private TextView teamTraffic, cloudTraffic, stored, storageAllowance, estimated;
    private TextView writes, reads, quotaWarning;
    private ProgressBar writeProgress, readProgress;
    private LinearLayout devices;
    private Button refresh;
    private Button localTab, teamTab, todayTab, monthTab;
    private LinearLayout periodControls;
    private boolean showTeam, showMonth;
    private int localStart, localEnd, teamStart, teamEnd;
    private TextView received, lan, usb, peer, relay;

    private boolean waitPc, waitCloud;
    private int sequence;
    private JSONObject computerUsage, directUsage;
    private JSONArray computerDevices, directDevices;
    private boolean hasSnapshot;

    @Override protected String title() { return "传输用量"; }
    @Override protected boolean fullPage() { return true; }

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        LinearLayout scope = tabs();
        localTab = addTab(scope, "本机", () -> { showTeam = false; updateTabs(); });
        teamTab = addTab(scope, "全部设备", () -> { showTeam = true; updateTabs(); });
        periodControls = tabs();
        todayTab = addTab(periodControls, "今日", () -> { showMonth = false; updateTabs(); });
        monthTab = addTab(periodControls, "本月", () -> { showMonth = true; updateTabs(); });
        localStart = content.getChildCount();
        LinearLayout history = section("本机接收记录");
        received = metric(history, "接收总量", "未知");
        lan = metric(history, "同一网络", "未知");
        usb = metric(history, "数据线", "未知");
        peer = metric(history, "设备直连", "未知");
        relay = metric(history, "云端转发", "未知");
        localEnd = content.getChildCount();

        teamStart = content.getChildCount();
        LinearLayout team = section("团队云端");
        teamTraffic = metric(team, "本月统计总量", "未知");
        cloudTraffic = metric(team, "本月经云端转发", "未知");
        stored = metric(team, "云端当前暂存", "未知");
        storageAllowance = metric(team, "免费存储额度", "未知");
        note(team, "存储按存放量和时长计费。当前暂存是这一刻的存量。");
        writes = metric(team, "本月写入等操作", "未知");
        writeProgress = quotaProgress(team);
        reads = metric(team, "本月读取等操作", "未知");
        readProgress = quotaProgress(team);
        quotaWarning = note(team, "至少一项用量达到免费额度的 80%。");
        quotaWarning.setVisibility(android.view.View.GONE);
        estimated = metric(team, "本月预估额外费用", "未知");
        note(team, "云端下载不按流量收费。费用估算仅覆盖本应用的云端存储与操作，实际以账单为准。");
        devices = section("各设备用量");
        setDeviceUsage(null);
        teamEnd = content.getChildCount();
        LinearLayout status = section("当前状态");
        access = metric(status, "云端授权配置", "未知");
        pcStatus = metric(status, "电脑统计服务", "待刷新");
        cloudStatus = metric(status, "手机访问云端", "待刷新");
        updated = metric(status, "云端数据更新时间", "尚无成功记录");
        updateTabs();
        refresh = action("刷新", this::refresh);
        refresh();
    }

    private LinearLayout tabs() {
        LinearLayout row = new LinearLayout(getContext());
        row.setPadding(0, dp(4), 0, dp(4));
        content.addView(row);
        return row;
    }

    private Button addTab(LinearLayout row, String name, Runnable onSelect) {
        Button tab = button(name, onSelect);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(0, -2, 1);
        params.setMargins(dp(3), 0, dp(3), 0);
        row.addView(tab, params);
        return tab;
    }

    private void styleTab(Button tab, boolean selected) {
        tab.setSelected(selected);
        tab.setTextColor(selected ? ThemePalette.getPillSelectedText(getContext()) : ThemePalette.getTextPrimary(getContext()));
        tab.setBackground(ThemePalette.round(selected ? ThemePalette.getPillSelectedBg(getContext()) :
                ThemePalette.getPillBg(getContext()), 22, getContext().getResources().getDisplayMetrics().density));
    }

    private void updateTabs() {
        styleTab(localTab, !showTeam);
        styleTab(teamTab, showTeam);
        styleTab(todayTab, !showMonth);
        styleTab(monthTab, showMonth);
        periodControls.setVisibility(showTeam ? android.view.View.GONE : android.view.View.VISIBLE);
        for (int i = localStart; i < localEnd; i++) {
            content.getChildAt(i).setVisibility(showTeam ? android.view.View.GONE : android.view.View.VISIBLE);
        }
        for (int i = teamStart; i < teamEnd; i++) {
            content.getChildAt(i).setVisibility(showTeam ? android.view.View.VISIBLE : android.view.View.GONE);
        }
        JSONObject data = TransferStatsStore.localSnapshot(getContext()).optJSONObject(showMonth ? "month" : "today");
        received.setText(bytes(data, "totalBytes"));
        lan.setText(bytes(data, "lanBytes"));
        usb.setText(bytes(data, "usbBytes"));
        peer.setText(bytes(data, "p2pBytes"));
        relay.setText(bytes(data, "r2Bytes"));
    }

    private TextView metric(LinearLayout panel, String caption, String value) {
        LinearLayout row = new LinearLayout(getContext());
        row.setGravity(android.view.Gravity.CENTER_VERTICAL);
        row.setPadding(0, dp(8), 0, dp(8));
        TextView key = label(caption, 13, false);
        secondary(key);
        row.addView(key, new LinearLayout.LayoutParams(0, -2, 1));
        TextView display = label(value, 16, true);
        display.setGravity(android.view.Gravity.END);
        display.setPadding(dp(8), 0, 0, 0);
        row.addView(display, new LinearLayout.LayoutParams(0, -2, 1.25f));
        panel.addView(row);
        return display;
    }

    private TextView note(LinearLayout panel, String message) {
        TextView text = label(message, 13, false);
        secondary(text);
        text.setPadding(0, dp(4), 0, dp(8));
        panel.addView(text);
        return text;
    }

    private ProgressBar quotaProgress(LinearLayout panel) {
        ProgressBar progress = new ProgressBar(getContext(), null, android.R.attr.progressBarStyleHorizontal);
        progress.setMax(1000);
        progress.setVisibility(android.view.View.GONE);
        panel.addView(progress, new LinearLayout.LayoutParams(-1, dp(6)));
        return progress;
    }

    private void refresh() {
        int run = ++sequence;
        handler.removeCallbacksAndMessages(null);
        computerUsage = null;
        directUsage = null;
        computerDevices = null;
        directDevices = null;
        boolean configured = RemoteRelayProfile.isEnrolled(getContext());
        access.setText(configured ? "已配置，待验证" : "本机尚未配置");
        pcStatus.setText("正在刷新…");
        cloudStatus.setText(configured ? "正在刷新…" : "未检查");
        waitPc = true;
        waitCloud = configured;
        refresh.setEnabled(false);
        pcTask = worker.submit(() -> {
            JSONObject result = OnlineGalleryClient.getInstance(getContext()).fetchPcTransferStatsSync();
            handler.post(() -> {
                if (run != sequence || !waitPc || !isShowing()) return;
                waitPc = false;
                pcStatus.setText(result != null ? "已取得电脑统计" : "未取得数据，请重试");
                if (result != null) {
                    computerDevices = result.optJSONArray("devices");
                    computerUsage = cloudPayload(result.optJSONObject("cloud"));
                    updateSnapshot();
                }
                endRefresh();
            });
        });
        if (configured) {
            cloudTask = worker.submit(() -> {
                JSONObject response = null;
                int failureCode = 0;
                try {
                    response = RemoteRelayClient.fetchStats(RemoteRelayClient.ensureSession(getContext()));
                } catch (RemoteRelayClient.HttpStatusException error) {
                    failureCode = error.statusCode;
                } catch (Exception ignored) {}
                JSONObject result = response;
                boolean denied = failureCode == 401 || failureCode == 403;
                handler.post(() -> {
                    if (run != sequence || !waitCloud || !isShowing()) return;
                    waitCloud = false;
                    if (denied) access.setText("云端未接受当前授权");
                    cloudStatus.setText(denied ? "已收到云端回应，访问被拒绝"
                            : result == null ? "刷新失败，请重试" : "已连接并取得统计");
                    if (result != null) {
                        access.setText("已验证可访问");
                        directUsage = cloudPayload(result);
                        if (directUsage == null) cloudStatus.setText("已连接，统计暂不可用");
                        directDevices = directUsage == null ? null : directUsage.optJSONArray("devices");
                        updateSnapshot();
                    }
                    endRefresh();
                });
            });
        }
        handler.postDelayed(() -> {
            if (run != sequence || !isShowing()) return;
            if (waitPc) {
                pcTask.cancel(true);
                pcStatus.setText("刷新超时，请重试");
            }
            if (waitCloud) {
                cloudTask.cancel(true);
                cloudStatus.setText("刷新超时，请重试");
            }
            waitPc = false;
            waitCloud = false;
            endRefresh();
        }, TIMEOUT_MS);
    }

    private void endRefresh() {
        if (!waitPc && !waitCloud) {
            handler.removeCallbacksAndMessages(null);
            if (directUsage == null && computerUsage == null && hasSnapshot) {
                updated.setText("刷新失败，保留上次用量记录");
            }
            refresh.setEnabled(true);
        }
    }

    static JSONObject cloudPayload(JSONObject response) {
        if (response == null) return null;
        JSONObject nested = response.optJSONObject("stats");
        JSONObject data = nested == null ? response : nested;
        return data.optJSONObject("month") != null || data.optJSONObject("r2") != null ? data : null;
    }

    private void updateSnapshot() {
        if (directUsage != null) showCloud(directUsage, false);
        else if (computerUsage != null) showCloud(computerUsage, true);
        JSONArray preferred = computerDevices != null && computerDevices.length() > 0
                ? computerDevices : directDevices != null ? directDevices : computerDevices;
        if (preferred != null) setDeviceUsage(preferred);
    }

    private void showCloud(JSONObject snapshot, boolean fromComputer) {
        hasSnapshot = true;
        String time = DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT).format(new Date());
        updated.setText(fromComputer ? time + " · 读取电脑快照，云端采集时间未知" : time + " · 手机直接刷新");
        JSONObject month = snapshot.optJSONObject("month");
        JSONObject storage = snapshot.optJSONObject("r2");
        JSONObject quotas = storage == null ? null : storage.optJSONObject("quotas");
        teamTraffic.setText(bytes(month, "bytes"));
        cloudTraffic.setText(bytes(month, "r2Bytes"));
        stored.setText(bytes(storage, "activeBytes"));
        Number storageLimit = count(quotas, "storageLimitBytes");
        storageAllowance.setText(storageLimit == null ? "未知"
                : TransferStatsStore.fmtBytes(storageLimit.longValue()) + "·月");
        quota(writes, writeProgress, count(month, "classAOpsEst"), count(quotas, "classALimit"));
        quota(reads, readProgress, count(month, "classBOpsEst"), count(quotas, "classBLimit"));
        quotaWarning.setVisibility(storage != null && storage.optBoolean("quotaAlert80")
                ? android.view.View.VISIBLE : android.view.View.GONE);
        Number cost = number(storage, "estimatedCostUsd");
        estimated.setText(cost != null ? String.format(Locale.US, "$%.4f 美元（估算）", cost.doubleValue()) : "未知");
    }

    private void quota(TextView row, ProgressBar progress, Number used, Number limit) {
        String usedText = used == null ? "未知" : String.format(Locale.getDefault(), "%,d 次（估算）", used.longValue());
        boolean bounded = limit != null && limit.longValue() > 0;
        row.setText(bounded ? usedText + " / " + String.format(Locale.getDefault(), "%,d 次", limit.longValue()) : usedText);
        progress.setVisibility(used != null && bounded ? android.view.View.VISIBLE : android.view.View.GONE);
        if (used != null && bounded) {
            progress.setProgress((int) Math.min(1000.0, 1000.0 * used.longValue() / limit.longValue()));
        }
    }

    private void setDeviceUsage(JSONArray entries) {
        devices.removeAllViews();
        for (int i = 0; entries != null && i < entries.length(); i++) {
            JSONObject row = entries.optJSONObject(i);
            if (row == null) continue;
            String name = row.optString("deviceName", "").trim();
            String id = row.optString("deviceId", "").trim();
            metric(devices, name.isEmpty() || name.equals(id) ? "设备 " + (i + 1) : name, "今日 " + bytes(row, "todayBytes")
                    + " · 本月 " + bytes(row, "monthBytes"));
        }
        if (devices.getChildCount() == 0) {
            TextView noData = label(entries == null ? "未知" : "暂无设备记录", 15, false);
            secondary(noData);
            devices.addView(noData);
        }
    }

    private static Number number(JSONObject data, String key) {
        Object value = data == null ? null : data.opt(key);
        if (!(value instanceof Number)) return null;
        double n = ((Number) value).doubleValue();
        return Double.isFinite(n) && n >= 0 ? (Number) value : null;
    }

    static Number count(JSONObject data, String key) {
        Number value = number(data, key);
        if (value instanceof Integer || value instanceof Long) return value;
        if (value == null) return null;
        double n = value.doubleValue();
        return n == Math.rint(n) && n < 0x1p63 ? value : null;
    }

    private static String bytes(JSONObject data, String key) {
        Number value = count(data, key);
        return value == null ? "未知" : TransferStatsStore.fmtBytes(value.longValue());
    }

    @Override protected void onStop() {
        ++sequence;
        handler.removeCallbacksAndMessages(null);
        worker.shutdownNow();
        super.onStop();
    }
}
