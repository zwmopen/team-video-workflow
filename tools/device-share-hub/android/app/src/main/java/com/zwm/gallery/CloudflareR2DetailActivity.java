package com.zwm.gallery;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Typeface;
import android.graphics.drawable.BitmapDrawable;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONObject;

import java.util.Locale;

/**
 * V19 P18 Cloudflare R2 详情页：
 * - 与「连接方式」页双向同步 R2 云端开关
 * - 固定启用「免费额度自动保护（80% 自动关闭）」
 * - 本月用量与官方 Standard 免费额度 3 条进度条 + 超额估算 + 前往 Cloudflare 控制台
 */
public final class CloudflareR2DetailActivity extends Activity {
    private ConnectionModeActivity.CapsuleSwitch r2Switch;
    private TextView statusValue;
    private TextView periodValue;
    private TextView trafficValue;
    private TextView storageValue;
    private TextView classAValue;
    private TextView classBValue;
    private TextView feeValue;
    private ProgressBar storageBar;
    private ProgressBar classABar;
    private ProgressBar classBBar;
    private LinearLayout authDetails;
    private boolean authExpanded = false;
    private TextView authSummary;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        RemoteRelayProfile.ensureV19DefaultsMigrated(this);
        ThemePalette.applySystemBarAppearance(this);
        setContentView(ScreenInsets.protect(buildUi()));
    }

    @Override
    protected void onResume() {
        super.onResume();
        refreshFromCloud();
    }

    private LinearLayout buildUi() {
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setBackgroundColor(ThemePalette.getBgPrimary(this));
        page.addView(buildTopBar());

        SpringScrollView scroll = new SpringScrollView(this);
        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(16), dp(8), dp(16), dp(36));

        // 1) 主开关与保护规则
        LinearLayout mainCard = groupCard();
        LinearLayout swRow = new LinearLayout(this);
        swRow.setOrientation(LinearLayout.HORIZONTAL);
        swRow.setGravity(Gravity.CENTER_VERTICAL);
        swRow.setPadding(dp(14), dp(12), dp(14), dp(12));
        LinearLayout swCopy = new LinearLayout(this);
        swCopy.setOrientation(LinearLayout.VERTICAL);
        TextView swTitle = new TextView(this);
        swTitle.setText("R2 云端传送");
        swTitle.setTextSize(15);
        swTitle.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        swTitle.setTextColor(ThemePalette.getTextPrimary(this));
        TextView swSub = new TextView(this);
        swSub.setText("默认关闭；与「连接方式 → R2 云端」共用同一开关");
        swSub.setTextSize(12);
        swSub.setTextColor(ThemePalette.getTextSecondary(this));
        swCopy.addView(swTitle);
        swCopy.addView(swSub);
        swRow.addView(swCopy, new LinearLayout.LayoutParams(0, -2, 1));

        r2Switch = new ConnectionModeActivity.CapsuleSwitch(this);
        r2Switch.setChecked(RemoteRelayProfile.isChannelEnabled(this, RemoteRelayProfile.Channel.R2));
        r2Switch.setOnCheckedChangeListener((b, enabled) -> onToggleR2(enabled));
        swRow.addView(r2Switch, new LinearLayout.LayoutParams(dp(44), dp(26)));
        mainCard.addView(swRow);

        mainCard.addView(divider());
        statusValue = kvRow(mainCard, "当前状态", "未知");
        mainCard.addView(divider());
        kvRow(mainCard, "免费额度自动保护", "80% 自动关闭 · 固定启用");
        content.addView(mainCard);

        // 2) 可折叠授权与连接配置
        content.addView(groupTitle("授权与连接配置"));
        LinearLayout authCard = groupCard();
        LinearLayout authHeader = new LinearLayout(this);
        authHeader.setOrientation(LinearLayout.HORIZONTAL);
        authHeader.setGravity(Gravity.CENTER_VERTICAL);
        authHeader.setPadding(dp(14), dp(12), dp(14), dp(12));
        authSummary = new TextView(this);
        authSummary.setText("查看授权地址与状态");
        authSummary.setTextSize(14);
        authSummary.setTextColor(ThemePalette.getTextPrimary(this));
        authHeader.addView(authSummary, new LinearLayout.LayoutParams(0, -2, 1));
        TextView chevron = new TextView(this);
        chevron.setText("展开");
        chevron.setTextSize(12);
        chevron.setTextColor(ThemePalette.getTextSecondary(this));
        authHeader.addView(chevron);
        authCard.addView(authHeader);

        authDetails = new LinearLayout(this);
        authDetails.setOrientation(LinearLayout.VERTICAL);
        authDetails.setVisibility(View.GONE);
        RemoteRelayProfile.Stored stored = RemoteRelayProfile.load(this);
        kvRow(authDetails, "工作区", stored != null ? stored.workspaceId : "未配置");
        kvRow(authDetails, "中继地址", stored != null ? stored.endpoint : RemoteRelayProfile.DEFAULT_ENDPOINT);
        authCard.addView(authDetails);
        authHeader.setOnClickListener(v -> {
            authExpanded = !authExpanded;
            authDetails.setVisibility(authExpanded ? View.VISIBLE : View.GONE);
            chevron.setText(authExpanded ? "收起" : "展开");
        });
        content.addView(authCard);

        // 3) 本月用量与 3 条免费额度条
        content.addView(groupTitle("本月用量与官方免费额度"));
        LinearLayout quotaCard = groupCard();
        periodValue = kvRow(quotaCard, "计费周期（UTC）", RemoteRelayProfile.currentUtcPeriod());
        quotaCard.addView(divider());
        trafficValue = kvRow(quotaCard, "本月总传输", "未知");
        quotaCard.addView(divider());

        storageBar = quotaRow(quotaCard, "标准存储（10 GB-month）");
        storageValue = (TextView) ((LinearLayout) quotaCard.getChildAt(quotaCard.getChildCount() - 1)).getTag();
        quotaCard.addView(divider());
        classABar = quotaRow(quotaCard, "A 类操作（1,000,000 次）");
        classAValue = (TextView) ((LinearLayout) quotaCard.getChildAt(quotaCard.getChildCount() - 1)).getTag();
        quotaCard.addView(divider());
        classBBar = quotaRow(quotaCard, "B 类操作（10,000,000 次）");
        classBValue = (TextView) ((LinearLayout) quotaCard.getChildAt(quotaCard.getChildCount() - 1)).getTag();
        quotaCard.addView(divider());
        feeValue = kvRow(quotaCard, "超额估算费用", "未知");
        content.addView(quotaCard);

        Button dashBtn = new Button(this);
        dashBtn.setText("前往 Cloudflare 控制台");
        dashBtn.setAllCaps(false);
        dashBtn.setTextSize(15);
        dashBtn.setTextColor(Color.WHITE);
        GradientDrawable btnBg = new GradientDrawable();
        btnBg.setColor(ThemePalette.getBrandPrimary());
        btnBg.setCornerRadius(dp(14));
        dashBtn.setBackground(btnBg);
        dashBtn.setOnClickListener(v -> startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse("https://dash.cloudflare.com/"))));
        LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(-1, dp(48));
        blp.setMargins(0, dp(16), 0, 0);
        content.addView(dashBtn, blp);

        scroll.addView(content);
        page.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));
        renderPolicy(RemoteRelayProfile.getCachedServerR2Policy(this), null);
        return page;
    }

    private LinearLayout buildTopBar() {
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setMinimumHeight(dp(56));
        bar.setPadding(dp(8), 0, dp(16), 0);

        android.widget.ImageButton back = new android.widget.ImageButton(this);
        back.setImageDrawable(linearBackIcon(ThemePalette.getTextPrimary(this)));
        back.setBackgroundColor(Color.TRANSPARENT);
        back.setContentDescription("返回");
        back.setOnClickListener(v -> finish());
        bar.addView(back, new LinearLayout.LayoutParams(dp(44), dp(44)));

        TextView title = new TextView(this);
        title.setText("Cloudflare R2 详情");
        title.setTextSize(17);
        title.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        title.setTextColor(ThemePalette.getTextPrimary(this));
        bar.addView(title, new LinearLayout.LayoutParams(0, -2, 1));
        return bar;
    }

    private void onToggleR2(boolean enabled) {
        if (enabled && !RemoteRelayProfile.canEnableR2(this, RemoteRelayProfile.currentUtcPeriod())) {
            r2Switch.setCheckedSilent(false);
            Toast.makeText(this, "当前账期 R2 免费额度已触发 80% 自动关闭，跨月后才可手动重开。", Toast.LENGTH_LONG).show();
            return;
        }
        renderPolicy(RemoteRelayProfile.getCachedServerR2Policy(this), null);
        if (!RemoteRelayProfile.isEnrolled(this)) {
            Toast.makeText(this, "账号未连接，无法更改云端策略", Toast.LENGTH_SHORT).show();
            return;
        }
        new Thread(() -> {
            try {
                RemoteRelayClient.Session s = RemoteRelayClient.ensureSession(this);
                JSONObject updated = RemoteRelayClient.updateR2Policy(s, enabled, enabled ? "manual_enable" : "manual_disable");
                RemoteRelayProfile.applyServerR2Policy(this, updated);
                runOnUiThread(this::refreshFromCloud);
            } catch (Exception err) {
                runOnUiThread(() -> Toast.makeText(this, "云端同步失败：" + err.getMessage(), Toast.LENGTH_SHORT).show());
            }
        }).start();
    }

    private void refreshFromCloud() {
        if (!RemoteRelayProfile.isEnrolled(this)) {
            renderPolicy(RemoteRelayProfile.getCachedServerR2Policy(this), null);
            return;
        }
        new Thread(() -> {
            JSONObject policy = null;
            JSONObject stats = null;
            try {
                RemoteRelayClient.Session s = RemoteRelayClient.ensureSession(this);
                policy = RemoteRelayClient.fetchR2Policy(s);
                RemoteRelayProfile.applyServerR2Policy(this, policy);
                stats = RemoteRelayClient.fetchStats(s);
            } catch (Exception ignored) {}
            final JSONObject fp = policy;
            final JSONObject fs = stats;
            runOnUiThread(() -> renderPolicy(fp != null ? fp : RemoteRelayProfile.getCachedServerR2Policy(this), fs));
        }).start();
    }

    private void renderPolicy(JSONObject policy, JSONObject stats) {
        boolean enabled = RemoteRelayProfile.isChannelEnabled(this, RemoteRelayProfile.Channel.R2);
        boolean locked = RemoteRelayProfile.isR2LockedOutForPeriod(this, RemoteRelayProfile.currentUtcPeriod());
        r2Switch.setCheckedSilent(enabled);
        if (locked) {
            String reason = RemoteRelayProfile.getR2LockReason(this);
            statusValue.setText(reason.isEmpty() ? "80% 自动关闭保护中，等待云端解除" : reason);
            statusValue.setTextColor(0xFFD49A44);
        } else {
            statusValue.setText(enabled ? "已开启" : "已关闭");
            statusValue.setTextColor(ThemePalette.getTextPrimary(this));
        }

        JSONObject month = stats != null ? stats.optJSONObject("month") : null;
        if (trafficValue != null) {
            long b = month != null ? month.optLong("bytes", -1L) : -1L;
            trafficValue.setText(b >= 0 ? TransferStatsStore.fmtBytes(b) : "未知");
        }
        R2ScreenPolicy snapshot = new R2ScreenPolicy(policy, RemoteRelayProfile.currentUtcPeriod(), System.currentTimeMillis());
        JSONObject billing = snapshot.billing;
        periodValue.setText(snapshot.valid ? billing.optString("period") : "未知");
        applyBar(storageBar, storageValue, snapshot.storageRatio, snapshot.valid ? billing.optString("storageGbMonth") + " / 10 GB-month" : "未知");
        applyBar(classABar, classAValue, snapshot.classARatio, snapshot.valid ? billing.optString("classAOps") + " / 1,000,000" : "未知");
        applyBar(classBBar, classBValue, snapshot.classBRatio, snapshot.valid ? billing.optString("classBOps") + " / 10,000,000" : "未知");
        feeValue.setText(snapshot.cost >= 0 ? String.format(Locale.US, "$%.4f USD", snapshot.cost) : "未知");
    }

    private void applyBar(ProgressBar bar, TextView label, double ratio, String detail) {
        if (ratio < 0) {
            bar.setProgress(0);
            label.setText("未知");
            return;
        }
        int pct = (int) Math.min(100, Math.round(ratio * 100.0));
        bar.setProgress(pct);
        int color = ratio >= 1.0 ? 0xFFB45D5D : (ratio >= 0.8 ? 0xFFD49A44 : ThemePalette.getBrandPrimary());
        bar.setProgressTintList(android.content.res.ColorStateList.valueOf(color));
        label.setText(String.format(Locale.US, "%.1f%% · %s", ratio * 100.0, detail));
    }

    private ProgressBar quotaRow(LinearLayout card, String caption) {
        LinearLayout wrap = new LinearLayout(this);
        wrap.setOrientation(LinearLayout.VERTICAL);
        wrap.setPadding(dp(14), dp(10), dp(14), dp(10));

        LinearLayout top = new LinearLayout(this);
        top.setOrientation(LinearLayout.HORIZONTAL);
        TextView k = new TextView(this);
        k.setText(caption);
        k.setTextSize(13);
        k.setTextColor(ThemePalette.getTextSecondary(this));
        top.addView(k, new LinearLayout.LayoutParams(0, -2, 1));
        TextView v = new TextView(this);
        v.setText("未知");
        v.setTextSize(13);
        v.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        v.setTextColor(ThemePalette.getTextPrimary(this));
        top.addView(v);
        wrap.addView(top);

        ProgressBar bar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        bar.setMax(100);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, dp(8));
        lp.setMargins(0, dp(6), 0, 0);
        wrap.addView(bar, lp);
        wrap.setTag(v);
        card.addView(wrap);
        return bar;
    }

    private TextView kvRow(LinearLayout parent, String k, String v) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(dp(14), dp(12), dp(14), dp(12));
        TextView kt = new TextView(this);
        kt.setText(k);
        kt.setTextSize(14);
        kt.setTextColor(ThemePalette.getTextSecondary(this));
        row.addView(kt, new LinearLayout.LayoutParams(0, -2, 1));
        TextView vt = new TextView(this);
        vt.setText(v);
        vt.setTextSize(14);
        vt.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        vt.setTextColor(ThemePalette.getTextPrimary(this));
        vt.setGravity(Gravity.END);
        row.addView(vt);
        parent.addView(row);
        return vt;
    }

    private TextView groupTitle(String s) {
        TextView tv = new TextView(this);
        tv.setText(s);
        tv.setTextSize(13);
        tv.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        tv.setTextColor(ThemePalette.getTextSecondary(this));
        tv.setPadding(dp(4), dp(14), 0, dp(6));
        return tv;
    }

    private LinearLayout groupCard() {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        GradientDrawable d = new GradientDrawable();
        d.setColor(ThemePalette.isFlClashGlassStyle(this) ? ThemePalette.getGlassPlatterBg(this) : ThemePalette.getCardBg(this));
        d.setCornerRadius(dp(14));
        d.setStroke(1, ThemePalette.getCardStroke(this));
        card.setBackground(d);
        card.setClipToOutline(true);
        return card;
    }

    private View divider() {
        View v = new View(this);
        v.setBackgroundColor(ThemePalette.getCardStroke(this));
        v.setLayoutParams(new LinearLayout.LayoutParams(-1, 1));
        return v;
    }

    private Drawable linearBackIcon(int color) {
        int px = Math.max(22, dp(22));
        float s = px / 24f;
        Bitmap bmp = Bitmap.createBitmap(px, px, Bitmap.Config.ARGB_8888);
        Canvas c = new Canvas(bmp);
        Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        p.setStyle(Paint.Style.STROKE);
        p.setColor(color);
        p.setStrokeWidth(1.6f * s);
        p.setStrokeCap(Paint.Cap.ROUND);
        p.setStrokeJoin(Paint.Join.ROUND);
        Path path = new Path();
        path.moveTo(15f * s, 5f * s);
        path.lineTo(8f * s, 12f * s);
        path.lineTo(15f * s, 19f * s);
        c.drawPath(path, p);
        return new BitmapDrawable(getResources(), bmp);
    }

    private int dp(int v) { return Math.round(getResources().getDisplayMetrics().density * v); }
}
