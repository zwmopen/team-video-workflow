package com.zwm.gallery;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.GridLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.text.DateFormat;
import java.util.Calendar;
import java.util.Date;
import java.util.Locale;
import java.util.TimeZone;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;

/**
 * V19 P16/P17/P18 传输用量页：
 * - 单月切换条 (< YYYY 年 M 月 >)，点中间开 4x3 月份网格 + 年份切换
 * - 本月总量 + 2x2 分通道卡片（USB / 局域网 / P2P / R2 云端）
 * - 可点击 Cloudflare R2 摘要卡（3 条免费额度条：存储/A类/B类，80%橙/#D49A44、100%红）直达 CloudflareR2DetailActivity
 * - 各设备用量 + 可折叠「连接与统计状态」
 */
public final class TransferUsageDialog extends SettingsScreen {
    private final Activity ownerActivity;
    TransferUsageDialog(Activity owner) { super(owner); this.ownerActivity = owner; }

    private static final long TIMEOUT_MS = 9_000;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final ExecutorService worker = Executors.newFixedThreadPool(2);
    private Future<?> pcTask;
    private Future<?> cloudTask;
    private TextView monthLabelBtn, prevMonthBtn, nextMonthBtn;
    private TextView localTotalText, usbTileText, lanTileText, p2pTileText, r2TileText;
    private TextView teamTraffic, stored, requests, estimated;
    private ProgressBar storageBar, classABar, classBBar;
    private TextView storagePct, classAPct, classBPct;
    private TextView pcStatus, cloudStatus, access, updated;
    private LinearLayout statusBody, devices;
    private boolean statusExpanded = false;
    private Button refresh;
    private boolean waitPc, waitCloud;
    private int sequence;
    private JSONObject latestCloud;
    private boolean computerSnapshot;

    private int selectedYear;
    private int selectedMonth; // 1..12
    private int currentYear;
    private int currentMonth;

    @Override protected String title() { return "传输用量"; }

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        Calendar now = Calendar.getInstance(TimeZone.getTimeZone("UTC"));
        currentYear = now.get(Calendar.YEAR);
        currentMonth = now.get(Calendar.MONTH) + 1;
        selectedYear = currentYear;
        selectedMonth = currentMonth;

        // 单月切换条 (< YYYY 年 M 月 >)
        LinearLayout monthBar = new LinearLayout(getContext());
        monthBar.setOrientation(LinearLayout.HORIZONTAL);
        monthBar.setGravity(Gravity.CENTER_VERTICAL);
        monthBar.setPadding(dp(8), dp(6), dp(8), dp(10));
        prevMonthBtn = navArrow("‹", () -> stepMonth(-1));
        monthLabelBtn = label("", 15, true);
        monthLabelBtn.setGravity(Gravity.CENTER);
        monthLabelBtn.setPadding(dp(12), dp(8), dp(12), dp(8));
        monthLabelBtn.setClickable(true);
        monthLabelBtn.setOnClickListener(v -> showMonthGridPicker());
        nextMonthBtn = navArrow("›", () -> stepMonth(1));
        monthBar.addView(prevMonthBtn, new LinearLayout.LayoutParams(dp(44), dp(40)));
        monthBar.addView(monthLabelBtn, new LinearLayout.LayoutParams(0, -2, 1));
        monthBar.addView(nextMonthBtn, new LinearLayout.LayoutParams(dp(44), dp(40)));
        content.addView(monthBar);

        // 本机月度统计 + 2x2 分通道网格
        LinearLayout localSection = section("本机按月统计");
        localTotalText = metric(localSection, "本机本月累计", "—");
        GridLayout grid = new GridLayout(getContext());
        grid.setColumnCount(2);
        grid.setRowCount(2);
        usbTileText = addChannelTile(grid, "USB");
        lanTileText = addChannelTile(grid, "局域网");
        p2pTileText = addChannelTile(grid, "P2P");
        r2TileText = addChannelTile(grid, "R2 云端");
        LinearLayout.LayoutParams glp = new LinearLayout.LayoutParams(-1, -2);
        glp.setMargins(0, dp(6), 0, dp(2));
        localSection.addView(grid, glp);

        // Cloudflare R2 摘要卡（点击直达详情）
        LinearLayout team = section("Cloudflare R2（点击查看详情与规则）");
        teamTraffic = metric(team, "本月总传输", "未知");
        stored = metric(team, "当前存储", "未知");
        requests = metric(team, "本月请求次数", "未知");
        estimated = metric(team, "预计超额费用", "未知");
        storageBar = quotaBarRow(team, "标准存储 10 GB-month", v -> storagePct = v);
        classABar = quotaBarRow(team, "A 类操作 1,000,000 次", v -> classAPct = v);
        classBBar = quotaBarRow(team, "B 类操作 10,000,000 次", v -> classBPct = v);
        team.setClickable(true);
        team.setOnClickListener(v -> {
            dismiss();
            ownerActivity.startActivity(new Intent(ownerActivity, CloudflareR2DetailActivity.class));
        });

