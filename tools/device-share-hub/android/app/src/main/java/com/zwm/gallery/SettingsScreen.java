package com.zwm.gallery;

import android.app.Activity;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Switch;
import android.widget.TextView;

abstract class SettingsScreen extends Activity {
    protected LinearLayout content;
    protected LinearLayout actions;

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        ThemePalette.applySystemBarAppearance(this);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(ThemePalette.getBgPrimary(this));
        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.VERTICAL);
        header.setPadding(dp(16), dp(8), dp(16), dp(8));
        Button back = button("返回", this::finish);
        header.addView(back, new LinearLayout.LayoutParams(-2, -2));
        header.addView(label(title(), 25, true));
        root.addView(header);
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(16), dp(4), dp(16), dp(16));
        scroll.addView(content);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));
        actions = new LinearLayout(this);
        actions.setOrientation(LinearLayout.VERTICAL);
        actions.setPadding(dp(16), dp(6), dp(16), dp(8));
        root.addView(actions, new LinearLayout.LayoutParams(-1, -2));
        setContentView(ScreenInsets.protect(root));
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
        button.setBackgroundTintList(ColorStateList.valueOf(ThemePalette.getGlassPlatterBg(this)));
        button.setOnClickListener(view -> action.run());
        return button;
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
