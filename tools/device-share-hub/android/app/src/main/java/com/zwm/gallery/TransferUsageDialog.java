package com.zwm.gallery;

import android.app.Activity;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.widget.Button;
import android.widget.LinearLayout;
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
    private TextView teamTraffic, stored, requests, estimated;
    private LinearLayout devices;
    private Button refresh;
    private boolean waitPc, waitCloud;
    private int sequence;
    private JSONObject latestCloud;
    private boolean computerSnapshot;

    @Override protected String title() { return "传输用量"; }

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        JSONObject local = TransferStatsStore.localSnapshot(getContext());
        JSONObject today = local.optJSONObject("today");
        JSONObject month = local.optJSONObject("month");
        LinearLayout history = section("本机接收记录");
        metric(history, "今日已接收", bytes(today, "totalBytes"));
        metric(history, "今日同一网络", bytes(today, "lanBytes"));
        metric(history, "今日经云端接收", bytes(today, "r2Bytes"));
        metric(history, "本月已接收", bytes(month, "totalBytes"));
        TextView historyNote = label("本机历史记录会保留，当前连接状态见下方。", 13, false);
        secondary(historyNote);
        history.addView(historyNote);

        LinearLayout status = section("当前状态");
        access = metric(status, "云端授权配置", "未知");
        pcStatus = metric(status, "电脑统计服务", "待刷新");
        cloudStatus = metric(status, "手机访问云端", "待刷新");
        updated = metric(status, "云端数据更新时间", "尚无成功记录");
        LinearLayout team = section("团队云端");
        teamTraffic = metric(team, "本月总传输", "未知");
        stored = metric(team, "当前存储", "未知");
        requests = metric(team, "本月请求次数", "未知");
        estimated = metric(team, "预计费用", "未知");
        devices = section("各设备用量");
        setDeviceUsage(null);
        refresh = action("刷新", this::refresh);
        refresh();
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

    private void refresh() {
        int run = ++sequence;
        handler.removeCallbacksAndMessages(null);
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
                if (result != null && result.optJSONArray("devices") != null) {
                    setDeviceUsage(result.optJSONArray("devices"));
                }
                if (result != null && (latestCloud == null || computerSnapshot)) {
                    JSONObject snapshot = result.optJSONObject("cloud");
                    if (snapshot != null && (snapshot.has("month") || snapshot.has("r2"))) {
                        showCloud(snapshot, true);
                    }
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
                        showCloud(result, false);
                        if (devices.getChildCount() <= 1 && result.optJSONArray("devices") != null) {
                            setDeviceUsage(result.optJSONArray("devices"));
                        }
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
            refresh.setEnabled(true);
        }, TIMEOUT_MS);
    }

    private void endRefresh() {
        if (!waitPc && !waitCloud) {
            handler.removeCallbacksAndMessages(null);
            refresh.setEnabled(true);
        }
    }

    private void showCloud(JSONObject snapshot, boolean fromComputer) {
        latestCloud = snapshot;
        computerSnapshot = fromComputer;
        String time = DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT).format(new Date());
        updated.setText(fromComputer ? time + " · 读取电脑转存，云端采集时间未知" : time + " · 手机直接刷新");
        JSONObject month = snapshot.optJSONObject("month");
        JSONObject storage = snapshot.optJSONObject("r2");
        teamTraffic.setText(bytes(month, "bytes"));
        stored.setText(bytes(storage, "activeBytes"));
        Number a = number(month, "classAOpsEst");
        Number b = number(month, "classBOpsEst");
        requests.setText(a != null && b != null ? String.format(Locale.getDefault(), "%,d 次（估算）",
                a.longValue() + b.longValue()) : "未知");
        Number cost = number(storage, "estimatedCostUsd");
        estimated.setText(cost != null ? String.format(Locale.US, "$%.2f USD（估算）", cost.doubleValue()) : "未知");
    }

    private void setDeviceUsage(JSONArray entries) {
        devices.removeAllViews();
        for (int i = 0; entries != null && i < entries.length(); i++) {
            JSONObject row = entries.optJSONObject(i);
            if (row == null) continue;
            String name = row.optString("deviceName", "").trim();
            metric(devices, name.isEmpty() ? "设备 " + (i + 1) : name, "今日 " + bytes(row, "todayBytes")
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
        return value instanceof Number && ((Number) value).doubleValue() >= 0 ? (Number) value : null;
    }

    private static String bytes(JSONObject data, String key) {
        Number value = number(data, key);
        return value == null ? "未知" : TransferStatsStore.fmtBytes(value.longValue());
    }

    @Override protected void onStop() {
        ++sequence;
        handler.removeCallbacksAndMessages(null);
        worker.shutdownNow();
        super.onStop();
    }
}
