package com.zwm.gallery;

import android.app.Activity;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.res.Configuration;
import android.graphics.Color;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.view.View;
import android.view.Window;
import android.view.WindowInsetsController;

/**
 * 全局主题调色盘：支持跟随系统、手动浅色、手动深色三种模式，
 * 页面、卡片和控件使用黑白中性色，警示等业务状态保留语义色。
 */
public final class ThemePalette {
    private static final String PREFS_NAME = "device_share";
    public static final String PREF_THEME_MODE = "pref_theme_mode";
    public static final String PREF_THEME_STYLE = "pref_theme_style";

    public static final int THEME_MODE_SYSTEM = 0; // 跟随系统
    public static final int THEME_MODE_LIGHT = 1;  // 浅色模式
    public static final int THEME_MODE_DARK = 2;   // 深色模式

    public static final int THEME_STYLE_NEO = 0;           // 旧经典纯色的已保存值
    public static final int THEME_STYLE_FLCLASH_GLASS = 1; // FlClash 玻璃（默认）

    private ThemePalette() {}

    public static int getThemeMode(Context context) {
        if (context == null) return THEME_MODE_SYSTEM;
        SharedPreferences sp = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
        return sp.getInt(PREF_THEME_MODE, THEME_MODE_SYSTEM);
    }

    public static void setThemeMode(Context context, int mode) {
        if (context == null) return;
        SharedPreferences sp = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
        sp.edit().putInt(PREF_THEME_MODE, mode).apply();
    }

    public static int getThemeStyle(Context context) {
        if (context == null) return THEME_STYLE_FLCLASH_GLASS;
        SharedPreferences sp = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
        return sp.getInt(PREF_THEME_STYLE, THEME_STYLE_FLCLASH_GLASS);
    }

    public static void setThemeStyle(Context context, int style) {
        if (context == null) return;
        SharedPreferences sp = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
        sp.edit().putInt(PREF_THEME_STYLE, style).apply();
    }

    public static boolean isFlClashGlassStyle(Context context) {
        return getThemeStyle(context) == THEME_STYLE_FLCLASH_GLASS;
    }

    public static int getGlassTrackBg(Context c) {
        if (!isFlClashGlassStyle(c)) {
            return isDarkMode(c) ? Color.rgb(53, 53, 55) : Color.rgb(225, 225, 228);
        }
        return isDarkMode(c) ? Color.argb(196, 37, 37, 39) : Color.argb(214, 236, 236, 238);
    }

    public static int getGlassTrackStroke(Context c) {
        if (!isFlClashGlassStyle(c)) {
            return isDarkMode(c) ? Color.argb(45, 255, 255, 255) : Color.argb(30, 0, 0, 0);
        }
        return isDarkMode(c) ? Color.argb(46, 255, 255, 255) : Color.argb(28, 0, 0, 0);
    }

    public static int getGlassPlatterBg(Context c) {
        if (!isFlClashGlassStyle(c)) {
            return isDarkMode(c) ? Color.rgb(68, 68, 71) : Color.WHITE;
        }
        return isDarkMode(c) ? Color.argb(222, 68, 68, 71) : Color.argb(252, 255, 255, 255);
    }

    public static int getGlassDockBg(Context c) {
        if (!isFlClashGlassStyle(c)) {
            return isDarkMode(c) ? Color.rgb(53, 53, 55) : Color.WHITE;
        }
        return isDarkMode(c) ? Color.argb(232, 37, 37, 39) : Color.argb(242, 255, 255, 255);
    }

    public static int getGlassDockStroke(Context c) {
        return isDarkMode(c) ? Color.argb(58, 255, 255, 255) : Color.argb(38, 0, 0, 0);
    }

    public static boolean isDarkMode(Context context) {
        if (context == null) return false;
        int mode = getThemeMode(context);
        if (mode == THEME_MODE_LIGHT) return false;
        if (mode == THEME_MODE_DARK) return true;
        // MODE_SYSTEM: 跟随系统
        int nightModeFlags = context.getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK;
        return nightModeFlags == Configuration.UI_MODE_NIGHT_YES;
    }

    /**
     * DSH-183：系统弹窗（AlertDialog）主题资源。
     * AppTheme 写死 Theme.Material.Light，系统弹窗在深色模式下仍白底刺眼；
     * 统一改用本方法取主题，深色模式给深色对话框、浅色给浅色对话框。
     */
    public static int dialogThemeRes(Context context) {
        if (isFlClashGlassStyle(context)) {
            return isDarkMode(context) ? R.style.AppDialogTheme_Dark_Glass : R.style.AppDialogTheme_Light_Glass;
        }
        return isDarkMode(context) ? R.style.AppDialogTheme_Dark : R.style.AppDialogTheme_Light;
    }

