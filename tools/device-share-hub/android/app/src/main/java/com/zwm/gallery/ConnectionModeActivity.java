package com.zwm.gallery;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.graphics.drawable.BitmapDrawable;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.Bitmap;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.CompoundButton;
import android.widget.LinearLayout;
import android.widget.SeekBar;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

/**
 * V19 P15 连接方式页面：
 * 1) 传送优先级（自动选择 + 可展开顺序编辑 / USB优先 / 局域网优先 / P2P优先 / R2云端优先）
 * 2) 传送通道（USB / 局域网 / P2P / R2云端 独立 44x26dp 开关 + 3~60s 配置 + 连接自检 + R2详情入口）
 * 3) 实际传送顺序（动态预览或「所有通道均已关闭，无法传送文件」）
 */
public final class ConnectionModeActivity extends Activity {
    private LinearLayout autoOrderPanel;
    private boolean autoOrderExpanded = false;
    private TextView autoOrderSummary;
    private TextView effectiveRouteText;
    private final List<RadioRow> priorityRows = new ArrayList<>();
    private final List<SwitchHolder> channelSwitches = new ArrayList<>();

    private static final class SwitchHolder {
        final RemoteRelayProfile.Channel channel;
        final CapsuleSwitch sw;
        final TextView subtitle;
        SwitchHolder(RemoteRelayProfile.Channel c, CapsuleSwitch s, TextView sub) {
            channel = c; sw = s; subtitle = sub;
        }
    }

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
        refreshState();
        syncR2PolicyAsync();
    }

    private LinearLayout buildUi() {
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setBackgroundColor(ThemePalette.getBgPrimary(this));

        page.addView(buildTopBar("连接方式"));

        SpringScrollView scroll = new SpringScrollView(this);
        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(16), dp(8), dp(16), dp(36));

        // 1) 传送优先级
        content.addView(groupTitle("传送优先级"));
        LinearLayout priCard = groupCard();
        RemoteRelayProfile.TransportStrategy[] strategies = RemoteRelayProfile.TransportStrategy.values();
        for (int i = 0; i < strategies.length; i++) {
            RemoteRelayProfile.TransportStrategy st = strategies[i];
            if (i > 0) priCard.addView(divider());
            boolean isAuto = st == RemoteRelayProfile.TransportStrategy.AUTO;
            RadioRow row = new RadioRow(st, isAuto);
            priorityRows.add(row);
            priCard.addView(row);
            if (isAuto) {
                autoOrderSummary = row.sub;
                autoOrderPanel = new LinearLayout(this);
                autoOrderPanel.setOrientation(LinearLayout.VERTICAL);
                autoOrderPanel.setPadding(dp(14), dp(4), dp(14), dp(10));
                autoOrderPanel.setVisibility(View.GONE);
                rebuildAutoOrderPanel();
                priCard.addView(autoOrderPanel);
            }
        }
        content.addView(priCard);

        // 2) 传送通道
        content.addView(groupTitle("传送通道"));
        LinearLayout chCard = groupCard();
        RemoteRelayProfile.Channel[] channels = RemoteRelayProfile.Channel.values();
        for (int i = 0; i < channels.length; i++) {
            if (i > 0) chCard.addView(divider());
            chCard.addView(buildChannelRow(channels[i]));
        }
        content.addView(chCard);

        // 3) 实际传送顺序
        content.addView(groupTitle("实际传送顺序"));
        LinearLayout routeCard = groupCard();
        effectiveRouteText = new TextView(this);
        effectiveRouteText.setTextSize(14);
        effectiveRouteText.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        effectiveRouteText.setPadding(dp(14), dp(14), dp(14), dp(14));
        routeCard.addView(effectiveRouteText);
        content.addView(routeCard);

        scroll.addView(content);
        page.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));
        refreshState();
        return page;
    }

    private LinearLayout buildTopBar(String titleText) {
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setMinimumHeight(dp(56));
        bar.setPadding(dp(8), 0, dp(16), 0);
        bar.setBackgroundColor(ThemePalette.getBgPrimary(this));

        View backBtn = new View(this);
        android.widget.ImageButton back = new android.widget.ImageButton(this);
        back.setImageDrawable(linearBackIcon(ThemePalette.getTextPrimary(this)));
        back.setBackgroundColor(Color.TRANSPARENT);
        back.setContentDescription("返回");
        back.setOnClickListener(v -> finish());
        bar.addView(back, new LinearLayout.LayoutParams(dp(44), dp(44)));

        TextView title = new TextView(this);
        title.setText(titleText);
        title.setTextSize(17);
        title.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        title.setTextColor(ThemePalette.getTextPrimary(this));
        title.setPadding(dp(4), 0, 0, 0);
        bar.addView(title, new LinearLayout.LayoutParams(0, -2, 1));
        return bar;
    }

    private View buildChannelRow(RemoteRelayProfile.Channel ch) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(dp(14), dp(10), dp(12), dp(10));
        row.setMinimumHeight(dp(58));

        LinearLayout copy = new LinearLayout(this);
        copy.setOrientation(LinearLayout.VERTICAL);
        TextView title = new TextView(this);
        title.setText(ch.title);
        title.setTextSize(15);
        title.setTextColor(ThemePalette.getTextPrimary(this));
        TextView sub = new TextView(this);
        sub.setTextSize(12);
        sub.setTextColor(ThemePalette.getTextSecondary(this));
        copy.addView(title);
        copy.addView(sub);
        row.addView(copy, new LinearLayout.LayoutParams(0, -2, 1));

        if (ch == RemoteRelayProfile.Channel.R2) {
            copy.setClickable(true);
            copy.setOnClickListener(v -> startActivity(new Intent(this, CloudflareR2DetailActivity.class)));
        } else {
            copy.setClickable(true);
            copy.setOnClickListener(v -> showChannelConfigDialog(ch));
        }

        android.widget.ImageButton gear = new android.widget.ImageButton(this);
        gear.setImageDrawable(linearGearIcon(ThemePalette.getTextSecondary(this)));
        gear.setBackgroundColor(Color.TRANSPARENT);
        gear.setContentDescription(ch.title + "设置");
        gear.setOnClickListener(v -> showChannelConfigDialog(ch));
        row.addView(gear, new LinearLayout.LayoutParams(dp(40), dp(40)));

        CapsuleSwitch sw = new CapsuleSwitch(this);
        sw.setChecked(RemoteRelayProfile.isChannelEnabled(this, ch));
        sw.setOnCheckedChangeListener((btn, checked) -> {
            if (ch == RemoteRelayProfile.Channel.R2 && checked
                    && !RemoteRelayProfile.canEnableR2(this, RemoteRelayProfile.currentUtcPeriod())) {
                sw.setCheckedSilent(false);
                String period = RemoteRelayProfile.getR2LockedPeriod(this);
                Toast.makeText(this, "当前计费周期" + (period.isEmpty() ? "" : "（" + period + "）")
                        + " R2 免费额度已达 80% 并已自动关闭，仅跨月后可手动重新开启。", Toast.LENGTH_LONG).show();
                refreshState();
                return;
            }
            if (ch == RemoteRelayProfile.Channel.R2) {
                pushR2ToggleToCloudAsync(checked);
            } else {
                RemoteRelayProfile.setChannelEnabled(this, ch, checked);
                OnlineGalleryClient.getInstance(this).invalidateBaseUrl();
            }
            refreshState();
        });
        LinearLayout.LayoutParams swLp = new LinearLayout.LayoutParams(dp(44), dp(26));
        swLp.setMargins(dp(6), 0, 0, 0);
        row.addView(sw, swLp);

        channelSwitches.add(new SwitchHolder(ch, sw, sub));
        return row;
    }

    private void showChannelConfigDialog(RemoteRelayProfile.Channel ch) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(20), dp(12), dp(20), dp(4));

        int curSec = RemoteRelayProfile.getChannelTimeoutSec(this, ch);
        TextView secLabel = new TextView(this);
        secLabel.setText("连接超时：" + curSec + " 秒（范围 3–60 秒）");
        secLabel.setTextSize(14);
        secLabel.setTextColor(ThemePalette.getTextPrimary(this));
        box.addView(secLabel);

        SeekBar seek = new SeekBar(this);
        seek.setMax(57);
        seek.setProgress(Math.max(0, Math.min(57, curSec - 3)));
        android.content.res.ColorStateList accentTint = android.content.res.ColorStateList.valueOf(ThemePalette.getBrandLightText(this));
        seek.setThumbTintList(accentTint);
        seek.setProgressTintList(accentTint);
        seek.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override public void onProgressChanged(SeekBar seekBar, int progress, boolean fromUser) {
                secLabel.setText("连接超时：" + (progress + 3) + " 秒（范围 3–60 秒）");
            }
            @Override public void onStartTrackingTouch(SeekBar seekBar) {}
            @Override public void onStopTrackingTouch(SeekBar seekBar) {}
        });
        box.addView(seek, new LinearLayout.LayoutParams(-1, -2));

        AlertDialog.Builder b = new AlertDialog.Builder(this, ThemePalette.dialogThemeRes(this))
                .setTitle(ch.title + " 通道设置")
                .setView(box)
                .setNegativeButton("取消", null)
                .setNeutralButton("检测连通性", (d, w) -> runChannelCheck(ch))
                .setPositiveButton("保存", (d, w) -> {
                    RemoteRelayProfile.setChannelTimeoutSec(this, ch, seek.getProgress() + 3);
                    refreshState();
                    Toast.makeText(this, ch.title + " 超时已设为 " + (seek.getProgress() + 3) + " 秒", Toast.LENGTH_SHORT).show();
                });
        if (ch == RemoteRelayProfile.Channel.R2) {
            b.setTitle("R2 云端通道设置（前往详情看额度与费用）");
        }
        AlertDialog dialog = b.create();
        dialog.show();
    }

    private void runChannelCheck(RemoteRelayProfile.Channel ch) {
        if (ch == RemoteRelayProfile.Channel.R2) {
            startActivity(new Intent(this, CloudflareR2DetailActivity.class));
            return;
        }
        OnlineGalleryClient.getInstance(this).checkConnection(new OnlineGalleryClient.Callback<Boolean>() {
            @Override public void onSuccess(Boolean ok) {
                Toast.makeText(ConnectionModeActivity.this,
                        Boolean.TRUE.equals(ok) ? ch.title + " 检测可用" : ch.title + " 暂不可达",
                        Toast.LENGTH_SHORT).show();
            }
            @Override public void onError(Exception err) {
                Toast.makeText(ConnectionModeActivity.this,
                        ch.title + " 检测失败：" + err.getMessage(),
                        Toast.LENGTH_SHORT).show();
            }
        });
    }

    private void rebuildAutoOrderPanel() {
        autoOrderPanel.removeAllViews();
        List<RemoteRelayProfile.Channel> order = RemoteRelayProfile.getAutoOrder(this);
        for (int i = 0; i < order.size(); i++) {
            final int idx = i;
            RemoteRelayProfile.Channel ch = order.get(i);
            LinearLayout item = new LinearLayout(this);
            item.setOrientation(LinearLayout.HORIZONTAL);
            item.setGravity(Gravity.CENTER_VERTICAL);
            item.setPadding(dp(8), dp(6), dp(8), dp(6));

            TextView label = new TextView(this);
            label.setText((i + 1) + ". " + ch.title);
            label.setTextSize(14);
            label.setTextColor(ThemePalette.getTextPrimary(this));
            item.addView(label, new LinearLayout.LayoutParams(0, -2, 1));

            Button up = smallAction("上移");
            up.setEnabled(i > 0);
            up.setOnClickListener(v -> moveOrder(idx, -1));
            item.addView(up);

            Button down = smallAction("下移");
            down.setEnabled(i < order.size() - 1);
            down.setOnClickListener(v -> moveOrder(idx, 1));
            item.addView(down);
            autoOrderPanel.addView(item);
        }
        Button reset = smallAction("恢复默认顺序（USB → 局域网 → P2P → R2 云端）");
        reset.setOnClickListener(v -> {
            RemoteRelayProfile.resetAutoOrder(this);
            rebuildAutoOrderPanel();
            refreshState();
        });
        autoOrderPanel.addView(reset);
    }

    private void moveOrder(int index, int delta) {
        List<RemoteRelayProfile.Channel> order = RemoteRelayProfile.getAutoOrder(this);
        int target = index + delta;
        if (target < 0 || target >= order.size()) return;
        RemoteRelayProfile.Channel item = order.remove(index);
        order.add(target, item);
        RemoteRelayProfile.setAutoOrder(this, order);
        rebuildAutoOrderPanel();
        refreshState();
    }

    private void refreshState() {
        RemoteRelayProfile.TransportStrategy current = RemoteRelayProfile.getStrategy(this);
        for (RadioRow r : priorityRows) {
            r.setSelected(r.strategy == current);
        }
        if (autoOrderSummary != null) {
            List<RemoteRelayProfile.Channel> order = RemoteRelayProfile.getAutoOrder(this);
            StringBuilder sb = new StringBuilder();
            for (int i = 0; i < order.size(); i++) {
                if (i > 0) sb.append(" → ");
                sb.append(order.get(i).title);
            }
            autoOrderSummary.setText(sb.toString());
        }
        if (autoOrderPanel != null) {
            autoOrderPanel.setVisibility(autoOrderExpanded && current == RemoteRelayProfile.TransportStrategy.AUTO ? View.VISIBLE : View.GONE);
        }
        for (SwitchHolder h : channelSwitches) {
            boolean enabled = RemoteRelayProfile.isChannelEnabled(this, h.channel);
            h.sw.setCheckedSilent(enabled);
            int timeoutSec = RemoteRelayProfile.getChannelTimeoutSec(this, h.channel);
            if (h.channel == RemoteRelayProfile.Channel.R2) {
                boolean locked = RemoteRelayProfile.isR2LockedOutForPeriod(this, RemoteRelayProfile.currentUtcPeriod());
                h.subtitle.setText(locked
                        ? "80% 额度保护已自动关闭 · 点左侧看 Cloudflare R2 详情"
                        : (enabled ? "已开启 · 超时 " + timeoutSec + "s · 点此进 R2 详情" : "默认关闭 · 80% 免费额度自动保护"));
            } else {
                h.subtitle.setText((enabled ? "已开启" : "已关闭") + " · 超时 " + timeoutSec + " 秒 · 点此检测/配置");
            }
        }
        List<RemoteRelayProfile.Channel> route = RemoteRelayProfile.getEffectiveRoute(this);
        if (effectiveRouteText != null) {
            effectiveRouteText.setText(RemoteRelayProfile.formatEffectiveRouteSummary(this));
            effectiveRouteText.setTextColor(route.isEmpty()
                    ? (ThemePalette.isDarkMode(this) ? 0xFFD48080 : 0xFFB45D5D)
                    : ThemePalette.getTextPrimary(this));
        }
    }

    private void syncR2PolicyAsync() {
        if (!RemoteRelayProfile.isEnrolled(this)) return;
        new Thread(() -> {
            try {
                RemoteRelayClient.Session s = RemoteRelayClient.ensureSession(this);
                JSONObject policy = RemoteRelayClient.fetchR2Policy(s);
                RemoteRelayProfile.applyServerR2Policy(this, policy);
                runOnUiThread(this::refreshState);
            } catch (Exception ignored) {}
        }, "r2-policy-sync").start();
    }

    private void pushR2ToggleToCloudAsync(boolean enabled) {
        if (!RemoteRelayProfile.isEnrolled(this)) {
            Toast.makeText(this, "账号未连接，无法更改云端策略", Toast.LENGTH_SHORT).show();
            return;
        }
        new Thread(() -> {
            try {
                RemoteRelayClient.Session s = RemoteRelayClient.ensureSession(this);
                JSONObject updated = RemoteRelayClient.updateR2Policy(s, enabled, enabled ? "manual_enable" : "manual_disable");
                RemoteRelayProfile.applyServerR2Policy(this, updated);
                runOnUiThread(this::refreshState);
            } catch (Exception err) {
                runOnUiThread(() -> Toast.makeText(this, "云端同步失败：" + err.getMessage(), Toast.LENGTH_SHORT).show());
                syncR2PolicyAsync();
            }
        }, "r2-policy-push").start();
    }

    private final class RadioRow extends LinearLayout {
        final RemoteRelayProfile.TransportStrategy strategy;
        final View dot;
        final TextView sub;
        RadioRow(RemoteRelayProfile.TransportStrategy st, boolean expandable) {
            super(ConnectionModeActivity.this);
            strategy = st;
            setOrientation(HORIZONTAL);
            setGravity(Gravity.CENTER_VERTICAL);
            setPadding(dp(14), dp(12), dp(14), dp(12));
            setMinimumHeight(dp(52));

            dot = new View(ConnectionModeActivity.this);
            LinearLayout.LayoutParams dlp = new LinearLayout.LayoutParams(dp(18), dp(18));
            dlp.setMargins(0, 0, dp(12), 0);
            addView(dot, dlp);

            LinearLayout copy = new LinearLayout(ConnectionModeActivity.this);
            copy.setOrientation(VERTICAL);
            TextView t = new TextView(ConnectionModeActivity.this);
            t.setText(st.title);
            t.setTextSize(15);
            t.setTextColor(ThemePalette.getTextPrimary(ConnectionModeActivity.this));
            copy.addView(t);
            sub = new TextView(ConnectionModeActivity.this);
            sub.setText(st.detail);
            sub.setTextSize(12);
            sub.setTextColor(ThemePalette.getTextSecondary(ConnectionModeActivity.this));
            copy.addView(sub);
            addView(copy, new LinearLayout.LayoutParams(0, -2, 1));

            setOnClickListener(v -> {
                RemoteRelayProfile.setStrategy(ConnectionModeActivity.this, st);
                SharedPreferences sp = getSharedPreferences("album_prefs", MODE_PRIVATE);
                sp.edit().putString("transferChannel", st.id).apply();
                OnlineGalleryClient.getInstance(ConnectionModeActivity.this).invalidateBaseUrl();
                refreshState();
            });

            if (expandable) {
                Button expand = smallAction("调序");
                expand.setOnClickListener(v -> {
                    autoOrderExpanded = !autoOrderExpanded;
                    refreshState();
                });
                addView(expand);
            }
        }

        public void setSelected(boolean selected) {
            GradientDrawable gd = new GradientDrawable();
            gd.setShape(GradientDrawable.OVAL);
            if (selected) {
                gd.setColor(ThemePalette.getBrandPrimary());
                gd.setStroke(dp(3), ThemePalette.getCardBg(ConnectionModeActivity.this));
            } else {
                gd.setColor(Color.TRANSPARENT);
                gd.setStroke(dp(2), ThemePalette.getTextMuted(ConnectionModeActivity.this));
            }
            dot.setBackground(gd);
        }
    }

    static final class CapsuleSwitch extends View {
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF track = new RectF();
        private boolean checked;
        private CompoundButton.OnCheckedChangeListener listener;

        CapsuleSwitch(Activity ctx) {
            super(ctx);
            setClickable(true);
            setFocusable(true);
            setOnClickListener(v -> {
                checked = !checked;
                invalidate();
                if (listener != null) listener.onCheckedChanged(null, checked);
            });
        }

        void setOnCheckedChangeListener(CompoundButton.OnCheckedChangeListener l) { listener = l; }
        void setChecked(boolean v) { checked = v; invalidate(); }
        void setCheckedSilent(boolean v) { checked = v; invalidate(); }

        @Override protected void onDraw(Canvas canvas) {
            super.onDraw(canvas);
            float d = getResources().getDisplayMetrics().density;
            float r = getHeight() / 2f;
            track.set(0, 0, getWidth(), getHeight());
            int offColor = ThemePalette.isDarkMode(getContext()) ? Color.rgb(58, 58, 60) : Color.rgb(209, 209, 214);
            paint.setColor(checked ? Color.rgb(52, 199, 89) : offColor);
            canvas.drawRoundRect(track, r, r, paint);
            float pad = 2f * d;
            float thumbR = r - pad;
            float cx = checked ? (getWidth() - r) : r;
            paint.setColor(Color.WHITE);
            canvas.drawCircle(cx, r, thumbR, paint);
        }
    }

    private Button smallAction(String text) {
        Button b = new Button(this);
        b.setText(text);
        b.setAllCaps(false);
        b.setTextSize(12);
        b.setMinHeight(dp(32));
        b.setMinimumHeight(dp(32));
        b.setMinWidth(dp(44));
        b.setPadding(dp(10), dp(4), dp(10), dp(4));
        b.setTextColor(ThemePalette.getTextPrimary(this));
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(ThemePalette.isDarkMode(this) ? 0xFF262A2F : 0xFFEBECEE);
        bg.setCornerRadius(dp(16));
        b.setBackground(bg);
        return b;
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

    private Drawable linearGearIcon(int color) {
        int px = Math.max(18, dp(18));
        float s = px / 24f;
        Bitmap bmp = Bitmap.createBitmap(px, px, Bitmap.Config.ARGB_8888);
        Canvas c = new Canvas(bmp);
        Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        p.setStyle(Paint.Style.STROKE);
        p.setColor(color);
        p.setStrokeWidth(1.6f * s);
        c.drawCircle(12f * s, 12f * s, 3.2f * s, p);
        c.drawCircle(12f * s, 12f * s, 7.2f * s, p);
        return new BitmapDrawable(getResources(), bmp);
    }

    private int dp(int v) { return Math.round(getResources().getDisplayMetrics().density * v); }
}