        devices = section("各设备用量");
        setDeviceUsage(null);

        // 可折叠连接与统计状态
        LinearLayout statusWrap = section("连接与统计状态");
        TextView toggle = label("点击展开连接与同步状态 ▾", 13, false);
        secondary(toggle);
        toggle.setPadding(0, dp(4), 0, dp(6));
        statusWrap.addView(toggle);
        statusBody = new LinearLayout(getContext());
        statusBody.setOrientation(LinearLayout.VERTICAL);
        statusBody.setVisibility(View.GONE);
        access = metric(statusBody, "云端授权配置", "未知");
        pcStatus = metric(statusBody, "电脑统计服务", "待刷新");
        cloudStatus = metric(statusBody, "手机访问云端", "待刷新");
        updated = metric(statusBody, "云端数据更新时间", "尚无成功记录");
        statusWrap.addView(statusBody);
        toggle.setOnClickListener(v -> {
            statusExpanded = !statusExpanded;
            statusBody.setVisibility(statusExpanded ? View.VISIBLE : View.GONE);
            toggle.setText(statusExpanded ? "收起连接与同步状态 ▴" : "点击展开连接与同步状态 ▾");
        });

        refresh = action("刷新", this::refresh);
        renderSelectedMonth();
        refresh();
    }

    private TextView navArrow(String sym, Runnable click) {
        TextView b = label(sym, 20, true);
        b.setGravity(Gravity.CENTER);
        b.setClickable(true);
        b.setOnClickListener(v -> click.run());
        return b;
    }

    private void stepMonth(int delta) {
        int total = selectedYear * 12 + (selectedMonth - 1) + delta;
        int curTotal = currentYear * 12 + (currentMonth - 1);
        if (total > curTotal) return;
        selectedYear = total / 12;
        selectedMonth = (total % 12) + 1;
        renderSelectedMonth();
    }

    private void showMonthGridPicker() {
        final int[] pickYear = { selectedYear };
        LinearLayout root = new LinearLayout(getContext());
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(16), dp(12), dp(16), dp(8));

        LinearLayout yBar = new LinearLayout(getContext());
        yBar.setOrientation(LinearLayout.HORIZONTAL);
        yBar.setGravity(Gravity.CENTER_VERTICAL);
        TextView yPrev = label("‹", 20, true);
        TextView yTitle = label(pickYear[0] + " 年", 16, true);
        yTitle.setGravity(Gravity.CENTER);
        TextView yNext = label("›", 20, true);
        yBar.addView(yPrev, new LinearLayout.LayoutParams(dp(44), dp(40)));
        yBar.addView(yTitle, new LinearLayout.LayoutParams(0, -2, 1));
        yBar.addView(yNext, new LinearLayout.LayoutParams(dp(44), dp(40)));
        root.addView(yBar);

        GridLayout grid = new GridLayout(getContext());
        grid.setColumnCount(3);
        grid.setRowCount(4);
        root.addView(grid);

        AlertDialog dialog = new AlertDialog.Builder(ownerActivity, ThemePalette.dialogThemeRes(ownerActivity))
                .setTitle("选择月份")
                .setView(root)
                .setNegativeButton("取消", null)
                .create();

        Runnable rebuildGrid = () -> {
            yTitle.setText(pickYear[0] + " 年");
            yNext.setAlpha(pickYear[0] >= currentYear ? 0.35f : 1f);
            grid.removeAllViews();
            for (int m = 1; m <= 12; m++) {
                final int fm = m;
                boolean disabled = pickYear[0] > currentYear || (pickYear[0] == currentYear && m > currentMonth);
                TextView cell = label(m + "月", 14, m == selectedMonth && pickYear[0] == selectedYear);
                cell.setGravity(Gravity.CENTER);
                cell.setPadding(dp(8), dp(10), dp(8), dp(10));
                if (disabled) cell.setAlpha(0.35f);
                if (m == selectedMonth && pickYear[0] == selectedYear) {
                    cell.setTextColor(ThemePalette.getBrandPrimary());
                }
                cell.setOnClickListener(v -> {
                    if (disabled) return;
                    selectedYear = pickYear[0];
                    selectedMonth = fm;
                    renderSelectedMonth();
                    dialog.dismiss();
                });
                GridLayout.LayoutParams lp = new GridLayout.LayoutParams();
                lp.width = 0;
                lp.columnSpec = GridLayout.spec(GridLayout.UNDEFINED, 1f);
                grid.addView(cell, lp);
            }
        };
        yPrev.setOnClickListener(v -> { pickYear[0]--; rebuildGrid.run(); });
        yNext.setOnClickListener(v -> { if (pickYear[0] < currentYear) { pickYear[0]++; rebuildGrid.run(); } });
        rebuildGrid.run();
        dialog.show();
    }

    private void renderSelectedMonth() {
        String period = String.format(Locale.US, "%04d-%02d", selectedYear, selectedMonth);
        monthLabelBtn.setText(String.format(Locale.US, "%d 年 %d 月 ▾", selectedYear, selectedMonth));
        boolean atCurrent = selectedYear == currentYear && selectedMonth == currentMonth;
        nextMonthBtn.setAlpha(atCurrent ? 0.35f : 1f);
        nextMonthBtn.setEnabled(!atCurrent);

        JSONObject snap = TransferStatsStore.localMonthSnapshot(getContext(), period);
        JSONObject m = snap.optJSONObject("month");
        localTotalText.setText(bytesOrDash(m, "totalBytes"));
        usbTileText.setText(bytesOrDash(m, "usbBytes"));
        lanTileText.setText(bytesOrDash(m, "lanBytes"));
        p2pTileText.setText(bytesOrDash(m, "p2pBytes"));
        r2TileText.setText(bytesOrDash(m, "r2Bytes"));
    }

    private TextView addChannelTile(GridLayout grid, String caption) {
        LinearLayout tile = new LinearLayout(getContext());
        tile.setOrientation(LinearLayout.VERTICAL);
        tile.setPadding(dp(10), dp(8), dp(10), dp(8));
        GradientDrawable d = new GradientDrawable();
        d.setColor(ThemePalette.getBgPrimary(getContext()));
        d.setCornerRadius(dp(10));
        tile.setBackground(d);
        TextView k = label(caption, 12, false);
        secondary(k);
        TextView v = label("—", 14, true);
        tile.addView(k);
        tile.addView(v);
        GridLayout.LayoutParams lp = new GridLayout.LayoutParams();
        lp.width = 0;
        lp.columnSpec = GridLayout.spec(GridLayout.UNDEFINED, 1f);
        lp.setMargins(dp(3), dp(3), dp(3), dp(3));
        grid.addView(tile, lp);
        return v;
    }

    private ProgressBar quotaBarRow(LinearLayout panel, String caption, java.util.function.Consumer<TextView> holder) {
        LinearLayout wrap = new LinearLayout(getContext());
        wrap.setOrientation(LinearLayout.VERTICAL);
        wrap.setPadding(0, dp(6), 0, dp(6));
        LinearLayout top = new LinearLayout(getContext());
        TextView k = label(caption, 12, false);
        secondary(k);
        top.addView(k, new LinearLayout.LayoutParams(0, -2, 1));
        TextView v = label("—", 12, true);
        holder.accept(v);
        top.addView(v);
        wrap.addView(top);
        ProgressBar bar = new ProgressBar(getContext(), null, android.R.attr.progressBarStyleHorizontal);
        bar.setMax(100);
        wrap.addView(bar, new LinearLayout.LayoutParams(-1, dp(7)));
        panel.addView(wrap);
        return bar;
    }

    private TextView metric(LinearLayout panel, String caption, String value) {
        LinearLayout row = new LinearLayout(getContext());
        row.setGravity(android.view.Gravity.CENTER_VERTICAL);
        row.setPadding(0, dp(7), 0, dp(7));
        TextView key = label(caption, 13, false);
        secondary(key);
        row.addView(key, new LinearLayout.LayoutParams(0, -2, 1));
        TextView display = label(value, 15, true);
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
            if (waitPc) { pcTask.cancel(true); pcStatus.setText("刷新超时，请重试"); }
            if (waitCloud) { cloudTask.cancel(true); cloudStatus.setText("刷新超时，请重试"); }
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

        JSONObject quotas = storage != null ? storage.optJSONObject("quotas") : null;
        applyQuotaBar(storageBar, storagePct, number(quotas, "storageUsageRatio"));
        applyQuotaBar(classABar, classAPct, number(quotas, "classAUsageRatio"));
        applyQuotaBar(classBBar, classBPct, number(quotas, "classBUsageRatio"));
    }

    private void applyQuotaBar(ProgressBar bar, TextView label, Number ratioNum) {
        if (bar == null || label == null) return;
        if (ratioNum == null) {
            bar.setProgress(0);
            label.setText("未知");
            return;
        }
        double r = ratioNum.doubleValue();
        bar.setProgress((int) Math.min(100, Math.round(r * 100.0)));
        int color = r >= 1.0 ? 0xFFB45D5D : (r >= 0.8 ? 0xFFD49A44 : ThemePalette.getBrandPrimary());
        bar.setProgressTintList(android.content.res.ColorStateList.valueOf(color));
        label.setText(String.format(Locale.US, "%.1f%%", r * 100.0));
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

    private static String bytesOrDash(JSONObject data, String key) {
        Number value = number(data, key);
        return value == null ? "—" : TransferStatsStore.fmtBytes(value.longValue());
    }

    @Override protected void onStop() {
        ++sequence;
        handler.removeCallbacksAndMessages(null);
        worker.shutdownNow();
        super.onStop();
    }
}
