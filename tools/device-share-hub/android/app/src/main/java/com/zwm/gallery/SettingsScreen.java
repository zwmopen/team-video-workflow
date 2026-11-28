package com.zwm.gallery;

import android.app.Activity;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.graphics.Color;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Switch;
import android.widget.TextView;

abstract class SettingsScreen extends Activity {
    protected LinearLayout content;
    protected LinearLayout actions;

    @Override protected void onCreate(Bundle saved) {
        setTheme(ThemePalette.isDarkMode(this) ? R.style.SettingsModal_Dark : R.style.SettingsModal_Light);
        super.onCreate(saved);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackground(surface(ThemePalette.isFlClashGlassStyle(this)
                ? ThemePalette.getGlassDockBg(this) : ThemePalette.getBgPrimary(this), 24));
        root.setClipToOutline(true);
        LinearLayout header = new LinearLayout(this);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setPadding(dp(9), dp(10), dp(9), dp(4));
        header.addView(new View(this), new LinearLayout.LayoutParams(dp(48), dp(48)));
        TextView heading = label(title(), 22, true);
        heading.setGravity(Gravity.CENTER);
        header.addView(heading, new LinearLayout.LayoutParams(0, -2, 1));
        Button back = button("×", this::finish);
        back.setContentDescription("关闭");
        header.addView(back, new LinearLayout.LayoutParams(dp(48), dp(48)));
        root.addView(header);
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(16), dp(4), dp(16), dp(16));
        scroll.addView(content);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));
        actions = new LinearLayout(this);
        actions.setOrientation(LinearLayout.HORIZONTAL);
        actions.setGravity(Gravity.END | Gravity.CENTER_VERTICAL);
        actions.setPadding(dp(16), dp(8), dp(16), dp(12));
        root.addView(actions, new LinearLayout.LayoutParams(-1, -2));
        setContentView(root);
        Window window = getWindow();
        window.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
        window.addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);
        window.setDimAmount(0.32f);
        window.setGravity(Gravity.CENTER);
        android.util.DisplayMetrics metrics = getResources().getDisplayMetrics();
        window.setLayout(Math.min(metrics.widthPixels - dp(28), dp(520)),
                Math.min(metrics.heightPixels - dp(38), Math.round(metrics.heightPixels * 0.86f)));
    }

    protected abstract String title();

    protected final int dp(int n) {
        return Math.round(getResources().getDisplayMetrics().density * n);
    }

    protected final TextView label(String text, int size, boolean bold) {
        TextView result = new TextView(this);
        result.setText(text);
        result.setTextSize(size);
        result.setTextColor(ThemePalette.getTextPrimary(this));
        if (bold) result.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        return result;
    }

    protected final void secondary(TextView text) {
        text.setTextColor(ThemePalette.getTextSecondary(this));
    }

    protected final LinearLayout section(String title) {
        TextView heading = label(title, 16, true);
        heading.setPadding(0, dp(15), 0, dp(8));
        content.addView(heading);
        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setPadding(dp(12), dp(4), dp(12), dp(4));
        GradientDrawable background = new GradientDrawable();
        boolean glass = ThemePalette.isFlClashGlassStyle(this);
        background.setColor(glass ? ThemePalette.getGlassDockBg(this) : ThemePalette.getCardBg(this));
        background.setCornerRadius(dp(glass ? 22 : 12));
        background.setStroke(dp(1), glass ? ThemePalette.getGlassTrackStroke(this) : ThemePalette.getCardStroke(this));
        panel.setBackground(background);
        content.addView(panel, new LinearLayout.LayoutParams(-1, -2));
        return panel;
    }

    protected final Button button(String text, Runnable action) {
        Button button = new Button(this);
        button.setText(text);
        button.setAllCaps(false);
        button.setTextColor(ThemePalette.getTextPrimary(this));
        button.setMinHeight(dp(48));
        button.setGravity(Gravity.CENTER);
        button.setPadding(dp(12), dp(6), dp(12), dp(6));
        button.setStateListAnimator(null);
        button.setBackground(new RippleDrawable(ColorStateList.valueOf(ThemePalette.getGlassTrackStroke(this)),
                surface(ThemePalette.getGlassPlatterBg(this), 24), null));
        button.setOnClickListener(view -> action.run());
        return button;
    }

    protected final Button action(String title, Runnable callback) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(0, -2, 1);
        if (actions.getChildCount() > 0) params.setMarginStart(dp(8));
        Button control = button(title, callback);
        actions.addView(control, params);
        return control;
    }

    private GradientDrawable surface(int color, int radius) {
        GradientDrawable drawable = new GradientDrawable();
        drawable.setCornerRadius(dp(radius));
        drawable.setColor(color);
        return drawable;
    }

    protected final Switch toggle(LinearLayout panel, String text, boolean checked) {
        Switch control = new Switch(this);
        control.setText(text);
        control.setTextColor(ThemePalette.getTextPrimary(this));
        control.setSingleLine(false);
        int[][] states = {{android.R.attr.state_checked}, {}};
        control.setThumbTintList(new ColorStateList(states,
                new int[]{ThemePalette.getBrandLightText(this), ThemePalette.getTextSecondary(this)}));
        control.setTrackTintList(new ColorStateList(states,
                new int[]{ThemePalette.getGlassPlatterBg(this), ThemePalette.getGlassTrackStroke(this)}));
        control.setMinHeight(dp(48));
        control.setChecked(checked);
        panel.addView(control, new LinearLayout.LayoutParams(-1, -2));
        return control;
    }
}