    /**
     * DSH-183：PopupMenu（排序/视图菜单）要传「完整主题」给 ContextThemeWrapper。
     * 第一版用 5 参构造的 Widget style（Widget.Material.PopupMenu）实测不生效——
     * 那只是 widget 属性，不含弹窗窗口背景；必须传完整主题让 popupMenuStyle 解析出深色背景。
     */
    public static int popupThemeRes(Context context) {
        return isDarkMode(context) ? android.R.style.Theme_Material : android.R.style.Theme_Material_Light;
    }

    /** 页面表面 */
    public static int getBgPrimary(Context c) {
        return isDarkMode(c) ? 0xFF101012 : 0xFFF0F0F2;
    }

    /** 卡片表面 */
    public static int getBgSecondary(Context c) {
        return isDarkMode(c) ? 0xFF252527 : 0xFFFAFAFA;
    }

    /** 卡片表面 */
    public static int getCardBg(Context c) {
        return isDarkMode(c) ? getBgSecondary(c);
    }

    /** 表面分隔 */
    public static int getCardStroke(Context c) {
        return isDarkMode(c) ? 0xFF353537 : 0xFFE1E1E4;
    }

    /** 已使用作品背景 */
    public static int getCardUsedBg(Context c) {
        return isDarkMode(c) ? 0xFF202022 : 0xFFF3F3F5;
    }

    /** 已使用作品边界 */
    public static int getCardUsedStroke(Context c) {
        return isDarkMode(c) ? getCardStroke(c);
    }

    /** 正文 */
    public static int getTextPrimary(Context c) {
        return isDarkMode(c) ? 0xFFF5F5F7 : 0xFF19191B;
    }

    /** 辅助文字 */
    public static int getTextSecondary(Context c) {
        return isDarkMode(c) ? 0xFFB4B4BB : 0xFF626267;
    }

    /** 可读提示 */
    public static int getTextMuted(Context c) {
        return isDarkMode(c) ? getTextSecondary(c);
    }

    /** 未选控件填充 */
    public static int getPillBg(Context c) {
        return isDarkMode(c) ? 0xFF353537 : 0xFFECECEE;
    }

    /** 未选控件文字 */
    public static int getPillText(Context c) {
        return isDarkMode(c) ? getTextSecondary(c);
    }

    /** 主操作填充 */
    public static int getPillSelectedBg(Context c) {
        return isDarkMode(c) ? 0xFFF5F5F7 : 0xFF242426;
    }

    /** 主操作文字 */
    public static int getPillSelectedText(Context c) {
        return isDarkMode(c) ? 0xFF161618 : Color.WHITE;
    }

    /** 分隔线 */
    public static int getDividerColor(Context c) {
        return isDarkMode(c) ? getCardStroke(c);
    }

    /** 主操作填充 */
    public static int getBrandPrimary(Context c) {
        return getPillSelectedBg(c);
    }

    /** 中性徽章背景 */
    public static int getBrandLightBg(Context c) {
        return isDarkMode(c) ? getPillBg(c);
    }

    /** 中性徽章文字 */
    public static int getBrandLightText(Context c) {
        return isDarkMode(c) ? getTextPrimary(c);
    }

    /** 强调文字 */
    public static int getAccentText(Context c) {
        return isDarkMode(c) ? getTextPrimary(c);
    }

    /** DSH-193：危险/删除色（深色亮红 #FF6961，浅色砖红 #BC423C） */
    public static int getDangerColor(Context c) {
        return isDarkMode(c) ? Color.rgb(255, 105, 97) : Color.rgb(188, 66, 60);
    }

    /** DSH-193：危险操作浅底卡片（深色 #38201E，浅色 #FAE6E2） */
    public static int getDangerSoftBg(Context c) {
        return isDarkMode(c) ? Color.rgb(56, 32, 30) : Color.rgb(250, 230, 226);
    }

    /** DSH-193：危险操作浅底卡片描边（深色 #6E3A34，浅色 #D17E74） */
    public static int getDangerSoftStroke(Context c) {
        return isDarkMode(c) ? Color.rgb(110, 58, 52) : Color.rgb(209, 126, 116);
    }

    /** DSH-193：可点击链接蓝（深色 #0A84FF，浅色 #007AFF） */
    public static int getLinkColor(Context c) {
        return isDarkMode(c) ? Color.rgb(10, 132, 255) : Color.rgb(0, 122, 255);
    }

    /** DSH-193：蓝色信息徽章底（深色 #0B3650，浅色 #E0F2FE） */
    public static int getInfoBadgeBg(Context c) {
        return isDarkMode(c) ? Color.rgb(11, 54, 80) : Color.rgb(224, 242, 254);
    }

    /** DSH-193：蓝色信息徽章文字（深色 #56BEF0，浅色 #0284C7） */
    public static int getInfoBadgeText(Context c) {
        return isDarkMode(c) ? Color.rgb(86, 190, 240) : Color.rgb(2, 132, 199);
    }

    /** DSH-193：蓝色信息徽章描边（深色 #1E5A82，浅色 #BADCF0） */
    public static int getInfoBadgeStroke(Context c) {
        return isDarkMode(c) ? Color.rgb(30, 90, 130) : Color.rgb(186, 220, 240);
    }

    /** DSH-193：橙色提醒徽章底（深色 #3C2A1C，浅色 #FEF3EB） */
    public static int getWarnBadgeBg(Context c) {
        return isDarkMode(c) ? Color.rgb(60, 42, 28) : Color.rgb(254, 243, 235);
    }

    /** DSH-193：橙色提醒徽章文字（深色 #F0B478，浅色 #B45514） */
    public static int getWarnBadgeText(Context c) {
        return isDarkMode(c) ? Color.rgb(240, 180, 120) : Color.rgb(180, 85, 20);
    }

    /** DSH-193：中性控件浅描边 */
    public static int getBrandSoftStroke(Context c) {
        return isDarkMode(c) ? getCardStroke(c);
    }

    /** 半屏面板/弹窗遮罩背景色：45% 黑色透明遮罩 */
    public static int getBackdropColor() {
        return Color.argb(115, 0, 0, 0);
    }

    /** 创建圆角 Drawable */
    public static GradientDrawable round(int color, int radiusDp, float density) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(color);
        d.setCornerRadius(radiusDp * density);
        return d;
    }

    /** 创建带描边圆角 Drawable */
    public static GradientDrawable roundWithStroke(int bgColor, int radiusDp, int strokeColor, int strokeWidthDp, float density) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(bgColor);
        d.setCornerRadius(radiusDp * density);
        d.setStroke(Math.max(1, Math.round(strokeWidthDp * density)), strokeColor);
        return d;
    }

    /** 创建仅顶部左右两角圆角的 Drawable（用于底部半屏 Sheet） */
    public static GradientDrawable roundTop(int color, int radiusDp, float density) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(color);
        float r = radiusDp * density;
        // top-left, top-right, bottom-right, bottom-left
        d.setCornerRadii(new float[]{r, r, r, r, 0f, 0f, 0f, 0f});
        return d;
    }

    /** 动态应用状态栏与导航栏沉浸式颜色及亮/暗图标 */
    public static void applySystemBarAppearance(Activity activity) {
        if (activity == null || activity.isFinishing()) return;
        boolean dark = isDarkMode(activity);
        int bg = getBgPrimary(activity);
        Window window = activity.getWindow();
        if (window == null) return;
        // DSH-196：AppTheme 继承 Theme.Material.Light，窗口背景默认白色。
        // 内容没充满屏幕时（ScrollView 过短、加载中的空隙）会露出白色窗口底，
        // 深色模式下就是用户反馈的「一黑一白」。这里统一把窗口背景涂成主题背景色。
        window.setBackgroundDrawable(new ColorDrawable(bg));
        window.setStatusBarColor(bg);
        window.setNavigationBarColor(bg);

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            // 2026-10-22 修复启动崩溃：onCreate 里 setContentView 之前调用本方法时，
            // 部分 ROM（小米 MIUI / Android 15+）的 PhoneWindow.getInsetsController
            // 直接解引用尚未创建的 mDecor 导致 NPE（0.8.114 引入，真机启动即崩）。
            // 先调 getDecorView() 触发 installDecor，保证 DecorView 存在；
            // 视觉效果由 MainActivity.onResume 里的再次调用兜底。
            window.getDecorView();
            WindowInsetsController controller = window.getInsetsController();
            if (controller != null) {
                if (dark) {
                    controller.setSystemBarsAppearance(0,
                            WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS);
                } else {
                    controller.setSystemBarsAppearance(
                            WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS,
                            WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS);
                }
            }
        } else if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            View decor = window.getDecorView();
            int flags = decor.getSystemUiVisibility();
            if (dark) {
                flags &= ~View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                    flags &= ~View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
                }
            } else {
                flags |= View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                    flags |= View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
                }
            }
            decor.setSystemUiVisibility(flags);
        }
    }
}
