package com.zwm.gallery;

import android.Manifest;
import android.annotation.SuppressLint;
import android.annotation.TargetApi;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.Dialog;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.BitmapDrawable;
import android.view.animation.AlphaAnimation;
import android.view.HapticFeedbackConstants;
import android.content.BroadcastReceiver;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.res.ColorStateList;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.database.Cursor;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.InsetDrawable;
import android.graphics.drawable.RippleDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.provider.DocumentsContract;
import android.provider.Settings;
import android.text.Editable;
import android.text.SpannableStringBuilder;
import android.text.Spanned;
import android.text.TextUtils;
import android.text.TextWatcher;
import android.text.style.ImageSpan;
import android.util.Log;
import android.util.LruCache;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.ViewOutlineProvider;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputMethodManager;
import android.view.animation.DecelerateInterpolator;
import android.view.animation.OvershootInterpolator;
import android.animation.LayoutTransition;
import android.animation.ValueAnimator;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.HorizontalScrollView;
import android.widget.ImageButton;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;
import android.window.OnBackInvokedDispatcher;

import java.io.File;
import java.io.IOException;
import java.time.LocalDate;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.RejectedExecutionException;

public final class MainActivity extends Activity {
    private static final int THUMBNAIL_CACHE_SIZE = (int) Math.max(24 * 1024 * 1024, Runtime.getRuntime().maxMemory() / 6);
    private static final ConcurrentHashMap<String, Bitmap> ACTION_ICON_CACHE = new ConcurrentHashMap<>();
    private static final LruCache<String, Bitmap> THUMBNAIL_CACHE = new LruCache<String, Bitmap>(THUMBNAIL_CACHE_SIZE) {
        @Override
        protected int sizeOf(String key, Bitmap bitmap) {
            return bitmap.getByteCount();
        }
    };
    private static final ExecutorService THUMBNAIL_EXECUTOR = Executors.newFixedThreadPool(3, runnable -> {
        Thread thread = new Thread(runnable, "thumb-decode");
        thread.setPriority(Thread.MIN_PRIORITY);
        return thread;
    });
    private volatile int onlinePrefetchVersion = 0;

    // ── 在线缩略图「整页调度器」────────────────────────────────────────────
    // 2026-09-20：在线列表一屏几百张卡片，旧实现每张卡片前 4 张图立刻发请求
    // （382 作品 → 1500+ 请求同时压进 4 线程池），手机端直接卡在「正在读取…」。
    // 现在整页只给固定「首发预算」，其余入队按节拍渐进放行，UI 先出骨架再补图。
    private static final int ONLINE_THUMB_BURST_BUDGET = 8;
    private static final int ONLINE_THUMB_DRAIN_STEP = 8;
    private static final long ONLINE_THUMB_DRAIN_INTERVAL_MS = 100L;
    // DSH-111：在线相册自动刷新。服务端 watchdog 60 秒轮询一遍作品目录，
    // 客户端 30 秒问一次「变了吗」，所以最快 30 秒、最慢 90 秒手机上就能看到新作品。
    private static final long ONLINE_AUTO_REFRESH_INTERVAL_MS = 30_000L;
    // 用户刚操作过（滚动/搜索/点按）就先让路，等下一轮再刷，免得列表被拽回去
    private static final long AUTO_REFRESH_QUIET_MS = 8_000L;
    private static final long OPEN_PC_FOLDER_HOLD_MS = 1500L;
    private final ArrayDeque<Runnable> onlineThumbPending = new ArrayDeque<>();
    private int onlineThumbBurst = ONLINE_THUMB_BURST_BUDGET;
    private boolean onlineThumbDraining = false;
    private final Set<String> pendingTrashIds = Collections.synchronizedSet(new HashSet<>());
    private static final String PREFS = "device_share";
    private static final String PREF_TREE_URI = "libraryTreeUri";
    private static final String PREF_TREE_NAME = "libraryTreeName";
    private static final String PREF_IS_ONLINE_MODE = "is_online_mode";
    private static final String PREF_SOURCE_MODE = "active_source_mode_v2";
    private static final int SOURCE_LOCAL = 0;
    private static final int SOURCE_ONLINE = 1;
    private static final int SOURCE_GALLERY = 2;
    // DSH-109：在线相册列表排序键（与 services/online_gallery_service.py SORT_KEYS 对齐）
    private static final String PREF_ONLINE_SORT_KEY = "online_sort_key";
    private static final String DEFAULT_ONLINE_SORT = "time_desc";
    // 视图切换（图标 / 列表 / 对比）
    private static final String PREF_ONLINE_VIEW_MODE = "online_view_mode";
    private static final String DEFAULT_ONLINE_VIEW_MODE = "grid";
    // 多选标签筛选（季节标签 + 流量标签）
    private static final String PREF_ONLINE_FILTER_SEASONS = "online_filter_seasons";
    private static final String PREF_ONLINE_FILTER_FLOWS = "online_filter_flows";
    // 视频分享默认把当前封面叠进第 1 帧（路线 C：用户可随时切换回「存相册 + 发原视频」）
    private static final String PREF_VIDEO_SHARE_EMBED_COVER = "video_share_embed_cover";
    private static final int REQUEST_TREE = 61;
    private static final int REQUEST_LEGACY_STORAGE = 62;
    public static volatile boolean isVisible;

    static String formatDisplayTitle(String rawTitle) {
        if (rawTitle == null) return "";
        String clean = rawTitle.trim();
        boolean changed = true;
        while (changed) {
            String prev = clean;
            clean = clean.replaceFirst("^\\d{8}[_\\-]\\d{6}[_\\-]?", "");
            clean = clean.replaceFirst("^\\d{8}[_\\-]?", "");
            clean = clean.replaceFirst("^(在线GPT|本地GPT|网页CDP|CodexAPI|Codex|CDP|制作中|待补全|成品)[_\\-]?", "");
            clean = clean.replaceFirst("^[（\\(\\[【\\_\\-\\s]+", "");
            clean = clean.replaceFirst("[\\)\\]】\\_\\-\\s]+$", "");
            clean = clean.replace("[转]", "");
            clean = clean.replaceAll("[\\(（]?_{0,3}COPY_FORMAT_\\d+_{0,3}[\\)）]?", "");
            clean = clean.replaceAll("<{1,3}COPY_FORMAT:\\d+>{1,3}", "");
            clean = clean.trim();
            changed = !clean.equals(prev);
        }
        return clean.isEmpty() ? rawTitle : clean;
    }

    static String extractTimestampBadge(String rawTitle) {
        if (rawTitle == null) return "";
        java.util.regex.Matcher m = java.util.regex.Pattern.compile("^(\\d{4})(\\d{2})(\\d{2})_(\\d{2})(\\d{2})").matcher(rawTitle);
        if (m.find()) {
            return m.group(2) + "-" + m.group(3) + " " + m.group(4) + ":" + m.group(5);
        }
        java.util.regex.Matcher mDate = java.util.regex.Pattern.compile("^(\\d{4})(\\d{2})(\\d{2})").matcher(rawTitle);
        if (mDate.find()) {
            return mDate.group(2) + "-" + mDate.group(3);
        }
        return "";
    }

    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private LinearLayout worksContainer;
    private LinearLayout titleCluster;
    private LinearLayout statusRow;
    private TextView statusText;
    private boolean onlineNeedsApproval;
    private boolean pendingApprovalPromptOnSwitch;
    private TextView liveStatusPill;
    private com.zwm.livecore.LiveQuickMenu liveQuickMenu;
    private LinearLayout collapsibleHeader;
    private int collapsibleHeaderExpandedHeight = 0;
    private boolean workHeaderCollapsed = false;
    private boolean isAnimatingWorkHeader = false;
    private ValueAnimator workHeaderAnimator;
    private ImageButton leftModeButton;
    private ImageButton rightModeButton;
    private ImageButton modeButton;
    private TextView headingText;
    private TextView scannedCountText;
    private TextView footerNote;
    private ImageButton quickTrashButton;
    private boolean showingTrash;
    private boolean fileMode;
    private Uri fileTree;
    private final ArrayDeque<String> filePath = new ArrayDeque<>();
    private boolean initialFolderPromptShown;
    private final LinkedHashSet<String> selectedWorkIds = new LinkedHashSet<>();
    /** Last complete list rendered on the UI; selection changes must not rescan the library. */
    private List<WorkLibrary.WorkEntry> renderedWorks = new ArrayList<>();
    private String selectedCategory = WorkCategory.ALL;
    private LinearLayout categoryBar;
    private FrameLayout categorySelector;
    private HorizontalScrollView categoryScrollView;
    private SpringScrollView contentScroll;
    private LinearLayout refreshIndicator;
    private ProgressBar refreshSpinner;
    private TextView refreshIndicatorText;
    private final Handler uiHandler = new Handler(Looper.getMainLooper());
    private final Runnable refreshOnGalleryNetworkChange = () -> {
        if (isVisible && this.isOnlineMode && !this.showingOnlineRecycle) refreshOnlineWorks(false);
    };
    private final android.net.ConnectivityManager.NetworkCallback galleryNetworkCallback =
            new android.net.ConnectivityManager.NetworkCallback() {
        @Override public void onAvailable(android.net.Network network) { scheduleGalleryNetworkRefresh(); }
        @Override public void onLost(android.net.Network network) { scheduleGalleryNetworkRefresh(); }
    };

    private void scheduleGalleryNetworkRefresh() {
        uiHandler.removeCallbacks(refreshOnGalleryNetworkChange);
        uiHandler.postDelayed(refreshOnGalleryNetworkChange, 600);
    }
    private boolean updateReadyPromptShown;
    private final Map<String, Button> categoryButtons = new LinkedHashMap<>();
    private final Map<String, String> categoryLabels = new LinkedHashMap<>();
    private LinearLayout searchBar;
    private EditText searchInput;
    private ImageView clearSearchButton;
    // DSH-109：搜索框右侧排序按钮（PopupMenu 弹出 6 种排序）
    private Button sortKeyButton;
    private String currentSortKey = DEFAULT_ONLINE_SORT;
    // 视图切换（图标 / 列表 / 对比）
    private Button viewModeButton;
    private String currentViewMode = DEFAULT_ONLINE_VIEW_MODE;
    // 多选标签筛选（通用多维联动 + 分一级目录独立记忆）
    private Button filterButton;
    private final Set<String> selectedSeasons = new HashSet<>();
    private final Set<String> selectedFlowTypes = new HashSet<>();
    private OnlineFilterState.MemoryStore onlineFilterMemory = new OnlineFilterState.MemoryStore();
    private OnlineGalleryClient.FilterOptionsResult lastFilterOptions = null;
    private int lastRenderedOnlineCategoryTotal = 0;
    private LinearLayout activeFilterBarContainer;
    private LinearLayout activeFilterChipsRow;
    private int lastThemeMode = -1;
    private int lastThemeStyle = -1;
    private long lastRemoteViewStateUpdatedAt = 0L;
    // DSH-111：在线相册自动刷新（页面可见时周期探测，服务端有变化才真刷列表）
    private Runnable onlineAutoRefreshRunnable;
    private volatile long lastUserTouchMs = 0L;
    private String lastServerFingerprint = null;
    private String searchQuery = "";
    private OnlineGalleryClient onlineClient;
    private boolean isOnlineMode = false;
    private int activeSourceMode = SOURCE_LOCAL;
    private boolean enteredTrashFromOnline = false;
    private com.zwm.livecore.SlidingGlassBar modeSlidingBar;
    private PhoneGalleryPane phoneGalleryPane;
    private OnlineGalleryClient.CategoriesResult lastCategoriesResult;
    /** 当前 onlineWorks 是否来自磁盘快照（用于状态栏标注「本地快照」） */
    private boolean onlineListFromSnapshot = false;
    /** 磁盘快照的落盘时间（0 = 非快照来源） */
    private long onlineSnapshotAtMs = 0L;
    private final List<OnlineWorkEntry> onlineWorks = new ArrayList<>();
    private String selectedOnlineCategory = WorkCategory.ALL;
    private final Map<String, Button> onlineCategoryButtons = new LinkedHashMap<>();
    private final Map<String, String> onlineCategoryLabels = new LinkedHashMap<>();
    private int onlinePageLimit = 30;
    /** DSH-188：上次生效的筛选指纹，用来判断「筛选条件是否真的变了」。 */
    private String lastOnlineFilterSignature = "";
    private final List<OnlineWorkEntry> currentOnlineFilteredEntries = new ArrayList<>();
    /** DSH-194：当前已渲染进容器里的在线卡片数（增量追加的锚点） */
    private int renderedOnlineCardCount = 0;
    /** DSH-194：自动加载更多的重入保护（一次追加未完成前不再触发） */
    private boolean onlineAutoLoadingMore = false;
    /** DSH-194：渲染代际 —— 全量重建（筛选/刷新）后作废在途的分帧追加 */
    private int onlineRenderGeneration = 0;
    /** DSH-194：「加载更多」按钮的 tag，用于在容器尾部定位它 */
    private static final String TAG_ONLINE_LOAD_MORE = "online_load_more";
    /** DSH-194：worksContainer 的 LayoutTransition 真源（分帧渲染期间临时禁用，完成后恢复） */
    private LayoutTransition worksContainerTransition = null;
    /** DSH-194：大列表全量渲染的首屏同步卡片数 / 后续每帧流式补齐数 */
    private static final int ONLINE_FIRST_SCREEN_COUNT = 30;
    private static final int ONLINE_RENDER_CHUNK = 12;
    /**
     * DSH-194：卡片 → 其全部在线缩略图 ImageView 的平铺索引。
     * 建卡时一次性收集（离线径），滚动期回收只做数组遍历，
     * 避免每 250ms 递归爬 ~2700 个视图把 UI 线程压垮（实测稳态 50 分位 20ms 的元凶）。
     */
    private final java.util.IdentityHashMap<View, List<ImageView>> onlineCardThumbIndex = new java.util.IdentityHashMap<>();

    // ---- 在线回收站（电脑端 45835）：已使用 / 已标记垃圾 双 Tab ----
    /** 是否正停靠在「在线回收站」页面（与本地回收站 showingTrash 互斥） */
    private boolean showingOnlineRecycle = false;
    /** 当前 Tab：sent=已使用（_已发送） / garbage=已标记垃圾（_垃圾作品） */
    private String onlineRecycleTab = "sent";
    private int onlineRecycleSentCount = 0;
    private int onlineRecycleGarbageCount = 0;
    private final List<OnlineWorkEntry> onlineRecycleWorks = new ArrayList<>();
    private LinearLayout onlineRecycleTabBar;
    private Button onlineRecycleSentTabButton;
    private Button onlineRecycleGarbageTabButton;
    private int onlineRecyclePageLimit = 30;

    // ---- 手机本地回收站双 Tab（已删除 / 已标记垃圾）：与在线回收站双 Tab 结构 1:1 对齐 ----
    /** 本地回收站当前 Tab：deleted=已删除（未写垃圾备注） / garbage=已标记垃圾（garbageRemark 非空） */
    private String localTrashTab = "deleted";
    private int localTrashDeletedCount = 0;
    private int localTrashGarbageCount = 0;
    private boolean clearingTrash = false;
    private LinearLayout localTrashTabBar;
    private Button localTrashDeletedTabButton;
    private Button localTrashGarbageTabButton;

    static boolean matchesSearchTokens(String name, String folder, String[] tokens) {
        if (tokens == null || tokens.length == 0) return true;
        String cleanName = name != null ? name.toLowerCase(Locale.ROOT) : "";
        String cleanFolder = folder != null ? folder.toLowerCase(Locale.ROOT) : "";
        for (String token : tokens) {
            if (token == null || token.isEmpty()) continue;
            String lowerToken = token.toLowerCase(Locale.ROOT);
            boolean inName = cleanName.contains(lowerToken);
            boolean inFolder = cleanFolder.contains(lowerToken);
            if (!inName && !inFolder) {
                return false;
            }
        }
        return true;
    }

    static void clearThumbnailCache() {
        THUMBNAIL_CACHE.evictAll();
    }

    static String normalizeSeasonLabel(String raw, String fallbackText) {
        if (raw != null) {
            String trimmed = raw.trim();
            if (!trimmed.isEmpty()) {
                String low = trimmed.toLowerCase(java.util.Locale.ROOT);
                if ("winter".equals(low) || "冬".equals(low) || "冬季".equals(low)) return "冬季";
                if ("autumn".equals(low) || "fall".equals(low) || "秋".equals(low) || "秋季".equals(low)) return "秋季";
                if ("summer".equals(low) || "夏".equals(low) || "夏季".equals(low)) return "夏季";
                if ("spring".equals(low) || "春".equals(low) || "春季".equals(low)) return "春季";
                if ("all".equals(low) || "all_season".equals(low) || "all-season".equals(low)
                        || "allseason".equals(low) || "general".equals(low)
                        || "四季".equals(low) || "四季通用".equals(low)) return "四季通用";
                return trimmed;
            }
        }
        return inferWorkSeason(fallbackText);
    }

    private void hideKeyboard(View view) {
        if (view == null) return;
        InputMethodManager imm = (InputMethodManager) getSystemService(Context.INPUT_METHOD_SERVICE);
        if (imm != null) {
            imm.hideSoftInputFromWindow(view.getWindowToken(), 0);
        }
    }

    private final BroadcastReceiver receiver = new BroadcastReceiver() {
        @Override public void onReceive(Context context, Intent intent) {
            if (OnlineService.ACTION_TASK_READY.equals(intent.getAction())) {
                if (fileMode) refreshFiles();
                else refreshWorks();
                String workId = intent.getStringExtra(OnlineService.EXTRA_AUTO_SHARE_WORK_ID);
                if (workId != null && !workId.isEmpty()) {
                    startActivity(new Intent(MainActivity.this, ShareActivity.class)
                            .putExtra(ShareActivity.EXTRA_WORK_ID, workId));
                }
            }
            if (OnlineService.ACTION_STATUS.equals(intent.getAction())) {
                String message = intent.getStringExtra("message");
                if (message != null && !isOnlineMode) statusText.setText(message);
            }
            if (UpdateDownloadReceiver.ACTION_UPDATE_READY.equals(intent.getAction())
                    && !updateReadyPromptShown) {
                updateReadyPromptShown = UpdateChecker.showReadyInstallPrompt(MainActivity.this);
            }
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        ThemePalette.applySystemBarAppearance(this);
        android.os.StrictMode.setThreadPolicy(new android.os.StrictMode.ThreadPolicy.Builder().permitAll().build());
        SharedPreferences sp = getSharedPreferences(PREFS, MODE_PRIVATE);
        if (sp.contains(PREF_SOURCE_MODE)) {
            activeSourceMode = sp.getInt(PREF_SOURCE_MODE, SOURCE_LOCAL);
        } else {
            activeSourceMode = sp.getBoolean(PREF_IS_ONLINE_MODE, false) ? SOURCE_ONLINE : SOURCE_LOCAL;
        }
        isOnlineMode = (activeSourceMode == SOURCE_ONLINE);
        onlineClient = new OnlineGalleryClient(this);
        liveQuickMenu = new com.zwm.livecore.LiveQuickMenu(this);
        ensureDeviceId();
        setContentView(ScreenInsets.protect(buildUi()));
        // 恢复上次的在线模式时，立刻开始接收电脑端信标（无需扫描即可拿到地址）
        if (activeSourceMode == SOURCE_GALLERY) {
            applyPhoneGallerySurface(true);
        } else if (isOnlineMode) {
            startOnlineBeaconListener();
        }
        startReceiver();
        requestLegacyStoragePermission();
        if (Build.VERSION.SDK_INT >= 33) Api33Back.register(this);
        UpdateChecker.checkOnLaunch(this);
        DiagnosticLog.write(this, "app_open", "album main opened");
        submitToWorker(() -> GalleryShareBridge.cleanupPreviousDays(this, LocalDate.now()));
        // 本地读取在线列表快照；网络列表请求只在在线页面可见时发起，避免冷启动重复请求。
        primeOnlineWorksInBackground();
        getWindow().getDecorView().post(() -> {
            if (activeSourceMode == SOURCE_LOCAL) {
                showInitialFolderPromptIfNeeded();
            }
        });
    }

    @Override
    protected void onStart() {
        super.onStart();
        isVisible = true;
        IntentFilter filter = new IntentFilter();
        filter.addAction(OnlineService.ACTION_TASK_READY);
        filter.addAction(OnlineService.ACTION_STATUS);
        filter.addAction(UpdateDownloadReceiver.ACTION_UPDATE_READY);
        if (Build.VERSION.SDK_INT >= 33) registerReceiver(receiver, filter, Context.RECEIVER_NOT_EXPORTED);
        else registerLegacyReceiver(filter);
        if (activeSourceMode == SOURCE_GALLERY) {
            if (phoneGalleryPane != null) phoneGalleryPane.onShown();
        } else if (isOnlineMode) {
            startOnlineBeaconListener();   // 回到前台重新开始接收电脑信标
            refreshOnlineWorks(false);
            startOnlineAutoRefresh();      // DSH-111：前台期间周期探测，有新作品自动出现
        } else if (fileMode) {
            openSelectedTreeForBrowsing(false);
        } else if (getSharedPreferences(PREFS, MODE_PRIVATE).getString(PREF_TREE_URI, "").isEmpty()) {
            refreshWorks();
        } else {
            importSelectedTree(false);
        }
        android.net.ConnectivityManager manager = getSystemService(android.net.ConnectivityManager.class);
        if (manager != null) manager.registerNetworkCallback(new android.net.NetworkRequest.Builder()
                .addCapability(android.net.NetworkCapabilities.NET_CAPABILITY_INTERNET).build(), galleryNetworkCallback);
    }

    @SuppressWarnings("UnspecifiedRegisterReceiverFlag")
    private void registerLegacyReceiver(IntentFilter filter) { registerReceiver(receiver, filter); }

    @Override
    protected void onStop() {
        if (liveQuickMenu != null) liveQuickMenu.close();
        isVisible = false;
        stopOnlineAutoRefresh();           // DSH-111：退后台立刻停表，不在后台空转耗电
        uiHandler.removeCallbacks(refreshOnGalleryNetworkChange);
        android.net.ConnectivityManager manager = getSystemService(android.net.ConnectivityManager.class);
        if (manager != null) {
            try { manager.unregisterNetworkCallback(galleryNetworkCallback); } catch (IllegalArgumentException ignored) {}
        }
        onlineClient.stopBeaconListener();   // 退到后台停掉信标监听，回到前台会重新开启
        try { unregisterReceiver(receiver); } catch (IllegalArgumentException ignored) { }
        super.onStop();
    }

    @Override
    protected void onDestroy() {
        if (liveQuickMenu != null) liveQuickMenu.close();
        if (workHeaderAnimator != null) {
            workHeaderAnimator.cancel();
            workHeaderAnimator = null;
        }
        onlineClient.stopBeaconListener();
        if (phoneGalleryPane != null) phoneGalleryPane.destroy();
        worker.shutdownNow();
        super.onDestroy();
    }

    @Override
    @SuppressLint("GestureBackNavigation")
    public void onBackPressed() {
        handleBack();
    }

    private void handleBack() {
        if (liveQuickMenu != null && liveQuickMenu.close()) return;
        if (activeSourceMode == SOURCE_GALLERY) {
            if (phoneGalleryPane != null && phoneGalleryPane.handleBack()) return;
            switchToLocalMode();
            return;
        }
        if (searchQuery != null && !searchQuery.isEmpty()) {
            if (searchInput != null) {
                searchInput.setText("");
            }
            searchQuery = "";
            hideKeyboard(searchInput);
            if (searchInput != null) searchInput.clearFocus();
            if (isOnlineMode) {
                applyOnlineCategoryFilter(selectedOnlineCategory);
            } else {
                applyCategoryFilter(selectedCategory);
            }
            return;
        }
        if (!selectedWorkIds.isEmpty()) {
            selectedWorkIds.clear();
            quickTrashButton.setVisibility(View.GONE);
            refreshWorks();
            return;
        }
        if (showingOnlineRecycle) {
            showWorks();
            return;
        }
        if (showingTrash) {
            showWorks();
            return;
        }
        if (isOnlineMode) {
            switchToLocalMode();
            return;
        }
        if (fileMode) {
            if (filePath.size() > 1) {
                filePath.pop();
                refreshFiles();
            } else {
                showWorksMode();
            }
            return;
        }
        finish();
    }

    private static final class Api33Back {
        @TargetApi(33)
        static void register(MainActivity activity) {
            activity.getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                    OnBackInvokedDispatcher.PRIORITY_DEFAULT, activity::handleBack);
        }
    }

    private View buildUi() {
        int pad = dp(18);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(pad, dp(8), pad, dp(36));
        root.setBackgroundColor(ThemePalette.getBgPrimary(this));
        root.setClipChildren(false);
        root.setClipToPadding(false);

        LinearLayout titleRow = new LinearLayout(this);
        titleRow.setOrientation(LinearLayout.HORIZONTAL);
        titleRow.setGravity(Gravity.CENTER_VERTICAL);
        titleRow.setPadding(dp(10), dp(10), dp(10), dp(4));
        titleRow.setBackgroundColor(ThemePalette.getBgPrimary(this));
        titleCluster = new LinearLayout(this);
        titleCluster.setOrientation(LinearLayout.HORIZONTAL);
        titleCluster.setGravity(Gravity.CENTER_VERTICAL);
        titleCluster.setVisibility(View.GONE);
        headingText = text("", 16, true);
        headingText.setSingleLine(true);
        headingText.setAutoSizeTextTypeUniformWithConfiguration(13, 18, 1,
                android.util.TypedValue.COMPLEX_UNIT_SP);
        headingText.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {}
            @Override public void afterTextChanged(Editable s) {
                updateTitleClusterVisibility();
            }
        });
        titleCluster.addView(headingText, new LinearLayout.LayoutParams(-2, -2));
        scannedCountText = text("", 12, true);
        scannedCountText.setSingleLine(true);
        scannedCountText.setTextColor(ThemePalette.getBrandLightText(this));
        scannedCountText.setGravity(Gravity.CENTER);
        scannedCountText.setBackground(round(ThemePalette.getBrandLightBg(this), 14));
        scannedCountText.setPadding(dp(5), dp(5), dp(5), dp(5));
        scannedCountText.setVisibility(View.GONE);

        // 顶部 3 模式直切滑块胶囊（FlClash 玻璃滑块，支持点击与左右滑动）：💻 电脑在线 | 📱 手机本地库 | 🖼️ 手机相册
        modeSlidingBar = new com.zwm.livecore.SlidingGlassBar(this, false);
        modeSlidingBar.setSegments(new com.zwm.livecore.SlidingGlassBar.Segment[]{
                new com.zwm.livecore.SlidingGlassBar.Segment("", "电脑在线作品（长按配服务器）", getDrawable(R.drawable.ic_mode_pc), false, false),
                new com.zwm.livecore.SlidingGlassBar.Segment("", "手机本地作品库", getDrawable(R.drawable.ic_mode_phone), false, false),
                new com.zwm.livecore.SlidingGlassBar.Segment("", "手机相册（本地图片与实况工坊）", getDrawable(R.drawable.ic_mode_gallery), false, false)
        }, activeSourceMode == SOURCE_ONLINE ? 0 : (activeSourceMode == SOURCE_GALLERY ? 2 : 1));
        modeSlidingBar.setOnSegmentSelectedListener((idx, fromScrub) -> {
            int nextMode = idx == 0 ? SOURCE_ONLINE : (idx == 2 ? SOURCE_GALLERY : SOURCE_LOCAL);
            if (fromScrub && nextMode == activeSourceMode) return;
            selectSourceMode(nextMode);
        });
        modeSlidingBar.setOnSegmentLongPressListener(idx -> {
            if (idx == 0) {
                showOnlineStatusOrConfigDialog();
                return true;
            }
            return false;
        });
        updateSourceModeButtonStyle();
        titleRow.addView(modeSlidingBar, new LinearLayout.LayoutParams(-2, dp(40)));

        titleRow.addView(new View(this), new LinearLayout.LayoutParams(0, 1, 1f));

        modeButton = compactToolbarButton(R.drawable.ic_file_folder, "文件浏览");
        modeButton.setVisibility(isOnlineMode ? View.GONE : View.VISIBLE);
        modeButton.setOnClickListener(v -> {
            if (fileMode) {
                showWorksMode();
            } else {
                showFileMode();
            }
        });
        LinearLayout topActions = new LinearLayout(this);
        topActions.setGravity(Gravity.CENTER_VERTICAL);
        topActions.setBackground(round(ThemePalette.getPillBg(this), 22));
        titleRow.addView(topActions, new LinearLayout.LayoutParams(-2, -2));
        ImageButton transfer = compactToolbarButton(R.drawable.ic_album_transfer, "传送文件");
        transfer.setOnClickListener(v -> {
            toast("文件传输");
            startActivity(new Intent(this, TransferActivity.class));
        });
        topActions.addView(transfer, compactIconParams(false));

        leftModeButton = compactToolbarButton(R.drawable.ic_album_refresh, "刷新作品");
        leftModeButton.setVisibility(View.GONE);
        leftModeButton.setOnClickListener(v -> {
            if (activeSourceMode == SOURCE_GALLERY) {
                if (phoneGalleryPane != null) phoneGalleryPane.refresh();
                toast("正在刷新本机相册");
            } else if (fileMode) {
                refreshFiles();
                toast("正在刷新文件");
            } else if (showingOnlineRecycle || showingTrash) {
                showWorks();
            } else if (isOnlineMode) {
                toast("正在刷新电脑作品…");
                refreshOnlineWorks(true);
            } else {
                toast("正在刷新作品");
                importSelectedTree(true);
            }
        });
        rightModeButton = compactToolbarButton(R.drawable.ic_album_trash, "回收站");
        rightModeButton.setVisibility(View.VISIBLE);
        rightModeButton.setOnClickListener(v -> {
            if (activeSourceMode == SOURCE_GALLERY) {
                selectSourceMode(SOURCE_LOCAL);
                showTrash();
            } else if (fileMode) {
                leaveFileMode();
                toast("回收站");
                showTrash();
            } else if (showingOnlineRecycle) {
                toast("正在刷新在线回收站…");
                loadOnlineRecycle(onlineRecycleTab, true);
            } else if (showingTrash) {
                confirmClearTrash();
            } else if (isOnlineMode) {
                toast("电脑端回收站（_已发送）");
                showOnlineRecycle("sent");
            } else {
                toast("回收站");
                showTrash();
            }
        });
        topActions.addView(rightModeButton, compactIconParams(false));
        ImageButton settings = compactToolbarButton(R.drawable.ic_album_settings, "设置");
        settings.setOnClickListener(v -> {
            toast("设置");
            startActivity(new Intent(this, SettingsActivity.class));
        });
        topActions.addView(settings, compactIconParams(false));
        categoryBar = new LinearLayout(this);
        categoryBar.setOrientation(LinearLayout.HORIZONTAL);
        categoryBar.setGravity(Gravity.CENTER_VERTICAL);
        categoryBar.setClipChildren(false);
        categoryBar.setPadding(dp(2), 0, dp(2), 0);

        categoryScrollView = new HorizontalScrollView(this);
        categoryScrollView.setHorizontalScrollBarEnabled(false);
        categoryScrollView.setOverScrollMode(View.OVER_SCROLL_NEVER);
        categoryScrollView.setClipChildren(false);
        categoryScrollView.setClipToPadding(false);
        categoryScrollView.addView(categoryBar, new FrameLayout.LayoutParams(-2, -2));

        categorySelector = new FrameLayout(this);
        categorySelector.setClipChildren(false);
        categorySelector.setClipToPadding(false);
        categorySelector.addView(categoryScrollView, new FrameLayout.LayoutParams(-1, -2));

        searchBar = new LinearLayout(this);
        searchBar.setOrientation(LinearLayout.HORIZONTAL);
        searchBar.setGravity(Gravity.CENTER_VERTICAL);
        searchBar.setMinimumHeight(dp(38));
        searchBar.setBackground(round(ThemePalette.getCardBg(this), 12));
        searchBar.setPadding(dp(10), dp(4), dp(6), dp(4));

        ImageView searchIcon = new ImageView(this);
        searchIcon.setImageResource(R.drawable.ic_album_search);
        searchIcon.setImageTintList(ColorStateList.valueOf(ThemePalette.getTextSecondary(this)));
        LinearLayout.LayoutParams sIconParams = new LinearLayout.LayoutParams(dp(16), dp(16));
        sIconParams.setMargins(0, 0, dp(6), 0);
        searchBar.addView(searchIcon, sIconParams);

        searchInput = new EditText(this);
        searchInput.setHint(isOnlineMode ? "搜索标题/地点" : "搜索标题/文件夹");
        searchInput.setHintTextColor(ThemePalette.getTextMuted(this));
        searchInput.setTextColor(ThemePalette.getTextPrimary(this));
        searchInput.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
        searchInput.setBackground(null);
        searchInput.setSingleLine(true);
        searchInput.setEllipsize(TextUtils.TruncateAt.END);
        searchInput.setImeOptions(EditorInfo.IME_ACTION_SEARCH);
        searchInput.setIncludeFontPadding(false);
        searchInput.setPadding(0, dp(2), 0, dp(2));
        searchInput.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {
                noteUserTouch();   // DSH-111：正在打字搜索，先别自动刷新
                String newQuery = s != null ? s.toString().trim() : "";
                clearSearchButton.setVisibility(newQuery.isEmpty() ? View.GONE : View.VISIBLE);
                if (!newQuery.equals(searchQuery)) {
                    searchQuery = newQuery;
                    if (isOnlineMode) {
                        applyOnlineCategoryFilter(selectedOnlineCategory);
                    } else {
                        applyCategoryFilter(selectedCategory);
                    }
                }
            }
            @Override public void afterTextChanged(Editable s) {}
        });
        searchInput.setOnEditorActionListener((v, actionId, event) -> {
            if (actionId == EditorInfo.IME_ACTION_SEARCH || actionId == EditorInfo.IME_ACTION_DONE) {
                hideKeyboard(searchInput);
                searchInput.clearFocus();
                return true;
            }
            return false;
        });
        LinearLayout.LayoutParams sInputParams = new LinearLayout.LayoutParams(0, -2, 1);
        searchBar.addView(searchInput, sInputParams);

        clearSearchButton = new ImageView(this);
        clearSearchButton.setImageResource(R.drawable.ic_album_clear);
        clearSearchButton.setImageTintList(ColorStateList.valueOf(ThemePalette.getTextMuted(MainActivity.this)));
        clearSearchButton.setVisibility(View.GONE);
        clearSearchButton.setPadding(dp(6), dp(6), dp(6), dp(6));
        clearSearchButton.setContentDescription("清空搜索");
        clearSearchButton.setOnClickListener(v -> {
            searchInput.setText("");
            searchQuery = "";
            hideKeyboard(searchInput);
            searchInput.clearFocus();
            if (isOnlineMode) {
                applyOnlineCategoryFilter(selectedOnlineCategory);
            } else {
                applyCategoryFilter(selectedCategory);
            }
        });
        LinearLayout.LayoutParams sClearParams = new LinearLayout.LayoutParams(dp(32), dp(32));
        searchBar.addView(clearSearchButton, sClearParams);

        // ---- 恢复保存的多选标签筛选条件（季节 + 场景 + 分一级目录多维独立记忆） ----
        Set<String> savedSeasons = getSharedPreferences(PREFS, MODE_PRIVATE)
                .getStringSet(PREF_ONLINE_FILTER_SEASONS, null);
        if (savedSeasons != null) selectedSeasons.addAll(savedSeasons);
        Set<String> savedFlows = getSharedPreferences(PREFS, MODE_PRIVATE)
                .getStringSet(PREF_ONLINE_FILTER_FLOWS, null);
        if (savedFlows != null) selectedFlowTypes.addAll(savedFlows);
        String savedMultiMem = getSharedPreferences(PREFS, MODE_PRIVATE)
                .getString(OnlineFilterState.PREF_MEMORY_KEY, "");
        onlineFilterMemory = OnlineFilterState.MemoryStore.fromJson(savedMultiMem);
        if ((savedMultiMem == null || savedMultiMem.trim().isEmpty())
                && (!selectedSeasons.isEmpty() || !selectedFlowTypes.isEmpty())) {
            OnlineFilterState.CategoryFilterState allSlot = onlineFilterMemory.getOrCreate(WorkCategory.ALL);
            allSlot.seasons.addAll(selectedSeasons);
            allSlot.flowTypes.addAll(selectedFlowTypes);
            persistOnlineFilterMemory();
            selectedSeasons.clear();
            selectedFlowTypes.clear();
            getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                    .remove(PREF_ONLINE_FILTER_SEASONS)
                    .remove(PREF_ONLINE_FILTER_FLOWS)
                    .apply();
        }
        OnlineFilterState.CategoryFilterState initSlot = onlineFilterMemory.getOrCreate(selectedOnlineCategory);
        if (!initSlot.autoMemory) initSlot.clearFilters();

        // ---- 1. 视图切换按钮（紧凑嵌入式，支持点击与长按滑选） ----
        currentViewMode = getSharedPreferences(PREFS, MODE_PRIVATE)
                .getString(PREF_ONLINE_VIEW_MODE, DEFAULT_ONLINE_VIEW_MODE);
        viewModeButton = new Button(this);
        viewModeButton.setContentDescription("视图切换 (图标/列表/对比)");
        updateViewModeButtonStyle();
        LinearLayout.LayoutParams sViewModeParams = new LinearLayout.LayoutParams(
                -2, dp(25));
        viewModeButton.setMinWidth(dp(44));
        sViewModeParams.setMargins(dp(2), 0, dp(2), 0);
        liveQuickMenu.attachTapAndHold(viewModeButton, this::showViewModeMenu);
        searchBar.addView(viewModeButton, sViewModeParams);

        // ---- 2. 筛选按钮（春夏秋冬季节 + 流量场景多选，选中显示「筛选(N)」且翡翠绿高亮） ----
        filterButton = new Button(this);
        filterButton.setContentDescription("作品标签筛选 (春夏秋冬/流量场景)");
        updateFilterButtonStyle();
        LinearLayout.LayoutParams sFilterParams = new LinearLayout.LayoutParams(
                -2, dp(25));
        filterButton.setMinWidth(dp(46));
        sFilterParams.setMargins(dp(1), 0, dp(2), 0);
        filterButton.setOnClickListener(v -> showOnlineFilterDialog());
        searchBar.addView(filterButton, sFilterParams);

        // ---- 3. 排序按钮（紧凑嵌入式，支持点击与长按滑选） ----
        currentSortKey = getSharedPreferences(PREFS, MODE_PRIVATE)
                .getString(PREF_ONLINE_SORT_KEY, DEFAULT_ONLINE_SORT);
        sortKeyButton = new Button(this);
        sortKeyButton.setContentDescription("排序方式（DSH-109）");
        updateSortKeyButtonStyle();
        LinearLayout.LayoutParams sSortParams = new LinearLayout.LayoutParams(
                -2, dp(25));
        sortKeyButton.setMinWidth(dp(44));
        sSortParams.setMargins(dp(1), 0, dp(1), 0);
        liveQuickMenu.attachTapAndHold(sortKeyButton, this::showSortKeyMenu);
        searchBar.addView(sortKeyButton, sSortParams);

        // ---- 在线回收站双 Tab（已发送 / 已标记垃圾）：默认隐藏，点顶栏「回收站」才出现 ----
        onlineRecycleTabBar = new LinearLayout(this);
        onlineRecycleTabBar.setOrientation(LinearLayout.HORIZONTAL);
        onlineRecycleTabBar.setGravity(Gravity.CENTER_VERTICAL);
        onlineRecycleTabBar.setVisibility(View.GONE);
        onlineRecycleSentTabButton = recycleTabButton("已发送");
        onlineRecycleSentTabButton.setOnClickListener(v -> selectOnlineRecycleTab("sent"));
        onlineRecycleTabBar.addView(onlineRecycleSentTabButton, new LinearLayout.LayoutParams(0, dp(36), 1));
        onlineRecycleGarbageTabButton = recycleTabButton("已标记垃圾");
        onlineRecycleGarbageTabButton.setOnClickListener(v -> selectOnlineRecycleTab("garbage"));
        LinearLayout.LayoutParams garbageTabParams = new LinearLayout.LayoutParams(0, dp(36), 1);
        garbageTabParams.setMargins(dp(8), 0, 0, 0);
        onlineRecycleTabBar.addView(onlineRecycleGarbageTabButton, garbageTabParams);

        // ---- 手机本地回收站双 Tab（已删除 / 已标记垃圾）：与在线回收站同结构，默认隐藏 ----
        localTrashTabBar = new LinearLayout(this);
        localTrashTabBar.setOrientation(LinearLayout.HORIZONTAL);
        localTrashTabBar.setGravity(Gravity.CENTER_VERTICAL);
        localTrashTabBar.setVisibility(View.GONE);
        localTrashDeletedTabButton = recycleTabButton("已删除");
        localTrashDeletedTabButton.setOnClickListener(v -> selectLocalTrashTab("deleted"));
        localTrashTabBar.addView(localTrashDeletedTabButton, new LinearLayout.LayoutParams(0, dp(36), 1));
        localTrashGarbageTabButton = recycleTabButton("已标记垃圾");
        localTrashGarbageTabButton.setOnClickListener(v -> selectLocalTrashTab("garbage"));
        LinearLayout.LayoutParams localGarbageParams = new LinearLayout.LayoutParams(0, dp(36), 1);
        localGarbageParams.setMargins(dp(8), 0, 0, 0);
        localTrashTabBar.addView(localTrashGarbageTabButton, localGarbageParams);

        worksContainer = new LinearLayout(this);
        worksContainer.setClipChildren(false);
        worksContainer.setClipToPadding(false);
        worksContainer.setOrientation(LinearLayout.VERTICAL);
        worksContainer.setLayoutTransition(null);
        worksContainerTransition = null;
        root.addView(worksContainer);

        statusText = text("局域网接收已开启", 12, false);
        statusText.setTextColor(ThemePalette.getTextSecondary(MainActivity.this));
        statusText.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        statusText.setSingleLine(true);
        statusText.setEllipsize(TextUtils.TruncateAt.END);
        statusText.setPadding(dp(6), dp(4), dp(4), dp(4));
        statusText.setOnClickListener(view -> {
            if (!isOnlineMode || !onlineNeedsApproval) return;
            showApprovalRequestDialog();
        });
        statusText.setClickable(false);

        liveStatusPill = text("", 11, true);
        liveStatusPill.setSingleLine(true);
        liveStatusPill.setGravity(Gravity.CENTER);
        liveStatusPill.setPadding(dp(9), dp(6), dp(9), dp(6));
        liveStatusPill.setContentDescription("实况分享开关（单击开关，长按选动态效果）");
        liveStatusPill.setOnClickListener(v -> {
            boolean next = !OnlineService.isAutoLiveOnShareEnabled(MainActivity.this);
            OnlineService.setAutoLiveOnShareEnabled(MainActivity.this, next);
            refreshWorkLiveBadge();
        if (phoneGalleryPane != null) phoneGalleryPane.refreshLiveChip();
            toast(next
                    ? ("已开启分享自动转实况 · " + OnlineService.getAutoLiveMotionTitle(OnlineService.getAutoLiveMotionMode(MainActivity.this)))
                    : "已关闭分享自动转实况（将按原静图分享）");
        });
        if (liveQuickMenu == null) liveQuickMenu = new com.zwm.livecore.LiveQuickMenu(this);
        liveQuickMenu.attach(liveStatusPill, this::showQuickLiveModeDialog);

        statusRow = new LinearLayout(this);
        statusRow.setOrientation(LinearLayout.HORIZONTAL);
        statusRow.setGravity(Gravity.CENTER_VERTICAL);
        statusRow.addView(leftModeButton, compactIconParams(false));
        statusRow.addView(modeButton, compactIconParams(false));
        statusRow.addView(statusText, new LinearLayout.LayoutParams(0, -2, 1f));
        LinearLayout.LayoutParams livePillParams = new LinearLayout.LayoutParams(-2, -2);
        livePillParams.setMargins(dp(6), 0, 0, 0);
        statusRow.addView(liveStatusPill, livePillParams);
        refreshWorkLiveBadge();
        if (phoneGalleryPane != null) phoneGalleryPane.refreshLiveChip();
        // 【0.8.43 修】statusText 不再 add 到滚动 root 末尾（之前会被作品列表推到底部屏幕外），
        // 改为由 buildUi() 末尾的 frozenLayout.addView 统一加到 titleRow 之下，
        // 做真正的 sticky 顶部状态栏。

        footerNote = text("点平台按钮复制文案并唤起分享 · 长按可预览原图", 11, false);
        footerNote.setTextColor(ThemePalette.getTextMuted(MainActivity.this));
        footerNote.setGravity(Gravity.CENTER_HORIZONTAL);
        root.addView(footerNote, margins(0, dp(6), 0, dp(4)));

        contentScroll = new SpringScrollView(this);
        // DSH-194：滚动接近底部自动加载更多 —— 「随便划」不再被手动按钮截断；同时随列表上下滚动收放筛选栏
        contentScroll.setOnScrollChangeListener((v, scrollX, scrollY, oldScrollX, oldScrollY) -> {
            if (scrollY != oldScrollY) {
                maybeAutoLoadMoreOnline();
                maybeRecycleOffscreenOnlineThumbs();
                handleWorkScrollHeader(scrollY, oldScrollY);
            }
        });
        contentScroll.setSwipeListener(new SpringScrollView.SwipeListener() {
            @Override public void onSwipeLeft() {
                if (showingOnlineRecycle) selectOnlineRecycleTab("garbage");
                else if (showingTrash) selectLocalTrashTab("garbage");
                else if (isOnlineMode) switchToNextOnlineCategory();
                else switchToNextCategory();
            }
            @Override public void onSwipeRight() {
                if (showingOnlineRecycle) selectOnlineRecycleTab("sent");
                else if (showingTrash) selectLocalTrashTab("deleted");
                else if (isOnlineMode) switchToPreviousOnlineCategory();
                else switchToPreviousCategory();
            }
        });
        contentScroll.setPullRefreshListener(new SpringScrollView.PullRefreshListener() {
            @Override public void onPull(float progress, boolean ready) {
                showPullProgress(progress, ready);
            }

            @Override public void onRefresh() {
                beginVisibleRefresh();
                if (fileMode) refreshFiles();
                else if (showingOnlineRecycle) loadOnlineRecycle(onlineRecycleTab, true);
                else if (showingTrash) refreshWorks();
                else if (isOnlineMode) refreshOnlineWorks(true);
                else importSelectedTree(true);
            }

            @Override public void onReset() {
                if (refreshIndicator != null && refreshSpinner.getVisibility() != View.VISIBLE) {
                    refreshIndicator.animate().alpha(0f).setDuration(140).start();
                }
            }
        });
        final int dragSlopPx = android.view.ViewConfiguration.get(this).getScaledTouchSlop();
        final float[] scrollDragDownY = new float[]{Float.NaN};
        contentScroll.setOnTouchListener((v, event) -> {
            int action = event.getActionMasked();
            if (action == android.view.MotionEvent.ACTION_DOWN) {
                scrollDragDownY[0] = event.getY();
            } else if (action == android.view.MotionEvent.ACTION_MOVE) {
                if (!Float.isNaN(scrollDragDownY[0])
                        && Math.abs(event.getY() - scrollDragDownY[0]) > dragSlopPx
                        && searchInput != null && searchInput.isFocused()) {
                    hideKeyboard(searchInput);
                    searchInput.clearFocus();
                }
            } else if (action == android.view.MotionEvent.ACTION_UP
                    || action == android.view.MotionEvent.ACTION_CANCEL) {
                scrollDragDownY[0] = Float.NaN;
            }
            return false;
        });
        contentScroll.getViewTreeObserver().addOnScrollChangedListener(() -> {
            noteUserTouch();   // DSH-111：用户正在翻列表，自动刷新先等 8 秒
        });
        contentScroll.addView(root);
        FrameLayout contentFrame = new FrameLayout(this);
        refreshIndicator = new LinearLayout(this);
        refreshIndicator.setOrientation(LinearLayout.HORIZONTAL);
        refreshIndicator.setGravity(Gravity.CENTER);
        refreshIndicator.setAlpha(0f);
        refreshIndicator.setPadding(dp(12), dp(7), dp(12), dp(7));
        refreshIndicator.setBackground(round(ThemePalette.getCardBg(MainActivity.this), 16));
        refreshSpinner = new ProgressBar(this, null, android.R.attr.progressBarStyleSmall);
        refreshSpinner.setIndeterminateTintList(ColorStateList.valueOf(Color.rgb(16, 151, 99)));
        refreshSpinner.setVisibility(View.GONE);
        refreshIndicatorText = text("下拉刷新", 12, false);
        refreshIndicatorText.setTextColor(ThemePalette.getTextSecondary(MainActivity.this));
        refreshIndicator.addView(refreshSpinner, new LinearLayout.LayoutParams(dp(20), dp(20)));
        LinearLayout.LayoutParams refreshTextParams = new LinearLayout.LayoutParams(-2, -2);
        refreshTextParams.setMargins(dp(7), 0, 0, 0);
        refreshIndicator.addView(refreshIndicatorText, refreshTextParams);
        FrameLayout.LayoutParams refreshParams = new FrameLayout.LayoutParams(-2, dp(38),
                Gravity.TOP | Gravity.CENTER_HORIZONTAL);
        refreshParams.setMargins(0, dp(6), 0, 0);
        contentFrame.addView(refreshIndicator, refreshParams);
        contentFrame.addView(contentScroll, new FrameLayout.LayoutParams(-1, -1));
        phoneGalleryPane = new PhoneGalleryPane(this);
        phoneGalleryPane.getView().setVisibility(View.GONE);
        contentFrame.addView(phoneGalleryPane.getView(), new FrameLayout.LayoutParams(-1, -1));
        LinearLayout frozenLayout = new LinearLayout(this);
        frozenLayout.setOrientation(LinearLayout.VERTICAL);
        frozenLayout.setBackgroundColor(ThemePalette.getBgPrimary(this));
        frozenLayout.addView(titleRow, new LinearLayout.LayoutParams(-1, -2));
        LinearLayout.LayoutParams subTitleParams = new LinearLayout.LayoutParams(-1, -2);
        subTitleParams.setMargins(dp(12), dp(1), dp(12), dp(2));
        frozenLayout.addView(titleCluster, subTitleParams);
        // 【0.8.43 修】把 statusRow 提到顶栏下方做 sticky 状态栏：左侧状态 + 右侧轻巧 LIVE 胶囊。
        LinearLayout.LayoutParams statusBarParams = new LinearLayout.LayoutParams(-1, -2);
        statusBarParams.setMargins(dp(12), dp(2), dp(12), dp(4));
        frozenLayout.addView(statusRow, statusBarParams);
        LinearLayout.LayoutParams recycleTabParams = new LinearLayout.LayoutParams(-1, dp(40));
        recycleTabParams.setMargins(dp(12), 0, dp(12), dp(4));
        frozenLayout.addView(onlineRecycleTabBar, recycleTabParams);
        LinearLayout.LayoutParams localTrashTabParams = new LinearLayout.LayoutParams(-1, dp(40));
        localTrashTabParams.setMargins(dp(12), 0, dp(12), dp(4));
        frozenLayout.addView(localTrashTabBar, localTrashTabParams);

        collapsibleHeader = new LinearLayout(this);
        collapsibleHeader.setOrientation(LinearLayout.VERTICAL);
        collapsibleHeader.setClipChildren(true);
        collapsibleHeader.setClipToPadding(true);
        LinearLayout.LayoutParams categoryParams = new LinearLayout.LayoutParams(-1, -2);
        categoryParams.setMargins(dp(12), 0, dp(12), dp(4));
        collapsibleHeader.addView(categorySelector, categoryParams);
        // 【DSH-108】搜索框挪到分类按钮之下，与 iOS「分类文件夹之下才是搜索框」对齐
        LinearLayout.LayoutParams searchParams = new LinearLayout.LayoutParams(-1, dp(36));
        searchParams.setMargins(dp(12), 0, dp(12), dp(6));
        collapsibleHeader.addView(searchBar, searchParams);

        // 主界面已选条件胶囊条（无生效条件时自动隐藏，零占位）
        activeFilterBarContainer = new LinearLayout(this);
        activeFilterBarContainer.setOrientation(LinearLayout.HORIZONTAL);
        activeFilterBarContainer.setGravity(Gravity.CENTER_VERTICAL);
        activeFilterBarContainer.setVisibility(View.GONE);
        HorizontalScrollView activeChipsScroll = new HorizontalScrollView(this);
        activeChipsScroll.setHorizontalScrollBarEnabled(false);
        activeChipsScroll.setOverScrollMode(View.OVER_SCROLL_NEVER);
        activeFilterChipsRow = new LinearLayout(this);
        activeFilterChipsRow.setOrientation(LinearLayout.HORIZONTAL);
        activeFilterChipsRow.setGravity(Gravity.CENTER_VERTICAL);
        activeChipsScroll.addView(activeFilterChipsRow, new FrameLayout.LayoutParams(-2, -2));
        activeFilterBarContainer.addView(activeChipsScroll, new LinearLayout.LayoutParams(0, -2, 1));
        LinearLayout.LayoutParams chipBarParams = new LinearLayout.LayoutParams(-1, -2);
        chipBarParams.setMargins(dp(12), 0, dp(12), dp(6));
        collapsibleHeader.addView(activeFilterBarContainer, chipBarParams);
        frozenLayout.addView(collapsibleHeader, new LinearLayout.LayoutParams(-1, -2));
        frozenLayout.addView(contentFrame, new LinearLayout.LayoutParams(-1, 0, 1));
        FrameLayout frame = new FrameLayout(this);
        frame.addView(frozenLayout, new FrameLayout.LayoutParams(-1, -1));
        quickTrashButton = iconButton(R.drawable.ic_album_trash, "把选中的作品移到回收站");
        quickTrashButton.setImageTintList(ColorStateList.valueOf(Color.WHITE));
        quickTrashButton.setBackground(round(Color.rgb(188, 66, 60), 26));
        quickTrashButton.setVisibility(View.GONE);
        quickTrashButton.setOnClickListener(v -> confirmMoveSelectedToTrash());
        FrameLayout.LayoutParams quickParams = new FrameLayout.LayoutParams(dp(56), dp(56),
                Gravity.END | Gravity.BOTTOM);
        quickParams.setMargins(0, 0, dp(22), dp(24));
        frame.addView(quickTrashButton, quickParams);
        return frame;
    }

    private void showApprovalRequestDialog() {
        String hostLabel = onlineClient.getPairedHostName();
        if (hostLabel.isEmpty()) hostLabel = onlineClient.resolveBaseUrl();
        new AlertDialog.Builder(this, ThemePalette.dialogThemeRes(this))
                .setTitle("电脑相册未授权")
                .setMessage("尚未获得「" + hostLabel + "」的访问权限。\n\n"
                        + "点击「申请权限」后，请在对应电脑的「设备权限」中点「允许」；"
                        + "已授权过的电脑可随时切回直接读取。")
                .setNegativeButton("切换电脑", (dialog, which) -> showOnlineStatusOrConfigDialog())
                .setNeutralButton("检查授权", (dialog, which) -> refreshOnlineWorks(true))
                .setPositiveButton("申请权限", (dialog, which) -> requestAlbumAccess())
                .show();
    }

    private void renderOnlineApprovalCard() {
        if (worksContainer == null) return;
        worksContainer.removeAllViews();
        scannedCountText.setText("0");
        String hostLabel = onlineClient.getPairedHostName();
        if (hostLabel.isEmpty()) hostLabel = onlineClient.resolveBaseUrl();

        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(18), dp(22), dp(18), dp(22));
        card.setBackground(round(ThemePalette.getCardBg(this), 16));
        card.setGravity(Gravity.CENTER);

        TextView title = text("尚未获得「" + hostLabel + "」访问权限", 16, true);
        title.setTextColor(ThemePalette.getTextPrimary(this));
        card.addView(title);

        TextView hint = text("手机与电脑权限各自独立，点击下方「申请权限」后，在电脑端「设备权限」点击允许即可加载预览图。", 13, false);
        hint.setTextColor(ThemePalette.getTextSecondary(this));
        hint.setLineSpacing(dp(3), 1.15f);
        LinearLayout.LayoutParams hintParams = new LinearLayout.LayoutParams(-1, -2);
        hintParams.setMargins(0, dp(10), 0, dp(16));
        card.addView(hint, hintParams);

        LinearLayout btnRow = new LinearLayout(this);
        btnRow.setOrientation(LinearLayout.HORIZONTAL);
        btnRow.setGravity(Gravity.CENTER);

        Button reqBtn = smallButton("申请权限", true);
        reqBtn.setOnClickListener(v -> requestAlbumAccess());
        btnRow.addView(reqBtn, new LinearLayout.LayoutParams(-2, dp(38)));

        Button checkBtn = smallButton("检查授权", false);
        checkBtn.setOnClickListener(v -> refreshOnlineWorks(true));
        LinearLayout.LayoutParams checkParams = new LinearLayout.LayoutParams(-2, dp(38));
        checkParams.setMargins(dp(10), 0, 0, 0);
        btnRow.addView(checkBtn, checkParams);

        Button switchBtn = smallButton("切换电脑", false);
        switchBtn.setOnClickListener(v -> showOnlineStatusOrConfigDialog());
        LinearLayout.LayoutParams swParams = new LinearLayout.LayoutParams(-2, dp(38));
        swParams.setMargins(dp(10), 0, 0, 0);
        btnRow.addView(switchBtn, swParams);

        card.addView(btnRow);
        worksContainer.addView(card, new LinearLayout.LayoutParams(-1, -2));
    }

    private void requestAlbumAccess() {
        RemoteRelayClient.requestLanAlbumAccess(this, onlineClient.resolveBaseUrl(), new OnlineGalleryClient.Callback<Boolean>() {
            @Override public void onSuccess(Boolean approved) {
                if (!isOnlineMode || isFinishing()) return;
                if (approved) refreshOnlineWorks(true);
                else toast("申请已送达，请在电脑左上角批准");
            }

            @Override public void onError(Exception error) {
                if (isOnlineMode && !isFinishing()) toast("申请未完成，请确认电脑在线并连接同一 Wi-Fi");
            }
        });
    }

    private void updateTitleClusterVisibility() {
        if (titleCluster == null || headingText == null) return;
        boolean hasText = headingText.getText() != null && !headingText.getText().toString().trim().isEmpty();
        titleCluster.setVisibility(hasText ? View.VISIBLE : View.GONE);
    }

    private void refreshWorkLiveBadge() {
        if (liveStatusPill == null) return;
        boolean enabled = OnlineService.isAutoLiveOnShareEnabled(this);
        if (enabled) {
            liveStatusPill.setText("● LIVE 开");
            liveStatusPill.setTextColor(ThemePalette.getBrandLightText(this));
            liveStatusPill.setBackground(round(ThemePalette.getBrandLightBg(this), 14));
        } else {
            liveStatusPill.setText("LIVE 关");
            liveStatusPill.setTextColor(ThemePalette.getTextMuted(this));
            liveStatusPill.setBackground(round(ThemePalette.getPillBg(this), 14));
        }
    }

    private void showQuickLiveModeDialog() {
        String curMode = OnlineService.getAutoLiveMotionMode(this);
        int checked = OnlineService.isAutoLiveOnShareEnabled(this) ? -1 : OnlineService.AUTO_LIVE_MODE_IDS.length;
        String[] labels = new String[OnlineService.AUTO_LIVE_MODE_IDS.length + 1];
        labels[labels.length - 1] = "关闭自动实况";
        for (int i = 0; i < OnlineService.AUTO_LIVE_MODE_IDS.length; i++) {
            if (OnlineService.isAutoLiveOnShareEnabled(this) && OnlineService.AUTO_LIVE_MODE_IDS[i].equals(curMode)) checked = i;
            labels[i] = OnlineService.AUTO_LIVE_MODE_TITLES[i];
        }
        liveQuickMenu.show(liveStatusPill, labels, checked, which -> {
            if (which == labels.length - 1) {
                OnlineService.setAutoLiveOnShareEnabled(this, false);
                refreshWorkLiveBadge();
        if (phoneGalleryPane != null) phoneGalleryPane.refreshLiveChip();
                toast("已关闭分享自动转实况");
                return;
            }
            String chosen = OnlineService.AUTO_LIVE_MODE_IDS[which];
            OnlineService.setAutoLiveMotionMode(this, chosen);
            OnlineService.setAutoLiveOnShareEnabled(this, true);
            refreshWorkLiveBadge();
        if (phoneGalleryPane != null) phoneGalleryPane.refreshLiveChip();
            toast("已启用：" + OnlineService.getAutoLiveMotionTitle(chosen));
        });
    }

    private void handleWorkScrollHeader(int scrollY, int oldScrollY) {
        // Keep collapsibleHeader fixed during scroll to prevent per-frame LayoutParams relayout flicker.
    }

    private void setWorkHeaderCollapsed(boolean collapsed, boolean animate) {
        if (collapsibleHeader == null) return;
        if (collapsed && (activeSourceMode == SOURCE_GALLERY || showingTrash || showingOnlineRecycle || fileMode
                || (searchInput != null && searchInput.isFocused()))) {
            collapsed = false;
        }
        if (workHeaderCollapsed == collapsed && !isAnimatingWorkHeader) return;
        if (workHeaderAnimator != null) {
            workHeaderAnimator.cancel();
            workHeaderAnimator = null;
        }
        workHeaderCollapsed = collapsed;
        if (collapsibleHeaderExpandedHeight <= 0) {
            int measured = collapsibleHeader.getHeight();
            if (measured <= 0) {
                collapsibleHeader.measure(
                        View.MeasureSpec.makeMeasureSpec(Math.max(1, getResources().getDisplayMetrics().widthPixels), View.MeasureSpec.EXACTLY),
                        View.MeasureSpec.makeMeasureSpec(0, View.MeasureSpec.UNSPECIFIED)
                );
                measured = collapsibleHeader.getMeasuredHeight();
            }
            collapsibleHeaderExpandedHeight = Math.max(dp(78), measured);
        }
        final int targetH = collapsed ? 0 : collapsibleHeaderExpandedHeight;
        final float targetAlpha = collapsed ? 0f : 1f;
        final ViewGroup.LayoutParams lp = collapsibleHeader.getLayoutParams();
        if (!animate) {
            lp.height = collapsed ? 0 : ViewGroup.LayoutParams.WRAP_CONTENT;
            collapsibleHeader.setLayoutParams(lp);
            collapsibleHeader.setAlpha(targetAlpha);
            isAnimatingWorkHeader = false;
            return;
        }
        final int startH = Math.max(0, collapsibleHeader.getHeight());
        final float startAlpha = collapsibleHeader.getAlpha();
        if (startH == targetH && Math.abs(startAlpha - targetAlpha) < 0.02f) {
            if (!collapsed) {
                lp.height = ViewGroup.LayoutParams.WRAP_CONTENT;
                collapsibleHeader.setLayoutParams(lp);
            }
            return;
        }
        isAnimatingWorkHeader = true;
        ValueAnimator anim = ValueAnimator.ofFloat(0f, 1f);
        anim.setDuration(180);
        anim.setInterpolator(new DecelerateInterpolator());
        anim.addUpdateListener(va -> {
            float t = (float) va.getAnimatedValue();
            lp.height = Math.round(startH + (targetH - startH) * t);
            collapsibleHeader.setLayoutParams(lp);
            collapsibleHeader.setAlpha(startAlpha + (targetAlpha - startAlpha) * t);
        });
        final boolean finalCollapsed = collapsed;
        anim.addListener(new android.animation.AnimatorListenerAdapter() {
            @Override
            public void onAnimationEnd(android.animation.Animator animation) {
                isAnimatingWorkHeader = false;
                workHeaderAnimator = null;
                if (!finalCollapsed) {
                    lp.height = ViewGroup.LayoutParams.WRAP_CONTENT;
                    collapsibleHeader.setLayoutParams(lp);
                }
            }
        });
        workHeaderAnimator = anim;
        anim.start();
    }

    private void refreshWorks() {
        if (showingOnlineRecycle) {
            loadOnlineRecycle(onlineRecycleTab, false);
            return;
        }
        if (isOnlineMode && !showingTrash) {
            refreshOnlineWorks(false);
            return;
        }
        submitToWorker(() -> {
            if (isOnlineMode && !showingTrash) return;
            try {
                WorkLibrary library = library();
                if (library.reconciledDuplicates() > 0) {
                    DiagnosticLog.write(this, "duplicate_works_merged",
                            "count=" + library.reconciledDuplicates());
                }
                // Fast-path: render visible items immediately so UI appears instantly without waiting for cleanup
                List<WorkLibrary.WorkEntry> initialActive = library.listActive();
                if (!showingTrash && !pendingTrashIds.isEmpty()) {
                    initialActive = new ArrayList<>(initialActive);
                    initialActive.removeIf(entry -> pendingTrashIds.contains(entry.id));
                }
                List<WorkLibrary.WorkEntry> initialEntries = showingTrash ? library.listTrash() : initialActive;
                final List<WorkLibrary.WorkEntry> finalInitial = initialEntries;
                runOnUiThread(() -> {
                    if (isOnlineMode && !showingTrash) return;
                    renderWorks(finalInitial);
                    finishVisibleRefresh(showingTrash ? "回收站已刷新" : "已刷新，共 " + finalInitial.size() + " 个");
                });

                CleanupCoordinator.Result cleanup = CleanupCoordinator.run(this);
                if (!cleanup.failure.isEmpty()) {
                    DiagnosticLog.write(this, "external_trash_purge_failed", cleanup.failure);
                }
                List<WorkLibrary.WorkEntry> activeEntries = library.listActive();
                if (!showingTrash && !pendingTrashIds.isEmpty()) {
                    activeEntries = new ArrayList<>(activeEntries);
                    activeEntries.removeIf(entry -> pendingTrashIds.contains(entry.id));
                }
                List<WorkLibrary.WorkEntry> entries = showingTrash ? library.listTrash() : activeEntries;
                OnlineService.publishWorkInventory(this, activeEntries);
                if (cleanup.moved > 0 || cleanup.deleted > 0 || entries.size() != finalInitial.size()) {
                    final List<WorkLibrary.WorkEntry> finalEntries = entries;
                    runOnUiThread(() -> {
                        if (isOnlineMode && !showingTrash) return;
                        renderWorks(finalEntries, false);
                    });
                }
            } catch (Exception error) {
                DiagnosticLog.write(this, "library_refresh_failed", error.getMessage());
                runOnUiThread(() -> {
                    if (isOnlineMode && !showingTrash) return;
                    statusText.setText("读取作品失败：" + error.getMessage());
                    finishVisibleRefresh("刷新失败");
                });
            }
        });
    }

    private void showWorks() {
        selectedWorkIds.clear();
        quickTrashButton.setVisibility(View.GONE);
        showingTrash = false;
        showingOnlineRecycle = false;
        onlineRecycleWorks.clear();
        if (onlineRecycleTabBar != null) onlineRecycleTabBar.setVisibility(View.GONE);
        if (localTrashTabBar != null) localTrashTabBar.setVisibility(View.GONE);
        if (collapsibleHeader != null) collapsibleHeader.setVisibility(View.VISIBLE);
        if (searchBar != null) searchBar.setVisibility(View.VISIBLE);
        categorySelector.setVisibility(View.VISIBLE);
        setWorkHeaderCollapsed(false, false);
        leftModeButton.setImageResource(R.drawable.ic_album_refresh);
        leftModeButton.setContentDescription("刷新作品");
        leftModeButton.setVisibility(View.GONE);
        rightModeButton.setImageResource(R.drawable.ic_album_trash);
        rightModeButton.setContentDescription("回收站");
        headingText.setText("");
        if (isOnlineMode) {
            footerNote.setText("💻 电脑在线作品：实时读取电脑首发成品，点击文案复制并唤起分享；长按文案按钮可全屏预览。");
        } else {
            footerNote.setText("📱 手机本地作品：点击文案复制并唤起分享；长按文案按钮可全屏预览。");
        }
        if (enteredTrashFromOnline) {
            enteredTrashFromOnline = false;
            switchToOnlineMode();
        } else {
            statusText.setText(isOnlineMode ? "正在读取电脑在线作品…" : "正在读取手机本地作品…");
            refreshWorks();
        }
    }

    private void showTrash() {
        selectedWorkIds.clear();
        quickTrashButton.setVisibility(View.GONE);
        showingOnlineRecycle = false;
        if (onlineRecycleTabBar != null) onlineRecycleTabBar.setVisibility(View.GONE);
        // 本地回收站与在线回收站同构：进入即展示「已删除 / 已标记垃圾」双 Tab
        if (localTrashTabBar != null) localTrashTabBar.setVisibility(View.VISIBLE);
        if (isOnlineMode) {
            enteredTrashFromOnline = true;
        }
        showingTrash = true;
        if (collapsibleHeader != null) collapsibleHeader.setVisibility(View.GONE);
        if (collapsibleHeader != null) collapsibleHeader.setVisibility(View.GONE);
        if (searchBar != null) searchBar.setVisibility(View.GONE);
        categorySelector.setVisibility(View.GONE);
        leftModeButton.setImageResource(R.drawable.ic_album_back);
        leftModeButton.setContentDescription("返回作品");
        leftModeButton.setVisibility(View.VISIBLE);
        rightModeButton.setImageResource(R.drawable.ic_album_trash);
        rightModeButton.setContentDescription("清空回收站");
        headingText.setText("回收站");
        statusText.setText("正在读取手机本地回收站…");
        refreshWorks();
    }

    private void confirmClearTrash() {
        new AlertDialog.Builder(this, ThemePalette.dialogThemeRes(this))
                .setTitle("清空回收站？")
                .setMessage("将同时删除“相册回收站”里的原文件夹和 App 缓存，清空后不能恢复。")
                .setNegativeButton("取消", null)
                .setPositiveButton("确认清空", (dialog, which) -> clearTrash())
                .show();
    }

    private void clearTrash() {
        if (clearingTrash) return;
        clearingTrash = true;
        if (rightModeButton != null) rightModeButton.setEnabled(false);
        renderedWorks.clear();
        selectedWorkIds.clear();
        quickTrashButton.setVisibility(View.GONE);
        worksContainer.removeAllViews();
        localTrashDeletedCount = 0;
        localTrashGarbageCount = 0;
        refreshLocalTrashTabStyles();
        TextView loading = text("正在清空回收站…", 14, false);
        loading.setGravity(Gravity.CENTER);
        loading.setTextColor(ThemePalette.getTextMuted(MainActivity.this));
        loading.setPadding(dp(14), dp(28), dp(14), dp(28));
        loading.setBackground(round(ThemePalette.getCardBg(MainActivity.this), 18));
        worksContainer.addView(loading, new LinearLayout.LayoutParams(-1, -2));
        scannedCountText.setText("…");
        statusText.setText("正在清空回收站…");
        toast("正在清空回收站…");

        submitToWorker(() -> {
            try {
                DiagnosticLog.write(this, "trash_clear_started", "user confirmed");
                WorkLibrary library = library();
                ExternalTrashManager.Result result = clearExternalTrash(library);
                if (!result.succeeded()) {
                    throw new IOException("原文件夹未删，已保留回收站数据：" + result.firstFailure());
                }
                library.clearTrash();
                int onlineCleared = OnlineWorkLifecycle.clearAllTrash(this);
                DiagnosticLog.write(this, "trash_cleared", "user confirmed");
                try {
                    OnlineService.publishWorkInventory(this, library.listActive());
                } catch (Exception ignored) { }
                runOnUiThread(() -> {
                    clearingTrash = false;
                    if (rightModeButton != null) rightModeButton.setEnabled(true);
                    toast("回收站已清空" + (onlineCleared > 0 ? "（含 " + onlineCleared + " 套在线记录）" : ""));
                    refreshWorks();
                });
            } catch (Exception error) {
                DiagnosticLog.write(this, "trash_clear_failed",
                        error.getMessage() == null ? error.getClass().getSimpleName() : error.getMessage());
                runOnUiThread(() -> {
                    clearingTrash = false;
                    if (rightModeButton != null) rightModeButton.setEnabled(true);
                    toast("清空失败：" + error.getMessage());
                    refreshWorks();
                });
            }
        });
    }

    private void renderWorks(List<WorkLibrary.WorkEntry> entries) {
        renderWorks(entries, false);
    }

    private List<WorkLibrary.WorkEntry> filterAndSortLocalWorks(
            List<WorkLibrary.WorkEntry> source, String folderKey, String queryRaw, String sortKey) {
        String query = queryRaw == null ? "" : queryRaw.trim().toLowerCase(Locale.ROOT);
        String[] tokens = query.isEmpty() ? new String[0] : query.split("\\s+");
        List<WorkLibrary.WorkEntry> result = new ArrayList<>();
        if (source == null) return result;
        for (WorkLibrary.WorkEntry entry : source) {
            if (!showingTrash && !pendingTrashIds.contains(entry.id)
                    && !WorkCategory.ALL.equals(folderKey) && !folderKey.equals(entry.getFolderName())) {
                continue;
            }
            if (!showingTrash && pendingTrashIds.contains(entry.id)) continue;
            if (!showingTrash && !selectedSeasons.isEmpty()) {
                String s = normalizeSeasonLabel(null, entry.name + " " + entry.getFolderName());
                if (!selectedSeasons.contains(s)) continue;
            }
            if (!showingTrash && !selectedFlowTypes.isEmpty()) {
                String f = inferWorkFlowType(entry.name + " " + entry.getFolderName());
                if (!selectedFlowTypes.contains(f)) continue;
            }
            if (!showingTrash && tokens.length > 0 && !matchesSearchTokens(entry.name, entry.getFolderName(), tokens)) {
                continue;
            }
            result.add(entry);
        }
        if (!showingTrash && result.size() > 1) {
            Collections.sort(result, (a, b) -> {
                if (a.used != b.used) return a.used ? -1 : 1;
                long ta = a.firstSharedAtMs > 0L ? a.firstSharedAtMs : (a.directory != null ? a.directory.lastModified() : 0L);
                long tb = b.firstSharedAtMs > 0L ? b.firstSharedAtMs : (b.directory != null ? b.directory.lastModified() : 0L);
                if ("time_asc".equals(sortKey)) {
                    int cmp = Long.compare(ta, tb);
                    return cmp != 0 ? cmp : WorkRules.compareNatural(a.name, b.name);
                } else if ("time_desc".equals(sortKey)) {
                    int cmp = Long.compare(tb, ta);
                    return cmp != 0 ? cmp : WorkRules.compareNatural(a.name, b.name);
                } else if ("name_asc".equals(sortKey)) {
                    return WorkRules.compareNatural(a.name, b.name);
                } else if ("name_desc".equals(sortKey)) {
                    return WorkRules.compareNatural(b.name, a.name);
                } else if ("size_desc".equals(sortKey)) {
                    int cmp = Integer.compare(b.images.size(), a.images.size());
                    return cmp != 0 ? cmp : Long.compare(tb, ta);
                } else if ("size_asc".equals(sortKey)) {
                    int cmp = Integer.compare(a.images.size(), b.images.size());
                    return cmp != 0 ? cmp : Long.compare(tb, ta);
                }
                int cmp = Long.compare(tb, ta);
                return cmp != 0 ? cmp : WorkRules.compareNatural(a.name, b.name);
            });
        }
        return result;
    }

    private void renderWorks(List<WorkLibrary.WorkEntry> entries, boolean animate) {
        if (fileMode) return;
        if (isOnlineMode && !showingTrash) return;
        List<WorkLibrary.WorkEntry> cleanEntries = entries;
        if (!showingTrash && !pendingTrashIds.isEmpty()) {
            cleanEntries = new ArrayList<>(entries);
            cleanEntries.removeIf(entry -> pendingTrashIds.contains(entry.id));
        }
        renderedWorks = new ArrayList<>(cleanEntries);
        if (!showingTrash && !isOnlineMode) {
            statusText.setText("📱 手机本地作品 · 共 " + cleanEntries.size() + " 套");
        }
        if (!showingTrash) updateCategoryCounts(cleanEntries);
        List<WorkLibrary.WorkEntry> displayEntries = showingTrash
                ? new ArrayList<>(cleanEntries)
                : filterAndSortLocalWorks(cleanEntries, selectedCategory, searchQuery, currentSortKey);
        renderWorksCards(displayEntries, animate);
    }

    private void renderWorksCards(List<WorkLibrary.WorkEntry> entries, boolean animate) {
        LayoutTransition transition = worksContainer.getLayoutTransition();
        if (!animate) worksContainer.setLayoutTransition(null);
        worksContainer.removeAllViews();

        // DSH-094：统一回收站入口 —— 在线模式进 showTrash 后顶部追加一个「💻 电脑端回收站」按钮
        // 跳原 OnlineRecycle（_已发送 + _垃圾作品 的服务器侧双 Tab）。
        // 本地模式直接进 trash 时不进这条（enteredTrashFromOnline 默认 false）。
        if (showingTrash && enteredTrashFromOnline) {
            worksContainer.addView(buildOnlineRecycleEntry(), margins(0, 0, 0, dp(10)));
        }

        // 本地回收站双 Tab 过滤（已删除 / 已标记垃圾），与在线回收站双 Tab 结构 1:1 对齐。
        // 判据即「是否写过垃圾备注」—— 与在线版 quality_tag.json 的垃圾标记语义同一套。
        List<OnlineWorkLifecycle.Item> phoneOnlineDeletedItems = new ArrayList<>();
        List<WorkLibrary.WorkEntry> shownEntries = entries;
        if (showingTrash) {
            int deleted = 0;
            int garbage = 0;
            for (WorkLibrary.WorkEntry entry : entries) {
                if (entry.isGarbage()) garbage++;
                else deleted++;
            }
            CleanupSettings.Values cleanup = CleanupSettings.read(this);
            phoneOnlineDeletedItems = OnlineWorkLifecycle.getTrashItems(
                    this, System.currentTimeMillis(), cleanup.deleteAfterMs());
            localTrashDeletedCount = deleted + phoneOnlineDeletedItems.size();
            localTrashGarbageCount = garbage;
            refreshLocalTrashTabStyles();
            boolean wantGarbage = "garbage".equals(localTrashTab);
            List<WorkLibrary.WorkEntry> picked = new ArrayList<>();
            for (WorkLibrary.WorkEntry entry : entries) {
                if (entry.isGarbage() == wantGarbage) picked.add(entry);
            }
            shownEntries = picked;
        }

        LinkedHashSet<String> visibleIds = new LinkedHashSet<>();
        for (WorkLibrary.WorkEntry entry : entries) {
            visibleIds.add(entry.id);
        }
        selectedWorkIds.retainAll(visibleIds);
        boolean selecting = !selectedWorkIds.isEmpty() && !showingTrash;
        quickTrashButton.setVisibility(selecting ? View.VISIBLE : View.GONE);
        headingText.setText(selecting ? "已选 " + selectedWorkIds.size() + " 个" : (showingTrash ? "回收站" : ""));

        List<OnlineWorkLifecycle.Item> onlineTrashItems = showingTrash && !"garbage".equals(localTrashTab)
                ? phoneOnlineDeletedItems : new ArrayList<>();

        int totalCount = shownEntries.size() + onlineTrashItems.size();
        if (showingTrash) {
            String trashLabel = "garbage".equals(localTrashTab) ? "已标记垃圾" : "已删除";
            // Deleted tab combines local folders and phone-side lifecycle records for online works.
            // Keep the sticky count aligned with the rows rendered below, as iOS TrashView does.
            statusText.setText("📱 手机回收站 · " + trashLabel + " " + totalCount + " 套");
        }
        scannedCountText.setText(String.valueOf(showingTrash ? totalCount : entries.size()));

        // Huawei can leave real folders in the external trash after its document index
        // forgets the corresponding app record, so clearing must remain available even
        // when the private list already looks empty.
        rightModeButton.setEnabled(!clearingTrash);
        rightModeButton.setAlpha(rightModeButton.isEnabled() ? 1f : 0.45f);
        if (totalCount == 0) {
            boolean hasActiveLocalFilter = !showingTrash
                    && (!selectedSeasons.isEmpty() || !selectedFlowTypes.isEmpty()
                    || (searchQuery != null && !searchQuery.trim().isEmpty()));
            String emptyMsg;
            if (showingTrash) {
                emptyMsg = "garbage".equals(localTrashTab)
                        ? "本地「已标记垃圾」暂为空\n左滑或点卡片「备注」填写垃圾原因的作品会归到这里。"
                        : "回收站是空的";
            } else if (hasActiveLocalFilter) {
                emptyMsg = "当前筛选条件暂无匹配作品";
            } else {
                emptyMsg = "还没有作品\n从电脑拖入 ZIP，或选择手机里的 Lark 文件夹";
            }
            LinearLayout emptyWrap = new LinearLayout(this);
            emptyWrap.setOrientation(LinearLayout.VERTICAL);
            emptyWrap.setGravity(Gravity.CENTER);
            emptyWrap.setPadding(dp(14), dp(28), dp(14), dp(24));
            emptyWrap.setBackground(round(ThemePalette.getCardBg(MainActivity.this), 18));
            TextView empty = text(emptyMsg, 14, false);
            empty.setGravity(Gravity.CENTER);
            empty.setTextColor(ThemePalette.getTextMuted(MainActivity.this));
            emptyWrap.addView(empty, new LinearLayout.LayoutParams(-1, -2));
            if (hasActiveLocalFilter) {
                Button clearFilterBtn = new Button(this);
                clearFilterBtn.setText("清空筛选");
                styleNeumorphicButton(clearFilterBtn, STYLE_PRIMARY_GREEN);
                clearFilterBtn.setOnClickListener(v -> {
                    selectedSeasons.clear();
                    selectedFlowTypes.clear();
                    if (searchInput != null) searchInput.setText("");
                    searchQuery = "";
                    updateFilterButtonStyle();
                    applyCategoryFilter(WorkCategory.ALL);
                });
                LinearLayout.LayoutParams btnLp = new LinearLayout.LayoutParams(-2, dp(38));
                btnLp.setMargins(0, dp(12), 0, 0);
                emptyWrap.addView(clearFilterBtn, btnLp);
            }
            worksContainer.addView(emptyWrap, new LinearLayout.LayoutParams(-1, -2));
            if (!animate) worksContainer.setLayoutTransition(transition);
            return;
        }
        if (showingTrash) {
            for (OnlineWorkLifecycle.Item item : onlineTrashItems) {
                worksContainer.addView(onlineTrashCard(item), margins(0, 0, 0, dp(10)));
            }
        }
        for (WorkLibrary.WorkEntry entry : shownEntries) {
            worksContainer.addView(workCard(entry), margins(0, 0, 0, dp(10)));
        }
        if (!animate) worksContainer.setLayoutTransition(transition);
    }

    // ---- DSH-109：在线相册排序 PopupMenu（6 种排序键 = 时间/名称/大小 各两个方向） ----
    // DSH-109 排序菜单选项（展开时展示详细说明，收起时按钮展示紧凑缩略词）
    private static final String[][] SORT_MENU = new String[][]{
            {"time_desc", "时间最新在前（倒序）"},
            {"time_asc",  "时间最早在前（正序）"},
            {"name_asc",  "作品名称（A 到 Z 正序）"},
            {"name_desc", "作品名称（Z 到 A 倒序）"},
            {"size_desc", "作品张数（多图优先）"},
            {"size_asc",  "作品张数（少图优先）"},
    };

    private String sortKeyLabel(String sortKey) {
        if ("time_desc".equals(sortKey)) return "最新▾";
        if ("time_asc".equals(sortKey))  return "最早▾";
        if ("name_asc".equals(sortKey))  return "名称A▾";
        if ("name_desc".equals(sortKey)) return "名称Z▾";
        if ("size_desc".equals(sortKey)) return "多图▾";
        if ("size_asc".equals(sortKey))  return "少图▾";
        for (String[] pair : SORT_MENU) {
            if (pair[0].equals(DEFAULT_ONLINE_SORT)) return pair[1];
        }
        return "最新▾";
    }

    private void showSortKeyMenu() {
        String[] labels = new String[SORT_MENU.length];
        int checked = 0;
        for (int i = 0; i < SORT_MENU.length; i++) {
            labels[i] = SORT_MENU[i][1];
            if (SORT_MENU[i][0].equals(currentSortKey)) {
                checked = i;
            }
        }
        liveQuickMenu.show(sortKeyButton, labels, checked, which -> {
            if (which >= 0 && which < SORT_MENU.length) {
                applySortKeyChange(SORT_MENU[which][0]);
            }
        });
    }

    private void sortOnlineWorks(List<OnlineWorkEntry> list, String sortKey) {
        if (list == null || list.size() <= 1) return;
        final long now = System.currentTimeMillis();
        Collections.sort(list, (a, b) -> {
            // 用户定标（2026-10-27）：手机端被使用的，最新被使用过的必须置顶！
            // 且同时有几条被使用过时，最新一条严格置顶在最最顶端！
            boolean aUsed = (a.useCount > 0);
            boolean bUsed = (b.useCount > 0);
            if (aUsed != bUsed) return aUsed ? -1 : 1;
            if (aUsed) {
                long aTime = Math.max(a.lastUsedAtMs, a.firstSharedAtMs);
                long bTime = Math.max(b.lastUsedAtMs, b.firstSharedAtMs);
                int cmp = Long.compare(bTime, aTime);
                if (cmp != 0) return cmp;
                return String.valueOf(a.id).compareTo(String.valueOf(b.id));
            }
            // 二级规则（DSH-109）：按选定的 sortKey 排序（与 iOS / 服务端 SORT_KEYS 统一）
            if ("time_desc".equals(sortKey)) {
                int cmp = Long.compare(b.updatedAt, a.updatedAt);
                return cmp != 0 ? cmp : String.valueOf(a.id).compareTo(String.valueOf(b.id));
            } else if ("time_asc".equals(sortKey)) {
                int cmp = Long.compare(a.updatedAt, b.updatedAt);
                return cmp != 0 ? cmp : String.valueOf(a.id).compareTo(String.valueOf(b.id));
            } else if ("name_asc".equals(sortKey)) {
                String titleA = a.title != null ? a.title : "";
                String titleB = b.title != null ? b.title : "";
                return titleA.compareToIgnoreCase(titleB);
            } else if ("name_desc".equals(sortKey)) {
                String titleA = a.title != null ? a.title : "";
                String titleB = b.title != null ? b.title : "";
                return titleB.compareToIgnoreCase(titleA);
            } else if ("size_desc".equals(sortKey)) {
                return Integer.compare(b.imageCount, a.imageCount);
            } else if ("size_asc".equals(sortKey)) {
                return Integer.compare(a.imageCount, b.imageCount);
            }
            int cmp = Long.compare(b.updatedAt, a.updatedAt); // 默认最新作品在前（倒序）
            return cmp != 0 ? cmp : String.valueOf(a.id).compareTo(String.valueOf(b.id));
        });
    }

    private void applySortKeyChange(String newSortKey) {
        currentSortKey = newSortKey;
        getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                .putString(PREF_ONLINE_SORT_KEY, newSortKey)
                .apply();
        if (isOnlineMode) {
            OnlineFilterState.CategoryFilterState slot = onlineFilterMemory.getOrCreate(selectedOnlineCategory);
            slot.sortMode = newSortKey;
            persistOnlineFilterMemory();
        }
        if (sortKeyButton != null) updateSortKeyButtonStyle();
        if (isOnlineMode) {
            sortOnlineWorks(onlineWorks, currentSortKey);
            applyOnlineCategoryFilter(selectedOnlineCategory);
        } else {
            applyCategoryFilter(selectedCategory);
        }
    }

    private String viewModeLabel(String mode) {
        if ("list".equals(mode)) return "列表▾";
        if ("compare".equals(mode)) return "对比▾";
        return "图标▾";
    }

    private void showViewModeMenu() {
        // The current renderer keeps one work card per row and enlarges its thumbnail strip.
        // Keep the menu text truthful until a real two-column card layout is implemented.
        String[] labels = {
                "🔲 图标视图（大图缩略图）",
                "📑 列表视图（单列紧凑清单）",
                "🆚 对比视图（素材 vs 成品并排）"
        };
        int checked = "list".equals(currentViewMode) ? 1 : ("compare".equals(currentViewMode) ? 2 : 0);
        liveQuickMenu.show(viewModeButton, labels, checked, which -> {
            if (which == 1) applyViewMode("list", false);
            else if (which == 2) applyViewMode("compare", false);
            else applyViewMode("grid", false);
        });
    }

    private void cycleViewMode() {
        if ("grid".equals(currentViewMode)) {
            applyViewMode("list", false);
        } else if ("list".equals(currentViewMode)) {
            applyViewMode("compare", false);
        } else {
            applyViewMode("grid", false);
        }
    }

    private void applyViewMode(String mode, boolean fromRemote) {
        currentViewMode = mode != null ? mode : DEFAULT_ONLINE_VIEW_MODE;
        getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                .putString(PREF_ONLINE_VIEW_MODE, currentViewMode)
                .apply();
        if (viewModeButton != null) {
            updateViewModeButtonStyle();
        }
        if (!fromRemote) {
            lastRemoteViewStateUpdatedAt = System.currentTimeMillis();
            if (isOnlineMode) {
                onlineClient.pushViewState(currentViewMode, "Android真机", null);
            }
        }
        if (isOnlineMode) {
            applyOnlineCategoryFilter(selectedOnlineCategory);
        } else {
            refreshWorks();
        }
    }

    static final String[] ALL_SEASON_OPTIONS = {"春季", "夏季", "秋季", "冬季", "四季通用"};
    static final String[] ALL_FLOW_OPTIONS = {"精准流量团建", "泛流量游戏攻略"};

    static String inferWorkSeason(String text) {
        if (text == null) return "四季通用";
        String[] autumn = {"秋", "中秋", "国庆", "红枫", "银杏", "蟹", "晒秋", "柿子", "桂花"};
        for (String k : autumn) { if (text.contains(k)) return "秋季"; }
        String[] winter = {"冬", "滑雪", "温泉", "私汤", "泡汤", "年会", "跨年", "围炉"};
        for (String k : winter) { if (text.contains(k)) return "冬季"; }
        String[] summer = {"夏", "避暑", "玩水", "漂流", "溯溪", "水枪", "桨板", "皮划艇"};
        for (String k : summer) { if (text.contains(k)) return "夏季"; }
        String[] spring = {"春", "踏青", "赏花", "樱花", "采茶", "春游"};
        for (String k : spring) { if (text.contains(k)) return "春季"; }
        return "四季通用";
    }

    static String inferWorkFlowType(String text) {
        if (text == null) return "精准流量团建";
        String[] games = {"游戏", "桌游", "破冰", "冷场", "惩罚"};
        for (String k : games) { if (text.contains(k)) return "泛流量游戏攻略"; }
        return "精准流量团建";
    }

    private void styleCompactSearchPill(Button btn, boolean active) {
        styleCompactSearchPill(btn, active, false);
    }

    private void styleCompactSearchPill(Button btn, boolean active, boolean primarySolid) {
        btn.setStateListAnimator(null);
        btn.setAllCaps(false);
        btn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11f);
        btn.setIncludeFontPadding(false);
        btn.setMinHeight(0);
        btn.setMinimumHeight(0);
        btn.setMinWidth(0);
        btn.setMinimumWidth(0);
        btn.setGravity(Gravity.CENTER);
        btn.setPadding(dp(6), 0, dp(6), 0);
        btn.setElevation(0);
        btn.setSingleLine(true);
        boolean dark = ThemePalette.isDarkMode(this);
        if (active && primarySolid) {
            btn.setTextColor(Color.WHITE);
            btn.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
            btn.setBackground(round(ThemePalette.getPillSelectedBg(), 8));
        } else if (active) {
            btn.setTextColor(ThemePalette.getBrandLightText(this));
            btn.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
            btn.setBackground(roundWithStroke(
                    ThemePalette.getBrandLightBg(this), 8,
                    dark ? Color.argb(95, 62, 207, 142) : Color.argb(75, 15, 135, 88)));
        } else {
            btn.setTextColor(dark ? Color.rgb(184, 190, 200) : Color.rgb(72, 80, 76));
            btn.setTypeface(Typeface.DEFAULT, Typeface.NORMAL);
            btn.setBackground(roundWithStroke(
                    dark ? Color.rgb(42, 44, 50) : Color.rgb(244, 246, 245), 8,
                    dark ? Color.rgb(60, 64, 72) : Color.rgb(226, 230, 228)));
        }
    }

    private void updateViewModeButtonStyle() {
        if (viewModeButton == null) return;
        viewModeButton.setText("视图▾");
        styleCompactSearchPill(viewModeButton, !DEFAULT_ONLINE_VIEW_MODE.equals(currentViewMode), false);
    }

    private void updateSortKeyButtonStyle() {
        if (sortKeyButton == null) return;
        sortKeyButton.setText("排序▾");
        styleCompactSearchPill(sortKeyButton, !DEFAULT_ONLINE_SORT.equals(currentSortKey), false);
    }

    private void persistOnlineFilterMemory() {
        getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                .putString(OnlineFilterState.PREF_MEMORY_KEY, onlineFilterMemory.toJson())
                .apply();
    }

    private Map<String, String> buildFacetLabelMap() {
        Map<String, String> map = new LinkedHashMap<>();
        if (lastFilterOptions != null && lastFilterOptions.facetDefs != null) {
            for (OnlineGalleryClient.FacetDefinition def : lastFilterOptions.facetDefs) {
                map.put(def.key, def.label);
            }
        }
        return map;
    }

    private OnlineFilterState.CategoryFilterState currentOnlineFilterSlot() {
        return onlineFilterMemory.getOrCreate(selectedOnlineCategory);
    }

    private int activeOnlineFilterCount() {
        return currentOnlineFilterSlot().activeCount();
    }

    private void updateActiveFilterChipsBar() {
        if (activeFilterBarContainer == null || activeFilterChipsRow == null) return;
        if (!isOnlineMode || showingTrash || showingOnlineRecycle) {
            activeFilterBarContainer.setVisibility(View.GONE);
            return;
        }
        OnlineFilterState.CategoryFilterState slot = currentOnlineFilterSlot();
        List<OnlineFilterState.ChipItem> chips = slot.toActiveChips(buildFacetLabelMap());

        activeFilterChipsRow.removeAllViews();
        if (chips.isEmpty()) {
            activeFilterBarContainer.setVisibility(View.GONE);
            return;
        }
        activeFilterBarContainer.setVisibility(View.VISIBLE);
        boolean dark = ThemePalette.isDarkMode(this);
        for (OnlineFilterState.ChipItem ch : chips) {
            Button pill = new Button(this);
            pill.setStateListAnimator(null);
            pill.setElevation(0);
            pill.setAllCaps(false);
            pill.setIncludeFontPadding(false);
            pill.setText(ch.label + " ×");
            pill.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f);
            pill.setMinHeight(0);
            pill.setMinimumHeight(0);
            pill.setMinWidth(0);
            pill.setMinimumWidth(0);
            pill.setPadding(dp(11), 0, dp(10), 0);
            pill.setGravity(Gravity.CENTER);
            pill.setTextColor(ThemePalette.getBrandLightText(this));
            pill.setBackground(roundWithStroke(ThemePalette.getBrandLightBg(this), 15,
                    dark ? Color.argb(90, 62, 207, 142) : Color.argb(65, 15, 135, 88)));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-2, dp(28));
            lp.setMargins(0, 0, dp(7), 0);
            pill.setOnClickListener(v -> {
                if (OnlineFilterState.DIM_SEASON.equals(ch.dim) && selectedSeasons.contains(ch.value)) {
                    selectedSeasons.remove(ch.value);
                    getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                            .putStringSet(PREF_ONLINE_FILTER_SEASONS, new HashSet<>(selectedSeasons)).apply();
                } else if (OnlineFilterState.DIM_FLOW.equals(ch.dim) && selectedFlowTypes.contains(ch.value)) {
                    selectedFlowTypes.remove(ch.value);
                    getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                            .putStringSet(PREF_ONLINE_FILTER_FLOWS, new HashSet<>(selectedFlowTypes)).apply();
                } else {
                    slot.selectedSetForDim(ch.dim).remove(ch.value);
                    persistOnlineFilterMemory();
                }
                updateFilterButtonStyle();
                applyOnlineCategoryFilter(selectedOnlineCategory);
            });
            activeFilterChipsRow.addView(pill, lp);
        }
        Button clearBtn = new Button(this);
        clearBtn.setStateListAnimator(null);
        clearBtn.setElevation(0);
        clearBtn.setAllCaps(false);
        clearBtn.setIncludeFontPadding(false);
        clearBtn.setText("清空");
        clearBtn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f);
        clearBtn.setMinHeight(0);
        clearBtn.setMinimumHeight(0);
        clearBtn.setMinWidth(0);
        clearBtn.setMinimumWidth(0);
        clearBtn.setPadding(dp(11), 0, dp(11), 0);
        clearBtn.setGravity(Gravity.CENTER);
        clearBtn.setTextColor(ThemePalette.getDangerColor(this));
        clearBtn.setBackground(round(dark ? Color.argb(40, 239, 68, 68) : Color.argb(22, 220, 38, 38), 15));
        clearBtn.setOnClickListener(v -> {
            slot.clearFilters();
            selectedSeasons.clear();
            selectedFlowTypes.clear();
            getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                    .remove(PREF_ONLINE_FILTER_SEASONS)
                    .remove(PREF_ONLINE_FILTER_FLOWS)
                    .apply();
            persistOnlineFilterMemory();
            updateFilterButtonStyle();
            applyOnlineCategoryFilter(selectedOnlineCategory);
            toast("已清空当前分类筛选条件");
        });
        activeFilterChipsRow.addView(clearBtn, new LinearLayout.LayoutParams(-2, dp(28)));
    }

    private void updateFilterButtonStyle() {
        if (filterButton == null) return;
        int activeCount = isOnlineMode ? activeOnlineFilterCount() : (selectedSeasons.size() + selectedFlowTypes.size());
        filterButton.setText(activeCount > 0 ? "筛选(" + activeCount + ")" : "筛选▾");
        styleCompactSearchPill(filterButton, activeCount > 0, true);
    }

    private void updatePillStyle(Button btn, boolean selected) {
        btn.setStateListAnimator(null);
        btn.setElevation(0);
        btn.setIncludeFontPadding(false);
        boolean dark = ThemePalette.isDarkMode(this);
        if (selected) {
            btn.setTextColor(Color.WHITE);
            btn.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
            btn.setBackground(round(ThemePalette.getPillSelectedBg(), 16));
        } else {
            btn.setTextColor(dark ? Color.rgb(210, 214, 220) : Color.rgb(44, 52, 48));
            btn.setTypeface(Typeface.DEFAULT, Typeface.NORMAL);
            btn.setBackground(roundWithStroke(
                    dark ? Color.rgb(42, 44, 48) : Color.rgb(245, 247, 246), 16,
                    dark ? Color.rgb(62, 66, 72) : Color.rgb(225, 230, 227)));
        }
    }

    private List<OnlineWorkEntry> worksInCurrentOnlineCategory() {
        List<OnlineWorkEntry> out = new ArrayList<>();
        long nowMs = System.currentTimeMillis();
        CleanupSettings.Values cleanup = CleanupSettings.read(this);
        Set<String> trashedIds = OnlineWorkLifecycle.getTrashedIds(this, nowMs, cleanup.moveAfterMs());
        for (OnlineWorkEntry w : onlineWorks) {
            if (trashedIds.contains(w.id)) continue;
            if (matchesOnlineCategory(w, selectedOnlineCategory)) out.add(w);
        }
        return out;
    }

    private boolean matchesOnlineCategory(OnlineWorkEntry work, String catKey) {
        if (WorkCategory.ALL.equals(catKey) || "全部".equals(catKey)) return true;
        if ("待首发".equals(catKey)) return work.useCount == 0;
        if ("已发1次".equals(catKey) || "已发1".equals(catKey)) return work.useCount == 1;
        if ("已发2次".equals(catKey) || "已发2".equals(catKey) || "已用满".equals(catKey)) return work.useCount >= 2;
        String cleanCat = catKey.replace("🌕", "").replace("🇨🇳", "").replace("🎮", "").replace("🏷️", "").trim();
        if ("游戏".equals(cleanCat) || "团建游戏".equals(cleanCat) || catKey.contains("游戏")) {
            return (work.destination != null && work.destination.contains("游戏"))
                    || (work.categoryRaw != null && work.categoryRaw.contains("游戏"));
        }
        if (catKey.equals(work.destination) || cleanCat.equals(work.destination)) return true;
        return work.categoryRaw != null && !work.categoryRaw.isEmpty()
                && (catKey.equals(work.categoryRaw) || cleanCat.equals(work.categoryRaw));
    }

    private void showOnlineFilterDialog() {
        if (isFinishing()) return;

        // 本地模式保留简洁季节/流量弹窗
        if (!isOnlineMode) {
            showSimpleLegacyFilterDialog();
            return;
        }

        final List<OnlineWorkEntry> baseWorks = worksInCurrentOnlineCategory();
        final OnlineFilterState.CategoryFilterState slot = currentOnlineFilterSlot();
        final OnlineFilterState.CategoryFilterState draft = slot.copy();
        final boolean[] autoMemFlag = new boolean[]{slot.autoMemory};
        final String[] tagSearchRef = new String[]{""};

        Dialog dialog = new Dialog(this, android.R.style.Theme_Translucent_NoTitleBar);
        dialog.setCancelable(true);
        dialog.setCanceledOnTouchOutside(true);

        FrameLayout rootLayout = new FrameLayout(this);
        rootLayout.setBackgroundColor(ThemePalette.getBackdropColor());
        rootLayout.setOnClickListener(v -> dialog.dismiss());

        LinearLayout cardView = new LinearLayout(this);
        cardView.setOrientation(LinearLayout.VERTICAL);
        int sheetBottomPad = Math.max(dp(18), ScreenInsets.getNavigationBarHeight(this) + dp(12));
        cardView.setPadding(dp(18), dp(8), dp(18), sheetBottomPad);
        cardView.setBackground(ThemePalette.roundTop(ThemePalette.getCardBg(this), 22, getResources().getDisplayMetrics().density));
        cardView.setClickable(true);
        cardView.setFocusable(true);
        cardView.setOnClickListener(v -> {});

        View dragHandle = new View(this);
        boolean handleDark = ThemePalette.isDarkMode(this);
        dragHandle.setBackground(round(handleDark ? Color.rgb(82, 86, 94) : Color.rgb(214, 220, 217), 3));
        LinearLayout.LayoutParams handleLp = new LinearLayout.LayoutParams(dp(38), dp(4));
        handleLp.gravity = Gravity.CENTER_HORIZONTAL;
        handleLp.setMargins(0, dp(2), 0, dp(10));
        cardView.addView(dragHandle, handleLp);

        int sheetHeight = (int) (getResources().getDisplayMetrics().heightPixels * 0.78f);
        FrameLayout.LayoutParams cardParams = new FrameLayout.LayoutParams(-1, sheetHeight, Gravity.BOTTOM);
        rootLayout.addView(cardView, cardParams);

        // ---- 顶部固定区：重置 | 标题 | 关闭 + 实时标签搜索框 ----
        LinearLayout topBar = new LinearLayout(this);
        topBar.setOrientation(LinearLayout.HORIZONTAL);
        topBar.setGravity(Gravity.CENTER_VERTICAL);

        Button resetBtn = new Button(this);
        resetBtn.setStateListAnimator(null);
        resetBtn.setElevation(0);
        resetBtn.setText("重置");
        resetBtn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        resetBtn.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        resetBtn.setTextColor(ThemePalette.getDangerColor(MainActivity.this));
        resetBtn.setBackground(null);
        resetBtn.setPadding(dp(4), dp(4), dp(4), dp(4));
        resetBtn.setMinWidth(0);
        resetBtn.setMinimumWidth(0);
        resetBtn.setAllCaps(false);
        topBar.addView(resetBtn);

        String l1Display = onlineCategoryLabels.get(selectedOnlineCategory);
        if (l1Display == null || l1Display.isEmpty()) l1Display = WorkCategory.ALL.equals(selectedOnlineCategory) ? "全部" : selectedOnlineCategory;
        TextView title = new TextView(this);
        title.setText("筛选 · " + l1Display);
        title.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
        title.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        title.setTextColor(ThemePalette.getTextPrimary(this));
        title.setGravity(Gravity.CENTER);
        topBar.addView(title, new LinearLayout.LayoutParams(0, -2, 1));

        Button cancelBtn = new Button(this);
        cancelBtn.setStateListAnimator(null);
        cancelBtn.setElevation(0);
        cancelBtn.setText("关闭");
        cancelBtn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        cancelBtn.setTextColor(ThemePalette.getTextSecondary(this));
        cancelBtn.setBackground(null);
        cancelBtn.setPadding(dp(4), dp(4), dp(4), dp(4));
        cancelBtn.setMinWidth(0);
        cancelBtn.setMinimumWidth(0);
        cancelBtn.setAllCaps(false);
        cancelBtn.setOnClickListener(v -> dialog.dismiss());
        topBar.addView(cancelBtn);
        cardView.addView(topBar, new LinearLayout.LayoutParams(-1, dp(36)));

        EditText tagSearch = new EditText(this);
        tagSearch.setSingleLine(true);
        tagSearch.setHint("搜索标签 / 月份 / 子目录（如 01月、安吉、滑雪）");
        tagSearch.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        tagSearch.setTextColor(ThemePalette.getTextPrimary(this));
        tagSearch.setHintTextColor(ThemePalette.getTextMuted(this));
        boolean dark = ThemePalette.isDarkMode(this);
        tagSearch.setBackground(roundWithStroke(
                dark ? Color.rgb(34, 34, 36) : Color.rgb(245, 247, 246), 10,
                ThemePalette.getDividerColor(this)));
        tagSearch.setPadding(dp(12), dp(6), dp(12), dp(6));
        LinearLayout.LayoutParams tsLp = new LinearLayout.LayoutParams(-1, dp(36));
        tsLp.setMargins(0, dp(8), 0, dp(10));
        cardView.addView(tagSearch, tsLp);

        // ---- 中间独立滚动区 ----
        ScrollView filterScroll = new ScrollView(this);
        filterScroll.setFillViewport(false);
        filterScroll.setVerticalScrollBarEnabled(false);
        LinearLayout filterContent = new LinearLayout(this);
        filterContent.setOrientation(LinearLayout.VERTICAL);
        filterContent.setPadding(0, 0, dp(2), dp(12));
        filterScroll.addView(filterContent, new ScrollView.LayoutParams(-1, -2));
        cardView.addView(filterScroll, new LinearLayout.LayoutParams(-1, 0, 1));

        // ---- 底部固定区：自动记忆开关 + 清空条件 + 确认筛选 ----
        View divBottom = new View(this);
        divBottom.setBackgroundColor(ThemePalette.getDividerColor(this));
        LinearLayout.LayoutParams dbLp = new LinearLayout.LayoutParams(-1, dp(1));
        dbLp.setMargins(0, dp(8), 0, dp(6));
        cardView.addView(divBottom, dbLp);

        android.widget.CheckBox autoMemCheck = new android.widget.CheckBox(this);
        autoMemCheck.setChecked(autoMemFlag[0]);
        autoMemCheck.setText("自动记忆「" + l1Display + "」的筛选条件");
        autoMemCheck.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
        autoMemCheck.setTextColor(ThemePalette.getTextSecondary(this));
        autoMemCheck.setOnCheckedChangeListener((bw, checked) -> autoMemFlag[0] = checked);
        cardView.addView(autoMemCheck, new LinearLayout.LayoutParams(-1, -2));

        LinearLayout bottomRow = new LinearLayout(this);
        bottomRow.setOrientation(LinearLayout.HORIZONTAL);
        bottomRow.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout.LayoutParams brLp = new LinearLayout.LayoutParams(-1, dp(44));
        brLp.setMargins(0, dp(6), 0, 0);

        Button clearBtn = new Button(this);
        clearBtn.setStateListAnimator(null);
        clearBtn.setElevation(0);
        clearBtn.setText("清空条件");
        clearBtn.setAllCaps(false);
        clearBtn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.5f);
        clearBtn.setTextColor(ThemePalette.getTextPrimary(this));
        clearBtn.setBackground(roundWithStroke(
                dark ? Color.rgb(44, 44, 46) : Color.rgb(244, 246, 245), 14,
                dark ? Color.rgb(62, 66, 72) : Color.rgb(225, 230, 227)));
        LinearLayout.LayoutParams clrLp = new LinearLayout.LayoutParams(0, -1, 1);
        clrLp.setMargins(0, 0, dp(10), 0);
        bottomRow.addView(clearBtn, clrLp);

        Button confirmBtn = new Button(this);
        confirmBtn.setStateListAnimator(null);
        confirmBtn.setElevation(0);
        confirmBtn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14.5f);
        confirmBtn.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        confirmBtn.setTextColor(Color.WHITE);
        confirmBtn.setBackground(ThemePalette.round(ThemePalette.getPillSelectedBg(), 14, getResources().getDisplayMetrics().density));
        confirmBtn.setAllCaps(false);
        bottomRow.addView(confirmBtn, new LinearLayout.LayoutParams(0, -1, 2));
        cardView.addView(bottomRow, brLp);

        final List<String> subOptions = OnlineFilterState.distinctOptions(baseWorks, OnlineFilterState.DIM_SUB);
        final List<String> thirdOptions = OnlineFilterState.distinctOptions(baseWorks, OnlineFilterState.DIM_THIRD);
        final List<OnlineGalleryClient.FacetDefinition> facetDefs =
                (lastFilterOptions != null && lastFilterOptions.facetDefs != null)
                        ? lastFilterOptions.facetDefs : Collections.emptyList();

        // 若当前根目录未下发动态规则 JSON，自动退化显示作品自带的季节/流量标签（通用零配置）
        final Set<String> availSeasons = new LinkedHashSet<>();
        final Set<String> availFlows = new LinkedHashSet<>();
        for (OnlineWorkEntry w : baseWorks) {
            if (w.season != null && !w.season.trim().isEmpty()) availSeasons.add(w.season.trim());
            if (w.flowType != null && !w.flowType.trim().isEmpty()) availFlows.add(w.flowType.trim());
        }

        final Runnable[] renderHolder = new Runnable[1];
        renderHolder[0] = () -> {
            filterContent.removeAllViews();
            String q = tagSearchRef[0] == null ? "" : tagSearchRef[0].trim().toLowerCase(Locale.ROOT);

            int hitCount = 0;
            for (OnlineWorkEntry w : baseWorks) {
                if (draft.matches(w)) hitCount++;
            }
            confirmBtn.setText("确认筛选（命中 " + hitCount + " 套）");

            // 1. 快捷筛选（无搜索词时展示）
            if (q.isEmpty()) {
                TextView qh = text("快捷筛选", 13, true);
                qh.setTextColor(ThemePalette.getTextPrimary(this));
                qh.setPadding(0, dp(4), 0, dp(8));
                filterContent.addView(qh);
                FlowLayout qFlow = new FlowLayout(this);
                qFlow.setHorizontalSpacing(dp(8));
                qFlow.setVerticalSpacing(dp(8));
                String[][] presets = {
                        {"本月作品", "this_month"},
                        {"近两个月", "recent_two_months"},
                        {"未发布", "unpub"},
                        {"清空全部", "clear"}
                };
                int curMonth = java.util.Calendar.getInstance().get(java.util.Calendar.MONTH) + 1;
                for (String[] p : presets) {
                    Button qb = new Button(this);
                    qb.setStateListAnimator(null);
                    qb.setElevation(0);
                    qb.setAllCaps(false);
                    qb.setIncludeFontPadding(false);
                    qb.setText(p[0]);
                    qb.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
                    qb.setMinHeight(0);
                    qb.setMinimumHeight(0);
                    qb.setMinWidth(0);
                    qb.setMinimumWidth(0);
                    qb.setPadding(dp(13), 0, dp(13), 0);
                    if ("clear".equals(p[1])) {
                        qb.setTextColor(ThemePalette.getTextSecondary(this));
                        qb.setBackground(roundWithStroke(
                                dark ? Color.rgb(38, 40, 44) : Color.rgb(248, 249, 249), 16,
                                dark ? Color.rgb(58, 62, 68) : Color.rgb(228, 232, 230)));
                    } else {
                        qb.setTextColor(ThemePalette.getBrandLightText(this));
                        qb.setBackground(round(ThemePalette.getBrandLightBg(this), 16));
                    }
                    qb.setOnClickListener(v -> {
                        draft.applyQuickPreset(p[1], curMonth);
                        renderHolder[0].run();
                    });
                    qFlow.addView(qb, new ViewGroup.LayoutParams(-2, dp(32)));
                }
                filterContent.addView(qFlow, new LinearLayout.LayoutParams(-1, -2));
            }

            // 2. 二级目录（仅当当前一级目录下存在子目录时显示）
            if (!subOptions.isEmpty()) {
                appendFacetGroup(filterContent, "二级目录", OnlineFilterState.DIM_SUB, subOptions, baseWorks, draft, q, renderHolder[0]);
            }
            // 3. 三级目录
            if (!thirdOptions.isEmpty()) {
                appendFacetGroup(filterContent, "三级目录", OnlineFilterState.DIM_THIRD, thirdOptions, baseWorks, draft, q, renderHolder[0]);
            }
            // 4. 月份（01月-12月 + 未标注）
            List<String> monthOpts = new ArrayList<>(OnlineFilterState.ALL_MONTHS);
            boolean hasEmptyMonth = false;
            for (OnlineWorkEntry w : baseWorks) {
                if (OnlineFilterState.resolveMonth(w).isEmpty()) {
                    hasEmptyMonth = true;
                    break;
                }
            }
            if (hasEmptyMonth) monthOpts.add(OnlineFilterState.UNLABELED);
            appendFacetGroup(filterContent, "月份", OnlineFilterState.DIM_MONTH, monthOpts, baseWorks, draft, q, renderHolder[0]);

            // 5. 动态业务维度（来自可选 _gallery_filter_rules.json，零硬编码）
            if (!facetDefs.isEmpty()) {
                for (OnlineGalleryClient.FacetDefinition def : facetDefs) {
                    String dimKey = OnlineFilterState.DIM_FACET_PREFIX + def.key;
                    List<String> opts = OnlineFilterState.distinctOptions(baseWorks, dimKey);
                    if (!opts.isEmpty()) {
                        appendFacetGroup(filterContent, def.label, dimKey, opts, baseWorks, draft, q, def.multi, renderHolder[0]);
                    }
                }
            } else {
                if (!availSeasons.isEmpty()) {
                    appendFacetGroup(filterContent, "季节", OnlineFilterState.DIM_SEASON, new ArrayList<>(availSeasons), baseWorks, draft, q, renderHolder[0]);
                }
                if (!availFlows.isEmpty()) {
                    appendFacetGroup(filterContent, "流量类型", OnlineFilterState.DIM_FLOW, new ArrayList<>(availFlows), baseWorks, draft, q, renderHolder[0]);
                }
            }

            // 6. 发布状态
            appendFacetGroup(filterContent, "发布状态", OnlineFilterState.DIM_PUB,
                    java.util.Arrays.asList(OnlineFilterState.PUB_UNPUBLISHED, OnlineFilterState.PUB_PUBLISHED),
                    baseWorks, draft, q, renderHolder[0]);

            if (filterContent.getChildCount() == 0) {
                TextView none = text("没有找到包含「" + q + "」的标签", 13, false);
                none.setTextColor(ThemePalette.getTextMuted(this));
                none.setGravity(Gravity.CENTER);
                none.setPadding(0, dp(28), 0, dp(28));
                filterContent.addView(none, new LinearLayout.LayoutParams(-1, -2));
            }
        };

        tagSearch.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {}
            @Override public void afterTextChanged(Editable s) {
                tagSearchRef[0] = s == null ? "" : s.toString();
                renderHolder[0].run();
            }
        });

        resetBtn.setOnClickListener(v -> {
            draft.clearFilters();
            tagSearch.setText("");
            renderHolder[0].run();
        });
        clearBtn.setOnClickListener(v -> {
            draft.clearFilters();
            renderHolder[0].run();
        });
        confirmBtn.setOnClickListener(v -> {
            draft.autoMemory = autoMemFlag[0];
            onlineFilterMemory.put(selectedOnlineCategory, draft);
            // 同步清空旧全局季节/流量过滤，避免双轨叠加导致误筛
            selectedSeasons.clear();
            selectedFlowTypes.clear();
            getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                    .remove(PREF_ONLINE_FILTER_SEASONS)
                    .remove(PREF_ONLINE_FILTER_FLOWS)
                    .apply();
            persistOnlineFilterMemory();
            updateFilterButtonStyle();
            applyOnlineCategoryFilter(selectedOnlineCategory);
            int totalActive = draft.activeCount();
            if (totalActive == 0) {
                toast("已清空当前分类筛选条件");
            } else {
                toast("已应用 " + totalActive + " 项筛选，命中 " + currentOnlineFilteredEntries.size() + " 套");
            }
            dialog.dismiss();
        });

        renderHolder[0].run();
        dialog.setContentView(rootLayout);
        android.view.Window win = dialog.getWindow();
        if (win != null) {
            win.setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT);
            win.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
        }
        dialog.show();
    }

    private void appendFacetGroup(LinearLayout container, String title, String dim,
                                  List<String> options, List<OnlineWorkEntry> baseWorks,
                                  OnlineFilterState.CategoryFilterState draft, String tagQuery,
                                  Runnable rerender) {
        appendFacetGroup(container, title, dim, options, baseWorks, draft, tagQuery, true, rerender);
    }

    private void appendFacetGroup(LinearLayout container, String title, String dim,
                                  List<String> options, List<OnlineWorkEntry> baseWorks,
                                  OnlineFilterState.CategoryFilterState draft, String tagQuery,
                                  boolean allowMulti, Runnable rerender) {
        Set<String> selected = draft.selectedSetForDim(dim);
        boolean hasQuery = tagQuery != null && !tagQuery.isEmpty();
        boolean dark = ThemePalette.isDarkMode(this);

        // 保持原始稳定顺序（点击后不强行跳到首位，杜绝指下列表跳动）；无搜索时自动隐藏 0 计数未选项
        List<String> visibleOpts = new ArrayList<>();
        Map<String, Integer> countMap = new java.util.HashMap<>();
        int hiddenZero = 0;
        for (String o : options) {
            int cnt = OnlineFilterState.countFacet(baseWorks, draft, dim, o);
            boolean isSel = selected.contains(o);
            countMap.put(o, cnt);
            if (hasQuery) {
                if (isSel || o.toLowerCase(Locale.ROOT).contains(tagQuery)) {
                    visibleOpts.add(o);
                }
            } else if (cnt > 0 || isSel) {
                visibleOpts.add(o);
            } else {
                hiddenZero++;
            }
        }
        if (hasQuery && visibleOpts.isEmpty()) return;
        if (!hasQuery && visibleOpts.isEmpty() && selected.isEmpty()) return;

        // 将「未标注」稳定置于本组末尾
        List<String> ordered = new ArrayList<>();
        boolean hasUnlabeled = false;
        for (String o : visibleOpts) {
            if (OnlineFilterState.UNLABELED.equals(o)) {
                hasUnlabeled = true;
            } else {
                ordered.add(o);
            }
        }
        if (hasUnlabeled) ordered.add(OnlineFilterState.UNLABELED);
        if (!hasQuery) {
            ordered.add(0, "全部");
        }

        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setPadding(0, dp(16), 0, dp(8));
        TextView heading = text(title, 13, true);
        heading.setTextColor(ThemePalette.getTextPrimary(this));
        header.addView(heading, new LinearLayout.LayoutParams(0, -2, 1));
        String badgeText = !selected.isEmpty()
                ? ("已选 " + selected.size() + " 项")
                : (allowMulti ? "可多选" : "单选");
        TextView badge = text(badgeText, 12, !selected.isEmpty());
        badge.setTextColor(selected.isEmpty() ? ThemePalette.getTextMuted(this) : ThemePalette.getBrandLightText(this));
        header.addView(badge, new LinearLayout.LayoutParams(-2, -2));
        container.addView(header, new LinearLayout.LayoutParams(-1, -2));

        FlowLayout flow = new FlowLayout(this);
        flow.setHorizontalSpacing(dp(8));
        flow.setVerticalSpacing(dp(8));
        for (String opt : ordered) {
            final boolean isAll = "全部".equals(opt);
            int cnt = isAll ? 0 : (countMap.containsKey(opt) ? countMap.get(opt) : 0);
            boolean isSel = isAll ? selected.isEmpty() : selected.contains(opt);
            boolean isUnlabeled = OnlineFilterState.UNLABELED.equals(opt);

            Button chip = new Button(this);
            chip.setAllCaps(false);
            chip.setSingleLine(true);
            chip.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
            chip.setMinHeight(0);
            chip.setMinimumHeight(0);
            chip.setMinWidth(0);
            chip.setMinimumWidth(0);
            chip.setGravity(Gravity.CENTER);
            chip.setPadding(dp(12), 0, dp(12), 0);
            if (isAll) {
                chip.setText("全部");
            } else {
                String labelStr = opt + "  " + cnt;
                android.text.SpannableString ss = new android.text.SpannableString(labelStr);
                int cStart = labelStr.length() - String.valueOf(cnt).length();
                ss.setSpan(new android.text.style.RelativeSizeSpan(0.86f), cStart, labelStr.length(), android.text.Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
                ss.setSpan(new android.text.style.ForegroundColorSpan(
                        isSel ? Color.argb(215, 255, 255, 255)
                              : (dark ? Color.rgb(138, 144, 154) : Color.rgb(122, 134, 128))),
                        cStart, labelStr.length(), android.text.Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
                chip.setText(ss);
            }
            updatePillStyle(chip, isSel);
            if (!isSel && isUnlabeled) {
                chip.setBackground(roundWithStroke(
                        dark ? Color.rgb(34, 36, 40) : Color.rgb(250, 251, 250), 16,
                        dark ? Color.rgb(66, 70, 76) : Color.rgb(218, 222, 220)));
                chip.setTextColor(dark ? Color.rgb(160, 165, 174) : Color.rgb(108, 118, 112));
            }
            if (!isAll && !isSel && cnt == 0) {
                chip.setAlpha(0.45f);
            }
            chip.setOnClickListener(v -> {
                if (isAll) {
                    draft.clearDim(dim);
                } else {
                    Set<String> target = draft.selectedSetForDim(dim);
                    if (!target.remove(opt)) {
                        if (!allowMulti) target.clear();
                        target.add(opt);
                    }
                }
                rerender.run();
            });
            flow.addView(chip, new ViewGroup.LayoutParams(-2, dp(33)));
        }
        container.addView(flow, new LinearLayout.LayoutParams(-1, -2));
    }

    private void showSimpleLegacyFilterDialog() {
        Map<String, Integer> seasonCounts = new HashMap<>();
        Map<String, Integer> flowCounts = new HashMap<>();
        for (String s : ALL_SEASON_OPTIONS) seasonCounts.put(s, 0);
        for (String f : ALL_FLOW_OPTIONS) flowCounts.put(f, 0);
        if (renderedWorks != null) {
            for (WorkLibrary.WorkEntry work : renderedWorks) {
                if (pendingTrashIds.contains(work.id)) continue;
                String s = normalizeSeasonLabel(null, work.name + " " + work.getFolderName());
                String f = inferWorkFlowType(work.name + " " + work.getFolderName());
                seasonCounts.put(s, seasonCounts.getOrDefault(s, 0) + 1);
                flowCounts.put(f, flowCounts.getOrDefault(f, 0) + 1);
            }
        }
        final Set<String> tempSeasons = new HashSet<>(selectedSeasons);
        final Set<String> tempFlows = new HashSet<>(selectedFlowTypes);
        Dialog dialog = new Dialog(this, android.R.style.Theme_Translucent_NoTitleBar);
        dialog.setCancelable(true);
        dialog.setCanceledOnTouchOutside(true);
        FrameLayout rootLayout = new FrameLayout(this);
        rootLayout.setBackgroundColor(ThemePalette.getBackdropColor());
        rootLayout.setOnClickListener(v -> dialog.dismiss());
        LinearLayout cardView = new LinearLayout(this);
        cardView.setOrientation(LinearLayout.VERTICAL);
        cardView.setPadding(dp(18), dp(16), dp(18), Math.max(dp(24), ScreenInsets.getNavigationBarHeight(this) + dp(16)));
        cardView.setBackground(ThemePalette.roundTop(ThemePalette.getCardBg(this), 18, getResources().getDisplayMetrics().density));
        cardView.setClickable(true);
        rootLayout.addView(cardView, new FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM));

        TextView title = text("本地作品标签筛选", 16, true);
        title.setGravity(Gravity.CENTER);
        cardView.addView(title, new LinearLayout.LayoutParams(-1, dp(32)));
        LinearLayout seasonRow = new LinearLayout(this);
        seasonRow.setOrientation(LinearLayout.HORIZONTAL);
        for (String opt : ALL_SEASON_OPTIONS) {
            Button b = new Button(this);
            b.setAllCaps(false);
            b.setText(opt + "(" + seasonCounts.getOrDefault(opt, 0) + ")");
            b.setTextSize(11);
            updatePillStyle(b, tempSeasons.contains(opt));
            b.setOnClickListener(v -> {
                if (!tempSeasons.remove(opt)) tempSeasons.add(opt);
                updatePillStyle(b, tempSeasons.contains(opt));
            });
            seasonRow.addView(b, new LinearLayout.LayoutParams(0, dp(36), 1));
        }
        cardView.addView(seasonRow, margins(0, dp(10), 0, dp(10)));
        Button confirmBtn = new Button(this);
        confirmBtn.setText("确认筛选");
        confirmBtn.setTextColor(Color.WHITE);
        confirmBtn.setBackground(ThemePalette.round(ThemePalette.getPillSelectedBg(), 12, getResources().getDisplayMetrics().density));
        confirmBtn.setOnClickListener(v -> {
            selectedSeasons.clear();
            selectedSeasons.addAll(tempSeasons);
            selectedFlowTypes.clear();
            selectedFlowTypes.addAll(tempFlows);
            getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                    .putStringSet(PREF_ONLINE_FILTER_SEASONS, new HashSet<>(selectedSeasons))
                    .putStringSet(PREF_ONLINE_FILTER_FLOWS, new HashSet<>(selectedFlowTypes)).apply();
            updateFilterButtonStyle();
            applyCategoryFilter(selectedCategory);
            dialog.dismiss();
        });
        cardView.addView(confirmBtn, new LinearLayout.LayoutParams(-1, dp(44)));
        dialog.setContentView(rootLayout);
        android.view.Window win = dialog.getWindow();
        if (win != null) {
            win.setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT);
            win.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
        }
        dialog.show();
    }

    // ---- DSH-111：在线相册自动刷新 ----
    // 用户口径：「新增的作品，无论是手动移动文件夹进去，还是添加什么东西，手机端都能自动刷新」
    // 做法：页面在前台时每 30 秒问电脑一句「你那儿变了吗」（一个极轻的 /status 请求，
    //       只取 totalWorks + watchdog.lastChangeAt），**变了才调 refreshOnlineWorks**。
    //       没变就完全不动 UI —— 不会把用户正在看的列表拽回去，也不会闪状态栏。
    /** 记一笔「用户刚操作过」，自动刷新先让路 */
    private void noteUserTouch() {
        lastUserTouchMs = System.currentTimeMillis();
    }

    /** 现在适不适合自动刷新：前台 + 在线首屏 + 没在搜索 + 没刚动过 */
    private boolean canAutoRefreshNow() {
        if (!isVisible || !isOnlineMode) return false;
        if (showingTrash || showingOnlineRecycle || fileMode) return false;
        if (searchInput != null && searchInput.isFocused()) return false;
        if (System.currentTimeMillis() - lastUserTouchMs < AUTO_REFRESH_QUIET_MS) return false;
        return true;
    }

    private void startOnlineAutoRefresh() {
        stopOnlineAutoRefresh();
        lastServerFingerprint = null;   // 第一轮只记指纹（onStart 刚刷过列表）
        onlineAutoRefreshRunnable = new Runnable() {
            @Override
            public void run() {
                if (!isVisible || !isOnlineMode) {
                    stopOnlineAutoRefresh();
                    return;
                }
                if (canAutoRefreshNow()) pollForOnlineChanges();
                uiHandler.postDelayed(this, ONLINE_AUTO_REFRESH_INTERVAL_MS);
            }
        };
        uiHandler.postDelayed(onlineAutoRefreshRunnable, ONLINE_AUTO_REFRESH_INTERVAL_MS);
    }

    private void stopOnlineAutoRefresh() {
        if (onlineAutoRefreshRunnable != null) {
            uiHandler.removeCallbacks(onlineAutoRefreshRunnable);
            onlineAutoRefreshRunnable = null;
        }
    }

    /** 问一句「变了吗」，不变就什么都不做；同时保持跨端视图模式同频联动 */
    private void pollForOnlineChanges() {
        onlineClient.fetchServerFingerprint(new OnlineGalleryClient.Callback<String>() {
            @Override
            public void onSuccess(String fingerprint) {
                if (!canAutoRefreshNow()) return;   // 请求期间用户开始操作了，这次算了
                boolean first = lastServerFingerprint == null;
                boolean same = fingerprint.equals(lastServerFingerprint);
                lastServerFingerprint = fingerprint;
                if (first) {
                    // 首次指纹可能晚于服务端后台扫描完成；若列表响应携带的 revision 已旧，补拉一次。
                    if (onlineClient.hasServerScanAdvancedSinceLastWorksFetch()) refreshOnlineWorks(false);
                    return;
                }
                if (same) return;
                refreshOnlineWorks(false);
            }

            @Override
            public void onError(Exception error) {
                // 旧地址失效或电脑恢复上线时，触发受退避控制的自动重发现。
                if (canAutoRefreshNow()) tryAutoDiscoverPc();
            }
        });

        // 视图模式跨端实时联动同步探测
        onlineClient.fetchViewState(new OnlineGalleryClient.Callback<OnlineGalleryClient.ViewStateResult>() {
            @Override
            public void onSuccess(OnlineGalleryClient.ViewStateResult res) {
                if (!canAutoRefreshNow() || res == null) return;
                if (res.updatedAt > lastRemoteViewStateUpdatedAt && res.viewMode != null && !res.viewMode.isEmpty()) {
                    if (!res.viewMode.equals(currentViewMode)) {
                        lastRemoteViewStateUpdatedAt = res.updatedAt;
                        applyViewMode(res.viewMode, true);
                        toast("已同步电脑端视图：" + viewModeLabel(res.viewMode));
                    }
                }
            }

            @Override
            public void onError(Exception error) {}
        });
    }

    private void applyCategoryFilter(String folderKey) {
        if (fileMode || showingTrash) return;
        if (renderedWorks == null || renderedWorks.isEmpty()) {
            refreshWorks();
            return;
        }
        String query = searchQuery == null ? "" : searchQuery.trim().toLowerCase(Locale.ROOT);
        String[] tokens = query.isEmpty() ? new String[0] : query.split("\\s+");

        // If a specific folder is selected, check if user searched for something outside this folder
        // If current folder has 0 matches for this search query, but ALL works has matches,
        // automatically switch to ALL so user sees the results!
        if (!WorkCategory.ALL.equals(folderKey) && tokens.length > 0) {
            boolean hasMatchesInCurrent = false;
            boolean hasMatchesInAll = false;
            for (WorkLibrary.WorkEntry entry : renderedWorks) {
                if (pendingTrashIds.contains(entry.id)) continue;
                if (matchesSearchTokens(entry.name, entry.getFolderName(), tokens)) {
                    hasMatchesInAll = true;
                    if (folderKey.equals(entry.getFolderName())) {
                        hasMatchesInCurrent = true;
                        break;
                    }
                }
            }
            if (!hasMatchesInCurrent && hasMatchesInAll) {
                selectedCategory = WorkCategory.ALL;
                folderKey = WorkCategory.ALL;
                for (Map.Entry<String, Button> item : categoryButtons.entrySet()) {
                    applyCategoryButtonStyle(item.getValue(), item.getKey().equals(selectedCategory));
                }
            }
        }

        List<WorkLibrary.WorkEntry> filtered = filterAndSortLocalWorks(
                renderedWorks, folderKey, searchQuery, currentSortKey);

        renderWorksCards(filtered, false);
        if (contentScroll != null) {
            contentScroll.scrollTo(0, 0);
        }
    }

    private View workCard(WorkLibrary.WorkEntry work) {
        LinearLayout card = card();
        card.setTag(work.id);
        card.setOrientation(LinearLayout.VERTICAL);
        boolean selected = selectedWorkIds.contains(work.id);
        boolean selecting = !selectedWorkIds.isEmpty() && !showingTrash;
        if (selected) {
            card.setBackground(roundWithStroke(
                    ThemePalette.getDangerSoftBg(MainActivity.this), 16, ThemePalette.getDangerSoftStroke(MainActivity.this)));
            card.setElevation(dp(2));
        } else if (!showingTrash && work.used) {
            card.setBackground(roundWithStroke(
                    ThemePalette.getCardUsedBg(MainActivity.this), 16, ThemePalette.getCardUsedStroke(MainActivity.this)));
            card.setElevation(0);
        }
        LinearLayout nameRow = new LinearLayout(this);
        nameRow.setOrientation(LinearLayout.HORIZONTAL);
        nameRow.setGravity(Gravity.TOP);
        String displayTitle = formatDisplayTitle(work.name);
        String title = work.used ? "📌 " + displayTitle : displayTitle;
        TextView name = text(title, 14, true);
        name.setMaxLines(1);
        nameRow.addView(name, new LinearLayout.LayoutParams(0, -2, 1));
        CheckBox checkBox = new CheckBox(this);
        checkBox.setButtonTintList(new ColorStateList(
                new int[][]{new int[]{android.R.attr.state_checked}, new int[]{}},
                new int[]{ThemePalette.getDangerColor(MainActivity.this), ThemePalette.getTextSecondary(MainActivity.this)}));
        checkBox.setChecked(selected);
        checkBox.setVisibility(selecting ? View.VISIBLE : View.GONE);
        checkBox.setContentDescription(selected ? "取消选择" : "选择作品");
        nameRow.addView(checkBox, new LinearLayout.LayoutParams(dp(42), dp(42)));
        card.addView(nameRow);

        card.addView(previewStrip(work), margins(0, dp(2), 0, dp(2)));
        int localUsedCount = work.xhsShareCount + work.douyinShareCount;
        // 元信息统一口径（与 iOS `configure` 逐字一致）：
        // `📱 手机本地 · N 图 · 使用态` + 日期后缀。
        String detail = "📱 手机本地 · " + work.images.size() + " 图 · "
                + (localUsedCount > 0 ? "已使用 " + localUsedCount + " 次" : "未使用");
        String localDate = extractTimestampBadge(work.name);
        if (!localDate.isEmpty()) detail += " · " + localDate;
        if (showingTrash && work.isGarbage()) {
            // 与在线回收站垃圾条目对齐：展示已写入手机本地元数据的垃圾备注
            detail += " · 🗑️ 垃圾样本\n垃圾备注：" + work.garbageRemark;
        }
        // DSH-093 A2：这里原本判 work.used，与上面状态行的 localUsedCount > 0 不是一个口径，
        // 会出现「未使用」下面挂着「✓ 小红书 0 · 抖音 0」+ 自动删除倒计时的自相矛盾显示。
        if (localUsedCount > 0) {
            detail += "\n✓ 小红书 " + work.xhsShareCount + " · 抖音 " + work.douyinShareCount;
            detail += "\n" + deleteCountdown(work);
        }
        else if (work.trashedDate != null) detail += "\n等待自动清理";
        else if (!work.warning.isEmpty()) detail += "\n请检查多个 TXT";
        TextView meta = text(detail, 12, false);
        meta.setTextColor(work.sharedDate == null ? ThemePalette.getTextMuted(MainActivity.this) : ThemePalette.getTextSecondary(MainActivity.this));
        LinearLayout.LayoutParams metaParams = new LinearLayout.LayoutParams(-1, -2);
        metaParams.setMargins(0, dp(3), 0, dp(5));
        card.addView(meta, metaParams);
        String actionText = selecting ? (selected ? "已选择" : "选择") : "恢复";
        Button action = smallButton(actionText, false);
        action.setOnClickListener(v -> {
            if (!selectedWorkIds.isEmpty() && !showingTrash) toggleWorkSelection(work.id);
            else if (showingTrash) restore(work.id);
        });
        View.OnLongClickListener select = v -> {
            if (showingTrash) return false;
            toggleWorkSelection(work.id);
            if (!selectedWorkIds.isEmpty()) toast("已进入多选，可继续勾选作品");
            return true;
        };
        checkBox.setOnClickListener(v -> toggleWorkSelection(work.id));
        View.OnClickListener openOrSelect = v -> {
            if (!selectedWorkIds.isEmpty()) toggleWorkSelection(work.id);
            else if (!showingTrash) openPreview(work);
        };
        card.setOnClickListener(openOrSelect);
        nameRow.setOnClickListener(openOrSelect);
        name.setOnClickListener(openOrSelect);
        meta.setOnClickListener(openOrSelect);
        card.setOnLongClickListener(select);
        name.setOnLongClickListener(select);
        meta.setOnLongClickListener(select);
        action.setOnLongClickListener(select);
        if (showingTrash) {
            // 与在线回收站卡片严格对齐：恢复 / 备注 / 复制路径 三项按钮
            FlowLayout trashRow = new FlowLayout(this);
            trashRow.setClipChildren(false);
            trashRow.setClipToPadding(false);
            trashRow.setHorizontalSpacing(dp(8));
            trashRow.setVerticalSpacing(dp(8));

            Button restoreBtn = compactButton("恢复", true);
            restoreBtn.setContentDescription("恢复作品到列表");
            restoreBtn.setOnClickListener(v -> restore(work.id));
            trashRow.addView(restoreBtn, new ViewGroup.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));

            Button remarkBtn = new Button(this);
            remarkBtn.setText(work.isGarbage() ? "改备注" : "备注");
            styleNeumorphicButton(remarkBtn, STYLE_MUTED_GRAY);
            remarkBtn.setContentDescription("填写垃圾备注，写入手机本地元数据");
            remarkBtn.setOnClickListener(v -> promptRemarkLocalTrash(work));
            trashRow.addView(remarkBtn, new ViewGroup.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));

            String trashPath = work.directory != null ? work.directory.getAbsolutePath() : "";
            trashRow.addView(copyPathButton(trashPath, "手机本地作品"),
                    new ViewGroup.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));

            LinearLayout.LayoutParams trashRowParams = new LinearLayout.LayoutParams(-1, -2);
            trashRowParams.setMargins(0, dp(8), 0, dp(2));
            card.addView(trashRow, trashRowParams);
        } else if (selecting) {
            card.addView(action, new LinearLayout.LayoutParams(-1, dp(44)));
        } else {
            card.addView(albumLabelRow(work.workLabels, work.images.size()));
            FlowLayout platformRow = new FlowLayout(this);
            platformRow.setClipChildren(false);
            platformRow.setClipToPadding(false);
            // 【2026-09-23】版本按钮 = 解析结果的**原始顺序**（文案.txt 里版本块的先后顺序），
            // 不排序、不摘项。按钮的 height 用 WRAP_CONTENT：单行时由 `styleNeumorphicButton`
            // 的 `setMinHeight(dp(36))` 兜底 36dp，需要折成两行时自动长高，不会被裁。
            platformRow.setCenterRows(true);
            platformRow.setHorizontalSpacing(dp(4));
            platformRow.setVerticalSpacing(dp(4));
            List<PlatformCopyParser.AvailableItem> rawPlatforms =
                    PlatformCopyParser.parseAvailablePlatforms(work.text);
            List<PlatformCopyParser.AvailableItem> availablePlatforms =
                    enrichPlatformSuite(rawPlatforms, work.text, work.name);
            for (PlatformCopyParser.AvailableItem item : availablePlatforms) {
                int clickCount = 0;
                if (item.platform == PlatformCopyParser.Platform.DOUYIN) {
                    clickCount = work.douyinShareCount;
                } else if (item.platform == PlatformCopyParser.Platform.XHS
                        || item.platform == PlatformCopyParser.Platform.XHS_2
                        || item.platform == PlatformCopyParser.Platform.XHS_3) {
                    clickCount = work.xhsShareCount;
                }
                boolean numbered = PlatformCopyParser.albumSlot(item.buttonLabel) != 0;
                Button btn = albumCopyButton(item, numbered
                        ? work.usedCopyVersions.contains(item.buttonLabel) : clickCount > 0);
                final String copyForPlatform = (item.copyText != null && !item.copyText.isEmpty())
                        ? item.copyText : PlatformCopyParser.extractPlatformCopy(work.text, item.platform);
                btn.setOnClickListener(v -> {
                    openShare(work, item.buttonLabel, copyForPlatform);
                });
                btn.setOnLongClickListener(v -> {
                    showCopyPreviewDialog(work.name, item.buttonLabel, copyForPlatform, null, updatedCopy -> {
                            openShare(work, item.buttonLabel, updatedCopy);
                    });
                    return true;
                });
                platformRow.addView(btn, new ViewGroup.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
            }
            Button reset = new Button(this);
            styleAlbumAction(reset, "重置状态", false);
            reset.setContentDescription("重置作品状态为未发布");
            reset.setOnClickListener(v -> confirmResetWork(work.id));
            Button delete = new Button(this);
            styleAlbumAction(delete, "删除", true);
            delete.setContentDescription("删除作品，移到回收站");
            delete.setOnClickListener(v -> confirmMoveWorkToTrash(work.id));
            // 本地作品底部三按钮与在线卡片保持同一顺序与居中布局。
            String localPath = work.directory != null ? work.directory.getAbsolutePath() : "";
            Button copyPath = copyPathButton(localPath, "手机本地作品");
            styleAlbumAction(copyPath, "复制路径", false);
            LinearLayout.LayoutParams platformRowParams = new LinearLayout.LayoutParams(-1, -2);
            platformRowParams.setMargins(0, dp(8), 0, dp(2));
            card.addView(platformRow, platformRowParams);

            LinearLayout bottomActionRow = new LinearLayout(this);
            bottomActionRow.setOrientation(LinearLayout.HORIZONTAL);
            bottomActionRow.setGravity(Gravity.CENTER_VERTICAL);
            LinearLayout.LayoutParams bottomParams = new LinearLayout.LayoutParams(-1, -2);
            bottomParams.setMargins(0, dp(4), 0, dp(2));
            for (int bIdx = 0; bIdx < 3; bIdx++) {
                Button target = bIdx == 0 ? reset : (bIdx == 1 ? copyPath : delete);
                LinearLayout.LayoutParams actionParams = new LinearLayout.LayoutParams(0, dp(48), 1f);
                actionParams.setMargins(bIdx == 0 ? 0 : dp(4), 0, bIdx == 2 ? 0 : dp(4), 0);
                bottomActionRow.addView(target, actionParams);
            }
            card.addView(bottomActionRow, bottomParams);
        }
        return card;
    }

    private View previewStrip(WorkLibrary.WorkEntry work) {
        HorizontalScrollView scroll = new HorizontalScrollView(this);
        scroll.setTag("image_swipe_zone");
        scroll.setHorizontalScrollBarEnabled(false);
        scroll.setFillViewport(false);
        scroll.setClipChildren(true);
        scroll.setClipToPadding(true);

        LinearLayout strip = new LinearLayout(this);
        strip.setOrientation(LinearLayout.HORIZONTAL);
        strip.setGravity(Gravity.CENTER_VERTICAL);
        strip.setPadding(0, 0, dp(2), 0);
        strip.setClipChildren(true);
        strip.setClipToPadding(true);
        final List<Runnable> deferredLoads = new ArrayList<>();
        for (int index = 0; index < work.images.size(); index++) {
            String imageName = work.images.get(index);
            ImageView thumbnail = new ImageView(this);
            thumbnail.setScaleType(ImageView.ScaleType.CENTER_CROP);
            thumbnail.setBackground(roundWithStroke(
                    ThemePalette.getCardBg(MainActivity.this), 10, ThemePalette.getCardStroke(MainActivity.this)));
            thumbnail.setClipToOutline(true);
            thumbnail.setContentDescription("预览第 " + (index + 1) + " 张图片");
            File imageFile = new File(work.directory, imageName);
            if (index < 4) {
                loadThumbnailAsync(imageFile, dp(68), thumbnail);
            } else {
                String path = imageFile.getAbsolutePath();
                Bitmap cached = THUMBNAIL_CACHE.get(path);
                if (cached != null && !cached.isRecycled()) {
                    thumbnail.setImageBitmap(cached);
                } else {
                    deferredLoads.add(() -> loadThumbnailAsync(imageFile, dp(68), thumbnail));
                }
            }
            final int imageIndex = index;
            thumbnail.setOnClickListener(v -> openPreview(work, imageIndex));
            LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(dp(68), dp(68));
            if (index > 0) params.setMargins(dp(7), 0, 0, 0);
            strip.addView(thumbnail, params);
        }
        if (!deferredLoads.isEmpty()) {
            scroll.setOnScrollChangeListener((v, scrollX, scrollY, oldScrollX, oldScrollY) -> {
                if (scrollX > dp(20)) {
                    scroll.setOnScrollChangeListener(null);
                    for (Runnable task : deferredLoads) {
                        task.run();
                    }
                }
            });
        }
        scroll.addView(strip, new HorizontalScrollView.LayoutParams(-2, dp(68)));
        return scroll;
    }

    private void loadThumbnailAsync(File image, int targetPx, ImageView targetView) {
        if (!image.isFile()) {
            targetView.setImageDrawable(null);
            return;
        }
        String path = image.getAbsolutePath();
        targetView.setTag(path);
        Bitmap cached = THUMBNAIL_CACHE.get(path);
        if (cached != null && !cached.isRecycled()) {
            targetView.setImageBitmap(cached);
            return;
        }
        targetView.setImageDrawable(null);
        THUMBNAIL_EXECUTOR.execute(() -> {
            try {
                android.os.Process.setThreadPriority(android.os.Process.THREAD_PRIORITY_BACKGROUND);
            } catch (Throwable ignored) { }
            if (!path.equals(targetView.getTag())) return;
            Bitmap decoded = decodeThumbnail(image, targetPx);
            if (decoded != null) {
                THUMBNAIL_CACHE.put(path, decoded);
                runOnUiThread(() -> {
                    if (path.equals(targetView.getTag())) {
                        targetView.setImageBitmap(decoded);
                    }
                });
            }
        });
    }

    private Bitmap decodeThumbnail(File image, int targetPx) {
        try {
            if (!image.isFile()) return null;
            BitmapFactory.Options bounds = new BitmapFactory.Options();
            bounds.inJustDecodeBounds = true;
            BitmapFactory.decodeFile(image.getAbsolutePath(), bounds);
            if (bounds.outWidth <= 0 || bounds.outHeight <= 0) return null;
            int sample = 1;
            while (bounds.outWidth / sample > targetPx * 2 || bounds.outHeight / sample > targetPx * 2) {
                sample *= 2;
            }
            BitmapFactory.Options options = new BitmapFactory.Options();
            options.inSampleSize = Math.max(1, sample);
            options.inPreferredConfig = Bitmap.Config.RGB_565;
            return BitmapFactory.decodeFile(image.getAbsolutePath(), options);
        } catch (Throwable t) {
            return null;
        }
    }

    static String formatFolderLabel(String name) {
        if (name == null || name.trim().isEmpty() || WorkCategory.ALL.equals(name)) {
            return "全部";
        }
        return name.trim();
    }

    private void updateCategoryCounts(List<WorkLibrary.WorkEntry> entries) {
        if (isOnlineMode) return;
        Map<String, Integer> folderCounts = new LinkedHashMap<>();
        for (WorkLibrary.WorkEntry entry : entries) {
            String folder = entry.getFolderName();
            if (folder != null && !folder.trim().isEmpty()) {
                folder = folder.trim();
                folderCounts.put(folder, folderCounts.getOrDefault(folder, 0) + 1);
            }
        }
        if (!WorkCategory.ALL.equals(selectedCategory) && !folderCounts.containsKey(selectedCategory)) {
            selectedCategory = WorkCategory.ALL;
        }

        categoryBar.removeAllViews();
        categoryButtons.clear();
        categoryLabels.clear();

        String allLabel = "全部 " + entries.size();
        Button allButton = createCategoryButton(WorkCategory.ALL, "全部", allLabel, WorkCategory.ALL.equals(selectedCategory));
        categoryBar.addView(allButton);
        categoryButtons.put(WorkCategory.ALL, allButton);
        categoryLabels.put(WorkCategory.ALL, "全部");

        for (Map.Entry<String, Integer> item : folderCounts.entrySet()) {
            String folderName = item.getKey();
            int count = item.getValue();
            String formatted = formatFolderLabel(folderName);
            String fullLabel = formatted + " " + count;
            boolean isSelected = folderName.equals(selectedCategory);
            Button folderButton = createCategoryButton(folderName, formatted, fullLabel, isSelected);
            categoryBar.addView(folderButton);
            categoryButtons.put(folderName, folderButton);
            categoryLabels.put(folderName, formatted);
        }
    }

    public void switchToNextCategory() {
        if (categoryButtons.size() <= 1 || fileMode || showingTrash) return;
        List<String> keys = new ArrayList<>(categoryButtons.keySet());
        int currentIndex = keys.indexOf(selectedCategory);
        if (currentIndex < 0) currentIndex = 0;
        if (currentIndex + 1 >= keys.size()) return;
        selectCategory(keys.get(currentIndex + 1), true);
    }

    public void switchToPreviousCategory() {
        if (categoryButtons.size() <= 1 || fileMode || showingTrash) return;
        List<String> keys = new ArrayList<>(categoryButtons.keySet());
        int currentIndex = keys.indexOf(selectedCategory);
        if (currentIndex <= 0) return;
        selectCategory(keys.get(currentIndex - 1), true);
    }

    private void selectCategory(String folderKey, boolean showToast) {
        if (folderKey == null || !categoryButtons.containsKey(folderKey)) return;
        if (folderKey.equals(selectedCategory)) return;
        selectedCategory = folderKey;
        for (Map.Entry<String, Button> item : categoryButtons.entrySet()) {
            applyCategoryButtonStyle(item.getValue(), item.getKey().equals(selectedCategory));
        }
        applyCategoryFilter(selectedCategory);
        Button activeBtn = categoryButtons.get(folderKey);
        if (activeBtn != null && categoryScrollView != null) {
            int scrollX = activeBtn.getLeft() - (categoryScrollView.getWidth() - activeBtn.getWidth()) / 2;
            categoryScrollView.smoothScrollTo(Math.max(0, scrollX), 0);
        }
        if (showToast) {
            String displayBase = categoryLabels.get(folderKey);
            if (displayBase == null) displayBase = folderKey;
            toast("已显示 " + displayBase);
        }
    }

    private Button createCategoryButton(String folderKey, String displayBase, String buttonText, boolean isSelected) {
        Button button = new Button(this);
        button.setText(buttonText);
        button.setAllCaps(false);
        button.setTextSize(12);
        button.setSingleLine(true);
        button.setEllipsize(null);
        button.setMinHeight(dp(36));
        button.setMinimumHeight(dp(36));
        button.setMinWidth(0);
        button.setMinimumWidth(dp(44));
        button.setPadding(dp(10), dp(2), dp(10), dp(2));
        button.setStateListAnimator(null);
        button.setElevation(0);
        button.setGravity(Gravity.CENTER);
        applyCategoryButtonStyle(button, isSelected);

        button.setOnClickListener(v -> selectCategory(folderKey, true));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-2, -2);
        params.setMargins(dp(2), 0, dp(2), 0);
        button.setLayoutParams(params);
        return button;
    }

    private void applyCategoryButtonStyle(Button button, boolean isSelected) {
        button.setBackground(isSelected ? round(ThemePalette.getBrandLightBg(this), 14) : null);
        button.setTextColor(isSelected ? ThemePalette.getBrandLightText(this) : ThemePalette.getTextSecondary(this));
        button.setTypeface(Typeface.DEFAULT, isSelected ? Typeface.BOLD : Typeface.NORMAL);
    }

    private void showPullProgress(float progress, boolean ready) {
        if (refreshIndicator == null) return;
        refreshSpinner.setVisibility(View.GONE);
        refreshIndicatorText.setText(ready ? "松开刷新" : "下拉刷新");
        refreshIndicator.setAlpha(Math.max(0.18f, progress));
        refreshIndicator.setScaleX(0.92f + 0.08f * progress);
        refreshIndicator.setScaleY(0.92f + 0.08f * progress);
    }

    private void beginVisibleRefresh() {
        refreshIndicator.animate().cancel();
        refreshIndicator.setAlpha(1f);
        refreshIndicator.setScaleX(1f);
        refreshIndicator.setScaleY(1f);
        refreshSpinner.setVisibility(View.VISIBLE);
        refreshIndicatorText.setText(fileMode ? "正在刷新文件…"
                : showingTrash ? "正在刷新回收站…" : "正在刷新作品…");
    }

    private void finishVisibleRefresh(String result) {
        if (contentScroll == null || refreshIndicator == null
                || refreshSpinner.getVisibility() != View.VISIBLE) return;
        refreshSpinner.setVisibility(View.GONE);
        refreshIndicatorText.setText(result);
        uiHandler.postDelayed(() -> {
            contentScroll.finishRefresh();
            refreshIndicator.animate().alpha(0f).setDuration(180).start();
        }, 520);
    }

    private String deleteCountdown(WorkLibrary.WorkEntry work) {
        long remaining = CleanupSettings.read(this).deleteAfterMs()
                - Math.max(0, System.currentTimeMillis() - work.firstSharedAtMs);
        if (remaining <= 0) return "即将自动删除";
        long minutes = Math.max(1, (remaining + 59_999L) / 60_000L);
        if (minutes < 60) return minutes + " 分钟后自动删除";
        long hours = minutes / 60;
        long rest = minutes % 60;
        return rest == 0 ? hours + " 小时后自动删除"
                : hours + " 小时 " + rest + " 分钟后自动删除";
    }

    private void openShare(WorkLibrary.WorkEntry work, String platform) {
        openShare(work, platform, null);
    }

    /** 带上调用方按按钮已抽好的文案，保证「按钮标签 == 剪贴板内容」。
     *
     * <p>多版本文案下 `ShareActivity` 无法自己判断用户点的是哪一版（10 个版本的 platform
     * 都是 GENERAL），只能回退成整篇原文 ⇒ 必须由这里把成品文案直传过去。
     */
    private void openShare(WorkLibrary.WorkEntry work, String platform, String copyText) {
        Intent intent = new Intent(this, ShareActivity.class)
                .putExtra(ShareActivity.EXTRA_WORK_ID, work.id)
                .putExtra(ShareActivity.EXTRA_PLATFORM, platform);
        if (copyText != null && !copyText.trim().isEmpty()) {
            intent.putExtra(ShareActivity.EXTRA_COPY_TEXT, copyText);
        }
        startActivity(intent);
    }

    private void openPreview(WorkLibrary.WorkEntry work) {
        openPreview(work, -1);
    }

    private void openPreview(WorkLibrary.WorkEntry work, int imageIndex) {
        startActivity(new Intent(this, WorkDetailActivity.class)
                .putExtra(WorkDetailActivity.EXTRA_WORK_ID, work.id)
                .putExtra(WorkDetailActivity.EXTRA_IMAGE_INDEX, imageIndex));
    }

    private void confirmMoveWorkToTrash(String id) {
        new AlertDialog.Builder(this, ThemePalette.dialogThemeRes(this))
                .setTitle("移到回收站？")
                .setMessage("作品会从当前列表消失，并移动到“相册回收站”；分享次数会保留。\n\n选择「备注并删除」可先填写垃圾原因备注（随作品写入手机本地元数据）。")
                .setNegativeButton("取消", null)
                .setNeutralButton("备注并删除", (dialog, which) -> promptRemarkThenMoveToTrash(id))
                .setPositiveButton("移到回收站", (dialog, which) -> {
                    LinkedHashSet<String> ids = new LinkedHashSet<>();
                    ids.add(id);
                    moveSelectedToTrash(ids);
                })
                .show();
    }

    /** 「备注并删除」（本地）：与在线 `promptRemarkThenDeleteOnlineWork` 交互 1:1 对齐。 */
    private void promptRemarkThenMoveToTrash(String id) {
        final android.widget.EditText input = new android.widget.EditText(
                new android.view.ContextThemeWrapper(this, ThemePalette.dialogThemeRes(this)));
        input.setTextColor(ThemePalette.getTextPrimary(this));
        input.setHintTextColor(ThemePalette.getTextMuted(this));
        input.setHint("例如：文案公文味重 / 图片 AI 味浓 / 选题不合适");
        input.setSingleLine(false);
        input.setMaxLines(3);
        android.widget.FrameLayout holder = new android.widget.FrameLayout(this);
        android.widget.FrameLayout.LayoutParams lp = new android.widget.FrameLayout.LayoutParams(
                android.widget.FrameLayout.LayoutParams.MATCH_PARENT,
                android.widget.FrameLayout.LayoutParams.WRAP_CONTENT);
        int pad = (int) (16 * getResources().getDisplayMetrics().density);
        lp.setMargins(pad, pad, pad, 0);
        holder.addView(input, lp);

        AlertDialog protectedInputDialog = new AlertDialog.Builder(this, ThemePalette.dialogThemeRes(this))
                .setTitle("垃圾备注（随作品写入元数据）")
                .setView(holder)
                .setNegativeButton("取消", null)
                .setPositiveButton("确认删除", (dialog, which) -> {
                    LinkedHashSet<String> ids = new LinkedHashSet<>();
                    ids.add(id);
                    moveSelectedToTrash(ids, input.getText().toString());
                })
                .create();
            // 带输入框的弹窗：禁止点击背景关闭 —— 误触一次就把打好的字全丢了（BUG_LEDGER DSH-084）。
            protectedInputDialog.setCanceledOnTouchOutside(false);
            protectedInputDialog.show();
    }

    /**
     * 本地回收站「备注」：写入手机本地元数据（与在线回收站 promptRemarkOnlineRecycle 同构）。
     * 直接复用已删除作品的 id，不需要电脑端 workId —— 本地作品备注落在手机本地 .meta。
     */
    private void promptRemarkLocalTrash(WorkLibrary.WorkEntry work) {
        final android.widget.EditText input = new android.widget.EditText(
                new android.view.ContextThemeWrapper(this, ThemePalette.dialogThemeRes(this)));
        input.setTextColor(ThemePalette.getTextPrimary(this));
        input.setHintTextColor(ThemePalette.getTextMuted(this));
        input.setHint("例如：文案公文味重 / 图片 AI 味浓 / 选题不合适");
        input.setText(work.garbageRemark == null ? "" : work.garbageRemark);
        input.setSingleLine(false);
        input.setMaxLines(3);
        android.widget.FrameLayout holder = new android.widget.FrameLayout(this);
        android.widget.FrameLayout.LayoutParams lp = new android.widget.FrameLayout.LayoutParams(
                android.widget.FrameLayout.LayoutParams.MATCH_PARENT,
                android.widget.FrameLayout.LayoutParams.WRAP_CONTENT);
        int pad = (int) (16 * getResources().getDisplayMetrics().density);
        lp.setMargins(pad, pad, pad, 0);
        holder.addView(input, lp);

        AlertDialog protectedInputDialog = new AlertDialog.Builder(this, ThemePalette.dialogThemeRes(this))
                .setTitle("垃圾备注（写入手机本地元数据）")
                .setView(holder)
                .setNegativeButton("取消", null)
                .setPositiveButton("保存备注", (dialog, which) -> {
                    String remark = input.getText().toString();
                    final String workId = work.id;
                    submitToWorker(() -> {
                        try {
                            library().updateTrashRemark(workId, remark);
                            runOnUiThread(() -> {
                                toast(remark.trim().isEmpty() ? "已清除垃圾备注" : "✅ 已写入垃圾备注");
                                refreshWorks();
                            });
                        } catch (Exception error) {
                            runOnUiThread(() -> toast("写入失败：" + error.getMessage()));
                        }
                    });
                })
                .create();
            // 带输入框的弹窗：禁止点击背景关闭 —— 误触一次就把打好的字全丢了（BUG_LEDGER DSH-084）。
            protectedInputDialog.setCanceledOnTouchOutside(false);
            protectedInputDialog.show();
    }

    private void confirmResetWork(String id) {
        new AlertDialog.Builder(this, ThemePalette.dialogThemeRes(this))
                .setTitle("重置为未发布？")
                .setMessage("确定要重置为未发布状态吗？\n将清零分享点击记录、取消自动清理排期，并恢复为未发作品。")
                .setNegativeButton("取消", null)
                .setPositiveButton("重置", (dialog, which) -> resetWork(id))
                .show();
    }

    private void resetWork(String id) {
        submitToWorker(() -> {
            try {
                library().resetShare(id);
                uiHandler.post(() -> {
                    Toast.makeText(this, "已重置为未发布", Toast.LENGTH_SHORT).show();
                    refreshWorks();
                });
            } catch (Exception error) {
                uiHandler.post(() -> Toast.makeText(this, "重置失败：" + error.getMessage(), Toast.LENGTH_LONG).show());
            }
        });
    }

    private void toggleWorkSelection(String id) {
        if (selectedWorkIds.contains(id)) selectedWorkIds.remove(id);
        else selectedWorkIds.add(id);
        quickTrashButton.setVisibility(selectedWorkIds.isEmpty() ? View.GONE : View.VISIBLE);
        // Long-press selection is a local UI state change. Re-running the full
        // scanner here made one tap perform storage I/O and caused visible jank.
        if (!renderedWorks.isEmpty()) renderWorks(renderedWorks, false);
        else refreshWorks();
    }

    private void showWorksMode() {
        leaveFileMode();
        toast("作品分发模式");
        showWorks();
    }

    private void leaveFileMode() {
        fileMode = false;
        if (collapsibleHeader != null) collapsibleHeader.setVisibility(View.VISIBLE);
        if (searchBar != null) searchBar.setVisibility(View.VISIBLE);
        categorySelector.setVisibility(View.VISIBLE);
        setWorkHeaderCollapsed(false, false);
        fileTree = null;
        filePath.clear();
        modeButton.setImageResource(R.drawable.ic_file_folder);
        modeButton.setContentDescription("切换到文件浏览");
        footerNote.setVisibility(View.VISIBLE);
    }

    private void showFileMode() {
        String stored = getSharedPreferences(PREFS, MODE_PRIVATE).getString(PREF_TREE_URI, "");
        if (stored.isEmpty()) {
            toast("请先选择作品文件夹");
            chooseFolder();
            return;
        }
        selectedWorkIds.clear();
        quickTrashButton.setVisibility(View.GONE);
        showingTrash = false;
        fileMode = true;
        if (onlineRecycleTabBar != null) onlineRecycleTabBar.setVisibility(View.GONE);
        if (localTrashTabBar != null) localTrashTabBar.setVisibility(View.GONE);
        if (collapsibleHeader != null) collapsibleHeader.setVisibility(View.GONE);
        if (collapsibleHeader != null) collapsibleHeader.setVisibility(View.GONE);
        if (searchBar != null) searchBar.setVisibility(View.GONE);
        categorySelector.setVisibility(View.GONE);
        modeButton.setImageResource(R.drawable.ic_album_share);
        modeButton.setContentDescription("切换到作品分享");
        leftModeButton.setImageResource(R.drawable.ic_album_refresh);
        leftModeButton.setContentDescription("刷新文件");
        leftModeButton.setVisibility(View.GONE);
        rightModeButton.setImageResource(R.drawable.ic_album_trash);
        rightModeButton.setContentDescription("回收站");
        footerNote.setVisibility(View.GONE);
        toast("文件浏览模式");
        openSelectedTreeForBrowsing(true);
    }

    private void openSelectedTreeForBrowsing(boolean resetPath) {
        String stored = getSharedPreferences(PREFS, MODE_PRIVATE).getString(PREF_TREE_URI, "");
        if (stored.isEmpty()) return;
        fileTree = Uri.parse(stored);
        if (resetPath || filePath.isEmpty()) {
            filePath.clear();
            filePath.push(DocumentsContract.getTreeDocumentId(fileTree));
        }
        refreshFiles();
    }

    private void refreshFiles() {
        if (!fileMode || fileTree == null || filePath.isEmpty()) return;
        String current = filePath.peek();
        statusText.setText("正在读取文件…");
        submitToWorker(() -> {
            try {
                List<FileEntry> entries = readFileChildren(current);
                runOnUiThread(() -> {
                    renderFiles(entries);
                    statusText.setText("已刷新，共 " + entries.size() + " 项");
                    finishVisibleRefresh("已刷新，共 " + entries.size() + " 项");
                });
            } catch (Exception error) {
                runOnUiThread(() -> {
                    statusText.setText("读取文件失败：" + error.getMessage());
                    finishVisibleRefresh("刷新失败");
                });
            }
        });
    }

    private List<FileEntry> readFileChildren(String parentId) throws Exception {
        Uri children = DocumentsContract.buildChildDocumentsUriUsingTree(fileTree, parentId);
        String[] projection = {
                DocumentsContract.Document.COLUMN_DOCUMENT_ID,
                DocumentsContract.Document.COLUMN_DISPLAY_NAME,
                DocumentsContract.Document.COLUMN_MIME_TYPE,
                DocumentsContract.Document.COLUMN_SIZE
        };
        ArrayList<FileEntry> result = new ArrayList<>();
        try (Cursor cursor = getContentResolver().query(children, projection, null, null, null)) {
            if (cursor == null) throw new IllegalStateException("系统没有返回文件列表");
            while (cursor.moveToNext()) {
                result.add(new FileEntry(cursor.getString(0), cursor.getString(1), cursor.getString(2),
                        cursor.isNull(3) ? 0 : cursor.getLong(3)));
            }
        }
        result.sort((left, right) -> {
            if (left.directory != right.directory) return left.directory ? -1 : 1;
            return WorkRules.compareNatural(left.name, right.name);
        });
        return result;
    }

    private void renderFiles(List<FileEntry> entries) {
        if (!fileMode) return;
        worksContainer.removeAllViews();
        headingText.setText(filePath.size() > 1 ? "文件夹" : "文件");
        scannedCountText.setText(String.valueOf(entries.size()));
        statusText.setText(entries.size() + " 项");
        rightModeButton.setEnabled(true);
        rightModeButton.setAlpha(1f);
        if (filePath.size() > 1) {
            worksContainer.addView(fileRow(R.drawable.ic_file_up, ThemePalette.getTextPrimary(MainActivity.this),
                    "返回上一级", "当前目录", true, v -> {
                        filePath.pop();
                        refreshFiles();
                    }), fileRowParams());
        }
        for (FileEntry entry : entries) {
            String detail = entry.directory ? "文件夹" : fileDetail(entry);
            worksContainer.addView(fileRow(fileIcon(entry), fileIconColor(entry), entry.name,
                    detail, entry.directory, v -> openFileEntry(entry)), fileRowParams());
        }
        if (entries.isEmpty()) {
            TextView empty = text("这个文件夹是空的", 14, false);
            empty.setGravity(Gravity.CENTER);
            empty.setTextColor(ThemePalette.getTextMuted(MainActivity.this));
            empty.setPadding(0, dp(42), 0, dp(18));
            worksContainer.addView(empty);
        }
    }

    private View fileRow(int iconResource, int iconColor, String title, String detail,
                         boolean folder, View.OnClickListener click) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(dp(14), dp(11), dp(14), dp(11));
        row.setBackground(round(ThemePalette.getCardBg(MainActivity.this), 15));
        ImageView icon = new ImageView(this);
        icon.setImageResource(iconResource);
        icon.setColorFilter(iconColor);
        icon.setContentDescription(folder ? "文件夹" : "文件");
        LinearLayout.LayoutParams iconLayout = new LinearLayout.LayoutParams(dp(28), dp(28));
        iconLayout.setMargins(0, 0, dp(12), 0);
        row.addView(icon, iconLayout);
        LinearLayout textStack = new LinearLayout(this);
        textStack.setOrientation(LinearLayout.VERTICAL);
        TextView name = text(title, 15, folder);
        name.setMaxLines(2);
        textStack.addView(name);
        TextView meta = text(detail, 12, false);
        meta.setTextColor(ThemePalette.getTextSecondary(MainActivity.this));
        meta.setPadding(0, dp(3), 0, 0);
        textStack.addView(meta);
        row.addView(textStack, new LinearLayout.LayoutParams(0, -2, 1));
        row.setOnClickListener(click);
        return row;
    }

    private void openFileEntry(FileEntry entry) {
        if (entry.directory) {
            filePath.push(entry.id);
            refreshFiles();
            return;
        }
        try {
            Uri uri = DocumentsContract.buildDocumentUriUsingTree(fileTree, entry.id);
            Intent view = new Intent(Intent.ACTION_VIEW)
                    .setDataAndType(uri, entry.mime == null ? "*/*" : entry.mime)
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            startActivity(Intent.createChooser(view, "打开文件"));
        } catch (Exception error) {
            toast("没有能打开这个文件的应用");
        }
    }

    private String fileDetail(FileEntry entry) {
        if (entry.size <= 0) return entry.mime == null ? "文件" : entry.mime;
        double size = entry.size;
        String unit = "B";
        if (size >= 1024) { size /= 1024; unit = "KB"; }
        if (size >= 1024) { size /= 1024; unit = "MB"; }
        if (size >= 1024) { size /= 1024; unit = "GB"; }
        return String.format(Locale.CHINA, size >= 10 ? "%.0f %s" : "%.1f %s", size, unit);
    }

    private int fileIcon(FileEntry entry) {
        if (entry.directory) return R.drawable.ic_file_folder;
        String mime = entry.mime == null ? "" : entry.mime.toLowerCase(Locale.ROOT);
        String extension = extension(entry.name);
        if (mime.startsWith("image/")) return R.drawable.ic_file_image;
        if (mime.startsWith("video/")) return R.drawable.ic_file_video;
        if (mime.startsWith("audio/")) return R.drawable.ic_file_audio;
        if (mime.contains("pdf") || "pdf".equals(extension)) return R.drawable.ic_file_pdf;
        if (mime.contains("zip") || mime.contains("archive") || mime.contains("compressed")
                || "zip".equals(extension) || "rar".equals(extension) || "7z".equals(extension)) {
            return R.drawable.ic_file_archive;
        }
        if (mime.startsWith("text/") || "txt".equals(extension) || "md".equals(extension)
                || "json".equals(extension) || "xml".equals(extension) || "csv".equals(extension)) {
            return R.drawable.ic_file_text;
        }
        return R.drawable.ic_file_generic;
    }

    private int fileIconColor(FileEntry entry) {
        int icon = fileIcon(entry);
        if (icon == R.drawable.ic_file_folder || icon == R.drawable.ic_file_up) return Color.rgb(222, 164, 64);
        if (icon == R.drawable.ic_file_image) return Color.rgb(65, 145, 99);
        if (icon == R.drawable.ic_file_video) return Color.rgb(124, 96, 164);
        if (icon == R.drawable.ic_file_audio) return Color.rgb(202, 105, 84);
        if (icon == R.drawable.ic_file_pdf) return Color.rgb(190, 76, 72);
        if (icon == R.drawable.ic_file_archive) return Color.rgb(166, 119, 52);
        if (icon == R.drawable.ic_file_text) return Color.rgb(76, 119, 164);
        return Color.rgb(113, 122, 118);
    }

    private String extension(String name) {
        int dot = name.lastIndexOf('.');
        return dot >= 0 && dot + 1 < name.length()
                ? name.substring(dot + 1).toLowerCase(Locale.ROOT) : "";
    }

    private LinearLayout.LayoutParams fileRowParams() {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.setMargins(0, 0, 0, dp(8));
        return params;
    }

    private void confirmMoveSelectedToTrash() {
        if (selectedWorkIds.isEmpty()) return;
        LinkedHashSet<String> ids = new LinkedHashSet<>(selectedWorkIds);
        new AlertDialog.Builder(this, ThemePalette.dialogThemeRes(this))
                .setTitle("将 " + ids.size() + " 个作品移到回收站？")
                .setMessage("这些作品会从当前列表消失，并移动到“相册回收站”；分享次数会保留。")
                .setNegativeButton("取消", null)
                .setPositiveButton("移到回收站", (dialog, which) -> moveSelectedToTrash(ids))
                .show();
    }

    private void optimisticRemoveWorks(Set<String> ids, String toastMessage) {
        if (ids == null || ids.isEmpty() || fileMode) return;
        selectedWorkIds.removeAll(ids);
        quickTrashButton.setEnabled(true);
        quickTrashButton.setVisibility(selectedWorkIds.isEmpty() ? View.GONE : View.VISIBLE);

        renderedWorks.removeIf(entry -> ids.contains(entry.id));

        for (int i = worksContainer.getChildCount() - 1; i >= 0; i--) {
            View child = worksContainer.getChildAt(i);
            if (child != null && ids.contains(child.getTag())) {
                worksContainer.removeViewAt(i);
            }
        }

        if (renderedWorks.isEmpty()) {
            TextView empty = text(showingTrash ? "回收站是空的" : "还没有作品\n从电脑拖入 ZIP，或选择手机里的 Lark 文件夹", 14, false);
            empty.setGravity(Gravity.CENTER);
            empty.setTextColor(ThemePalette.getTextMuted(MainActivity.this));
            empty.setPadding(dp(14), dp(28), dp(14), dp(28));
            empty.setBackground(round(ThemePalette.getCardBg(MainActivity.this), 18));
            worksContainer.addView(empty, new LinearLayout.LayoutParams(-1, -2));
        }

        if (!showingTrash) {
            String prevCategory = selectedCategory;
            updateCategoryCounts(renderedWorks);
            if (!prevCategory.equals(selectedCategory)) {
                renderWorksCards(renderedWorks, true);
            }
        }

        boolean selecting = !selectedWorkIds.isEmpty() && !showingTrash;
        headingText.setText(selecting ? "已选 " + selectedWorkIds.size() + " 个" : (showingTrash ? "回收站" : ""));
        scannedCountText.setText(String.valueOf(renderedWorks.size()));

        if (toastMessage != null && !toastMessage.isEmpty()) {
            statusText.setText(toastMessage);
            toast(toastMessage);
        }
    }

    private void moveSelectedToTrash(Set<String> ids) {
        moveSelectedToTrash(ids, null);
    }

    /// 带垃圾备注的「备注并删除」（本地）：与在线作品流程 1:1 对齐。
    private void moveSelectedToTrash(Set<String> ids, String garbageRemark) {
        if (ids == null || ids.isEmpty()) return;
        final LinkedHashSet<String> targets = new LinkedHashSet<>(ids);
        final String remark = garbageRemark == null ? "" : garbageRemark.trim();
        pendingTrashIds.addAll(targets);
        String suffix = targets.size() > 1 ? " " + targets.size() + " 个" : "";
        String msg = remark.isEmpty() ? "已移到回收站" + suffix : "已移到回收站并备注" + suffix;

        optimisticRemoveWorks(targets, msg);

        submitToWorker(() -> {
            ArrayList<String> failures = new ArrayList<>();
            for (String id : targets) {
                try {
                    WorkLibrary library = library();
                    WorkLibrary.WorkEntry entry = library.moveToTrash(id, System.currentTimeMillis(), remark);
                    Uri tree = selectedTree();
                    ExternalTrashManager.Result moved = ExternalTrashManager.moveTrashedSource(
                            getContentResolver(), tree, tree == null ? null : legacyRoot(tree), library, entry);
                    if (!moved.succeeded()) {
                        if (moved.moved == 0 && moved.alreadyMissing == 0) {
                            library.rollbackTrashMove(id);
                            pendingTrashIds.remove(id);
                        }
                        throw new IOException(moved.firstFailure());
                    }
                    DiagnosticLog.write(this, "manual_trash_move", id);
                } catch (Exception error) {
                    pendingTrashIds.remove(id);
                    failures.add(error.getMessage() == null ? "移动失败" : error.getMessage());
                }
            }

            try {
                OnlineService.publishWorkInventory(this, library().listActive());
            } catch (Exception ignored) { }

            pendingTrashIds.removeAll(targets);

            if (!failures.isEmpty()) {
                runOnUiThread(() -> {
                    toast("移到回收站失败 " + failures.size() + " 个，正在刷新");
                    refreshWorks();
                });
            }
        });
    }

    private void chooseFolder() {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION
                | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION | Intent.FLAG_GRANT_PREFIX_URI_PERMISSION);
        startActivityForResult(intent, REQUEST_TREE);
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == PhoneGalleryPane.REQ_DELETE_MEDIA) {
            if (phoneGalleryPane != null) phoneGalleryPane.onActivityResult(requestCode, resultCode);
            return;
        }
        if (requestCode != REQUEST_TREE || resultCode != RESULT_OK || data == null || data.getData() == null) return;
        Uri tree = data.getData();
        try {
            if ((data.getFlags() & Intent.FLAG_GRANT_WRITE_URI_PERMISSION) != 0) {
                getContentResolver().takePersistableUriPermission(tree,
                        Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
            } else {
            getContentResolver().takePersistableUriPermission(tree, Intent.FLAG_GRANT_READ_URI_PERMISSION);
            }
            String treeName = treeName(tree);
            getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                    .putString(PREF_TREE_URI, tree.toString())
                    .putString(PREF_TREE_NAME, treeName)
                    .apply();
            importSelectedTree(true);
        } catch (Exception error) {
            statusText.setText("无法保存文件夹权限：" + error.getMessage());
        }
    }

    private void importSelectedTree(boolean notifyWhenFinished) {
        if (isOnlineMode) {
            refreshOnlineWorks(notifyWhenFinished);
            return;
        }
        String stored = getSharedPreferences(PREFS, MODE_PRIVATE).getString(PREF_TREE_URI, "");
        if (stored.isEmpty()) {
            refreshWorks();
            toast("请先设置作品文件夹");
            return;
        }
        statusText.setText("正在读取 Lark 文件夹…");
        submitToWorker(() -> {
            try {
                Uri selected = Uri.parse(stored);
                File legacy = legacyRoot(selected);
                if (!isTreeReadable(selected)) {
                    if (legacy == null) {
                        DiagnosticLog.write(this, "tree_permission_stale", "reselect required");
                        runOnUiThread(() -> showFolderPermissionRecovery());
                        return;
                    }
                    LegacyHiddenFolderImporter.Result fallback =
                            LegacyHiddenFolderImporter.importAllFrom(legacy, library());
                    WorkLibrary.ReconcileResult reconciled =
                            library().reconcileExternalRelativePaths(
                                    fallback.detectedRelativePaths, System.currentTimeMillis());
                    if (reconciled.pendingConfirmation > 0) {
                        Thread.sleep(2_200L);
                        reconciled = library().reconcileExternalRelativePaths(
                                fallback.detectedRelativePaths, System.currentTimeMillis());
                    }
                    ExternalTrashManager.Result trashSync =
                            ExternalTrashManager.moveTrashedSources(
                                    getContentResolver(), null, legacy, library());
                    int activeCount = library().listActive().size();
                    OnlineService.publishWorkInventory(this, library().listActive());
                    DiagnosticLog.write(this, "tree_legacy_recovered",
                            "detected=" + fallback.detected + " imported=" + fallback.imported
                                    + " removed=" + reconciled.activeRemoved
                                    + " trashMoved=" + trashSync.moved);
                    runOnUiThread(() -> {
                        statusText.setText("已自动恢复 Lark 文件夹，共识别 " + activeCount + " 个作品");
                        if (notifyWhenFinished) toast("已刷新，共 " + activeCount + " 个作品");
                        refreshWorks();
                    });
                    return;
                }
                DocumentTreeImporter.ImportResult result;
                String scanWarning = "";
                boolean legacyFallbackUsed = false;
                try {
                    result = DocumentTreeImporter.importTree(
                            getContentResolver(), Uri.parse(stored), library(),
                            new File(getCacheDir(), "tree-import"));
                } catch (Exception scanError) {
                    // A few vendor document providers can leave one stale database row after
                    // the user deletes a folder in the system file manager. Reconciliation of
                    // already imported works must still run instead of leaving shareable ghosts.
                    scanWarning = scanError.getMessage() == null
                            ? scanError.getClass().getSimpleName() : scanError.getMessage();
                    result = new DocumentTreeImporter.ImportResult(
                            0, 0, 0, 0, 0, "scanError=" + scanWarning,
                            java.util.Collections.emptySet());
                    DiagnosticLog.write(this, "tree_scan_partial", scanWarning);
                }
                LegacyHiddenFolderImporter.Result hidden;
                WorkLibrary.ReconcileResult reconciled;
                if (legacy != null) {
                    // Android 10 Huawei/HarmonyOS exposes the real selected directory but its
                    // DocumentsProvider index can be stale in both directions: dead rows remain
                    // and newly created folders arrive late. Use the real directory as source of
                    // truth whenever it is safely resolvable.
                    hidden = LegacyHiddenFolderImporter.importAllFrom(legacy, library());
                    reconciled = library().reconcileExternalRelativePaths(
                            hidden.detectedRelativePaths, System.currentTimeMillis());
                    legacyFallbackUsed = true;
                } else {
                    hidden = importLegacyHiddenFolders(Uri.parse(stored));
                    reconciled = ExternalTrashManager.reconcileMissingExternalSources(
                            getContentResolver(), Uri.parse(stored), library(),
                            result.detectedDocumentIds);
                }
                if (reconciled.pendingConfirmation > 0) {
                    Thread.sleep(2_200L);
                    WorkLibrary.ReconcileResult confirmed = legacyFallbackUsed
                            ? library().reconcileExternalRelativePaths(
                                    hidden.detectedRelativePaths, System.currentTimeMillis())
                            : ExternalTrashManager.reconcileMissingExternalSources(
                                    getContentResolver(), Uri.parse(stored), library(),
                                    result.detectedDocumentIds);
                    reconciled.activeRemoved += confirmed.activeRemoved;
                    reconciled.trashRemoved += confirmed.trashRemoved;
                    reconciled.pendingConfirmation = confirmed.pendingConfirmation;
                }
                ExternalTrashManager.Result trashSync = syncExternalTrash(library());
                int activeCount = library().listActive().size();
                OnlineService.publishWorkInventory(this, library().listActive());
                DiagnosticLog.write(this, "tree_import",
                        "detected=" + result.detected
                                + " imported=" + result.imported
                                + " skipped=" + result.skipped
                                + " scannedFolders=" + result.scannedFolders
                                + " aggregateFolders=" + result.aggregateFolders
                                + " hiddenDetected=" + hidden.detected
                                + " hiddenImported=" + hidden.imported
                                + " hiddenSkipped=" + hidden.skipped
                              + " sourceRemoved=" + reconciled.activeRemoved
                              + " trashRemoved=" + reconciled.trashRemoved
                              + " sourcePending=" + reconciled.pendingConfirmation
                              + " trashMoved=" + trashSync.moved
                              + " trashMoveFailures=" + trashSync.failures.size()
                              + " notes=" + result.scanNotes);
                final String scanWarningMessage = scanWarning;
                final DocumentTreeImporter.ImportResult completedScan = result;
                runOnUiThread(() -> {
                    int imported = completedScan.imported + hidden.imported;
                    String message = imported > 0
                            ? "新增 " + imported + " 个作品"
                            : activeCount > 0
                            ? "已是最新，共识别 " + activeCount + " 个作品"
                            : "没识别到作品：请选择包含“图片 + TXT”的作品文件夹";
                    if (completedScan.aggregateFolders > 0) message += "，已优先使用子文件夹";
                    if (!scanWarningMessage.isEmpty()) message += "，已跳过失效目录";
                    statusText.setText(message);
                    if (notifyWhenFinished) toast("已刷新，共 " + activeCount + " 个作品");
                    refreshWorks();
                });
            } catch (Exception error) {
                DiagnosticLog.write(this, "tree_import_failed", error.getMessage());
                runOnUiThread(() -> statusText.setText("读取失败：" + error.getMessage()));
            }
        });
    }

    private void restore(String id) {
        LinkedHashSet<String> ids = new LinkedHashSet<>();
        ids.add(id);
        optimisticRemoveWorks(ids, "已恢复");

        submitToWorker(() -> {
            try {
                WorkLibrary library = library();
                WorkLibrary.WorkEntry entry = library.getTrash(id);
                if (entry == null) throw new IOException("回收站作品不存在");
                Uri tree = selectedTree();
                ExternalTrashManager.restoreSource(
                        getContentResolver(), tree, legacyRoot(tree), library, entry);
                library.restore(id);
                try {
                    OnlineService.publishWorkInventory(this, library.listActive());
                } catch (Exception ignored) { }
            } catch (Exception error) {
                runOnUiThread(() -> {
                    toast("恢复失败：" + error.getMessage());
                    refreshWorks();
                });
            }
        });
    }

    /**
     * 线程池兜底提交：onDestroy 会 shutdownNow 掉 worker，此时**已经排进主线程队列**的回调
     * （典型：后台扫描完成后 runOnUiThread 里再调 refreshWorks）仍会执行，
     * 直接 worker.execute(...) 会在 UI 线程抛 RejectedExecutionException 造成 FATAL 崩溃。
     * 真机复现：0.8.36 红米13，切换来源模式后刷新作品，崩于 refreshWorks 内的 worker.execute。
     */
    private boolean submitToWorker(Runnable task) {
        if (isFinishing() || (Build.VERSION.SDK_INT >= 17 && isDestroyed()) || worker.isShutdown()) {
            return false;
        }
        try {
            worker.execute(task);
            return true;
        } catch (RejectedExecutionException error) {
            DiagnosticLog.write(this, "worker_task_rejected", error.getClass().getSimpleName());
            return false;
        }
    }

    private WorkLibrary library() throws Exception { return new WorkLibrary(new File(getFilesDir(), "work-library")); }

    private void showInitialFolderPromptIfNeeded() {
        if (initialFolderPromptShown || isFinishing()) return;
        String stored = getSharedPreferences(PREFS, MODE_PRIVATE).getString(PREF_TREE_URI, "");
        if (!stored.isEmpty()) return;
        initialFolderPromptShown = true;
        new AlertDialog.Builder(this, ThemePalette.dialogThemeRes(this))
                .setTitle("先选择作品文件夹")
                .setMessage("只需设置一次。相册会递归识别里面包含图片和 TXT 的作品文件夹。")
                .setNegativeButton("稍后", null)
                .setPositiveButton("选择文件夹", (dialog, which) -> chooseFolder())
                .show();
    }

    @Override
    protected void onResume() {
        super.onResume();
        int currentThemeMode = ThemePalette.getThemeMode(this);
        int currentThemeStyle = ThemePalette.getThemeStyle(this);
        if ((lastThemeMode != -1 && lastThemeMode != currentThemeMode)
                || (lastThemeStyle != -1 && lastThemeStyle != currentThemeStyle)) {
            lastThemeMode = currentThemeMode;
            lastThemeStyle = currentThemeStyle;
            recreate();
            return;
        }
        lastThemeMode = currentThemeMode;
        lastThemeStyle = currentThemeStyle;
        ThemePalette.applySystemBarAppearance(this);
        refreshWorkLiveBadge();
        if (phoneGalleryPane != null) phoneGalleryPane.refreshLiveChip();
        UpdateChecker.checkOnResume(this);
        UpdateChecker.reportDownloadProblem(this);
        if (!updateReadyPromptShown) updateReadyPromptShown = UpdateChecker.showReadyInstallPrompt(this);
        refreshOnlineServiceSafely();
        // onStart owns the single visible list refresh; onResume must not duplicate it.
        OnlineService.requestImmediateBeacon(this);
    }

    /**
     * Android 10 can reject a plain background startService call during the
     * resume transition.  The old implementation let that exception escape
     * from onResume, which made a valid update package look like an install or
     * parse failure because the app crashed immediately after installation.
     * OnlineService already promotes itself to a foreground service for every
     * command, so use the foreground-start API on Android O+ and keep the UI
     * recoverable if the OS still defers the request.
     */
    private void refreshOnlineServiceSafely() {
        Intent intent = new Intent(this, OnlineService.class)
                .setAction(OnlineService.ACTION_REFRESH_STATUS);
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                startForegroundService(intent);
            } else {
                startService(intent);
            }
        } catch (IllegalStateException | SecurityException error) {
            DiagnosticLog.write(this, "status_refresh_deferred",
                    error.getClass().getSimpleName() + ":" + String.valueOf(error.getMessage()));
        }
    }

    private String treeName(Uri tree) {
        try {
            String id = DocumentsContract.getTreeDocumentId(tree);
            Uri document = DocumentsContract.buildDocumentUriUsingTree(tree, id);
            try (Cursor cursor = getContentResolver().query(document,
                    new String[]{DocumentsContract.Document.COLUMN_DISPLAY_NAME}, null, null, null)) {
                if (cursor != null && cursor.moveToFirst()) {
                    String displayName = cursor.getString(0);
                    if (displayName != null && !displayName.trim().isEmpty()) return displayName.trim();
                }
            }
            int slash = id.lastIndexOf('/');
            String name = slash >= 0 ? id.substring(slash + 1) : id.substring(id.lastIndexOf(':') + 1);
            return name.isEmpty() ? "已设置" : name;
        } catch (Exception ignored) {
            return "已设置";
        }
    }

    private void startReceiver() {
        getSharedPreferences(PREFS, MODE_PRIVATE).edit().putBoolean("serviceEnabled", true).apply();
        Intent intent = new Intent(this, OnlineService.class).setAction(OnlineService.ACTION_START);
        try {
            startForegroundService(intent);
        } catch (IllegalStateException | SecurityException error) {
            // MIUI/Android may defer a foreground-service start during the
            // activity launch transition. Do not crash the receiver UI; the
            // onResume refresh path retries once the activity is foreground.
            DiagnosticLog.write(this, "service_start_deferred",
                    error.getClass().getSimpleName() + ":" + String.valueOf(error.getMessage()));
        }
    }

    private void ensureDeviceId() {
        SharedPreferences prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        if (prefs.getString("deviceId", "").isEmpty()) {
            String androidId = Settings.Secure.getString(getContentResolver(), Settings.Secure.ANDROID_ID);
            String id = androidId == null || androidId.isEmpty() ? UUID.randomUUID().toString() : androidId;
            prefs.edit().putString("deviceId", "android-" + id)
                    .putString("deviceName", Build.MANUFACTURER + " " + Build.MODEL).apply();
        }
    }

    private void requestLegacyStoragePermission() {
        if (Build.VERSION.SDK_INT == 29 && (checkSelfPermission(Manifest.permission.READ_EXTERNAL_STORAGE)
                != PackageManager.PERMISSION_GRANTED || checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE)
                != PackageManager.PERMISSION_GRANTED)) {
            requestPermissions(new String[]{Manifest.permission.READ_EXTERNAL_STORAGE,
                    Manifest.permission.WRITE_EXTERNAL_STORAGE}, REQUEST_LEGACY_STORAGE);
        }
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode == PhoneGalleryPane.REQ_MEDIA_PERMS) {
            if (phoneGalleryPane != null) phoneGalleryPane.onRequestPermissionsResult(requestCode);
            return;
        }
        if (requestCode != REQUEST_LEGACY_STORAGE) return;
        if (grantResults.length > 0 && grantResults[0] == PackageManager.PERMISSION_GRANTED) {
            DiagnosticLog.write(this, "legacy_storage_granted", "Android 10 Huawei hidden-folder fallback enabled");
            importSelectedTree(false);
        } else {
            DiagnosticLog.write(this, "legacy_storage_denied", "hidden dot folders remain unavailable");
            toast("未允许读取存储，点开头的作品文件夹可能无法显示");
        }
    }

    private LegacyHiddenFolderImporter.Result importLegacyHiddenFolders(Uri tree) throws Exception {
        File selected = legacyRoot(tree);
        return selected == null ? new LegacyHiddenFolderImporter.Result()
                : LegacyHiddenFolderImporter.importFrom(selected, library());
    }

    private ExternalTrashManager.Result syncExternalTrash(WorkLibrary library) throws IOException {
        Uri tree = selectedTree();
        File legacy = tree == null ? null : legacyRoot(tree);
        Uri usableTree = isTreeReadable(tree) ? tree : null;
        if (usableTree == null && legacy == null) return new ExternalTrashManager.Result();
        ExternalTrashManager.Result result = ExternalTrashManager.moveTrashedSources(
                getContentResolver(), usableTree, legacy, library);
        if (!result.succeeded()) {
            DiagnosticLog.write(this, "external_trash_move_failed", result.firstFailure());
        }
        return result;
    }

    private ExternalTrashManager.Result clearExternalTrash(WorkLibrary library) throws IOException {
        Uri tree = selectedTree();
        File legacy = tree == null ? null : legacyRoot(tree);
        Uri usableTree = isTreeReadable(tree) ? tree : null;
        return ExternalTrashManager.clearTrackedTrash(
                getContentResolver(), usableTree, legacy, library);
    }

    private ExternalTrashManager.Result purgeExpiredTrash(WorkLibrary library) throws IOException {
        Uri tree = selectedTree();
        File legacy = tree == null ? null : legacyRoot(tree);
        Uri usableTree = isTreeReadable(tree) ? tree : null;
        return ExternalTrashManager.purgeExpired(
                getContentResolver(), usableTree, legacy,
                library, System.currentTimeMillis(), CleanupSettings.read(this).deleteAfterMs());
    }

    private Uri selectedTree() {
        String stored = getSharedPreferences(PREFS, MODE_PRIVATE).getString(PREF_TREE_URI, "");
        return stored.isEmpty() ? null : Uri.parse(stored);
    }

    private File legacyRoot(Uri tree) throws IOException {
        if (tree == null || Build.VERSION.SDK_INT != 29
                || checkSelfPermission(Manifest.permission.READ_EXTERNAL_STORAGE) != PackageManager.PERMISSION_GRANTED) {
            return null;
        }
        String selectedName = getSharedPreferences(PREFS, MODE_PRIVATE)
                .getString(PREF_TREE_NAME, "");
        if (selectedName == null || selectedName.trim().isEmpty()
                || "已设置".equals(selectedName)) selectedName = treeName(tree);
        File downloads = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS)
                .getCanonicalFile();
        File selected = new File(downloads, selectedName).getCanonicalFile();
        if (!selected.toPath().startsWith(downloads.toPath()) || !selected.isDirectory()) {
            DiagnosticLog.write(this, "legacy_storage_unmapped", "selected=" + selectedName);
            return null;
        }
        return selected;
    }

    private boolean isTreeReadable(Uri tree) {
        if (tree == null) return false;
        try {
            String rootId = DocumentsContract.getTreeDocumentId(tree);
            Uri children = DocumentsContract.buildChildDocumentsUriUsingTree(tree, rootId);
            try (Cursor cursor = getContentResolver().query(children,
                    new String[]{DocumentsContract.Document.COLUMN_DOCUMENT_ID}, null, null, null)) {
                if (cursor == null) return false;
                cursor.getCount();
                return true;
            }
        } catch (Exception ignored) {
            return false;
        }
    }

    private void showFolderPermissionRecovery() {
        statusText.setText("作品文件夹权限已失效，请重新选择 Lark 文件夹");
        if (isFinishing()) return;
        new AlertDialog.Builder(this, ThemePalette.dialogThemeRes(this))
                .setTitle("重新连接作品文件夹")
                .setMessage("华为系统更新了文件夹地址。重新选择一次 Lark 后，作品、回收站和文件管理器会继续双向同步，现有记录不会丢失。")
                .setNegativeButton("稍后", null)
                .setPositiveButton("重新选择", (dialog, which) -> chooseFolder())
                .show();
    }

    private LinearLayout card() {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.HORIZONTAL);
        card.setGravity(Gravity.CENTER_VERTICAL);
        card.setPadding(dp(14), dp(12), dp(14), dp(14));
        card.setClipChildren(true);
        card.setClipToPadding(true);
        card.setBackground(roundWithStroke(
                ThemePalette.getCardBg(this), 16, ThemePalette.getCardStroke(this)));
        card.setElevation(dp(1));
        return card;
    }

    private static final int STYLE_PRIMARY_GREEN = 0;
    private static final int STYLE_MUTED_GRAY = 1;
    private static final int STYLE_DANGER_WHITE = 2;

    @SuppressLint("ClickableViewAccessibility")
    private void applyFloatingSpringTouchEffect(View view, float normalElevationDp,
                                                Drawable normalBg, Drawable pressedBg) {
        view.setOnTouchListener((v, event) -> {
            switch (event.getActionMasked()) {
                case MotionEvent.ACTION_DOWN:
                    v.animate()
                            .scaleX(0.94f)
                            .scaleY(0.94f)
                            .translationZ(-dp(Math.max(1f, normalElevationDp - 0.5f)))
                            .setDuration(90)
                            .setInterpolator(new DecelerateInterpolator())
                            .start();
                    if (pressedBg != null) v.setBackground(pressedBg);
                    break;
                case MotionEvent.ACTION_UP:
                case MotionEvent.ACTION_CANCEL:
                    v.animate()
                            .scaleX(1.0f)
                            .scaleY(1.0f)
                            .translationZ(0f)
                            .setDuration(200)
                            .setInterpolator(new OvershootInterpolator(1.4f))
                            .start();
                    if (normalBg != null) v.setBackground(normalBg);
                    break;
            }
            return false;
        });
    }

    private void styleNeumorphicButton(Button button, int style) {
        button.setStateListAnimator(null);
        button.setOutlineProvider(ViewOutlineProvider.BACKGROUND);
        button.setClipToOutline(false);
        button.setAllCaps(false);
        button.setTextSize(12.5f);
        button.setMinHeight(dp(36));
        button.setMinimumHeight(dp(36));
        // 【2026-09-23 用户口径】按钮文字不再强制单行：版本名放不下时允许折成 2 行，
        // 折行位置由外层 `FlowLayout` 决定。纵向各留 dp(6)，让两行有呼吸空间；
        // 单行时高度仍由 `setMinHeight(dp(36))` 兜底 ⇒ 外观零变化。
        button.setPadding(dp(15), dp(6), dp(15), dp(6));
        button.setGravity(Gravity.CENTER);
        button.setSingleLine(false);
        button.setMaxLines(2);

        Drawable normalBg;
        Drawable pressedBg;
        int shadowColor;
        float elevationDp = 2.5f;

        if (style == STYLE_PRIMARY_GREEN) {
            button.setTextColor(Color.WHITE);
            button.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
            normalBg = round(ThemePalette.getPillSelectedBg(), 14);
            pressedBg = round(Color.rgb(11, 122, 80), 14);
            shadowColor = Color.argb(55, 16, 151, 99);
        } else if (style == STYLE_DANGER_WHITE) {
            boolean dark = ThemePalette.isDarkMode(this);
            button.setTextColor(dark ? Color.rgb(255, 69, 58) : Color.rgb(205, 58, 48));
            button.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
            normalBg = roundWithStroke(dark ? Color.rgb(44, 30, 30) : Color.rgb(255, 255, 255), 14,
                    dark ? Color.rgb(80, 40, 40) : Color.rgb(243, 208, 204));
            pressedBg = roundWithStroke(dark ? Color.rgb(55, 35, 35) : Color.rgb(255, 242, 240), 14,
                    dark ? Color.rgb(90, 45, 45) : Color.rgb(235, 185, 180));
            shadowColor = Color.argb(45, 205, 58, 48);
        } else { // STYLE_MUTED_GRAY
            boolean dark = ThemePalette.isDarkMode(this);
            button.setTextColor(dark ? Color.rgb(174, 174, 178) : Color.rgb(72, 80, 76));
            button.setTypeface(Typeface.DEFAULT, Typeface.NORMAL);
            normalBg = roundWithStroke(dark ? Color.rgb(44, 44, 46) : Color.rgb(240, 243, 241), 14,
                    dark ? Color.rgb(58, 58, 60) : Color.rgb(222, 226, 224));
            pressedBg = roundWithStroke(dark ? Color.rgb(58, 58, 60) : Color.rgb(226, 230, 228), 14,
                    dark ? Color.rgb(72, 72, 75) : Color.rgb(212, 216, 214));
            shadowColor = Color.argb(30, 60, 70, 65);
            elevationDp = 1.5f;
        }

        button.setElevation(dp(elevationDp));
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            button.setOutlineAmbientShadowColor(shadowColor);
            button.setOutlineSpotShadowColor(shadowColor);
        }
        button.setBackground(normalBg);
        applyFloatingSpringTouchEffect(button, elevationDp, normalBg, pressedBg);
    }

    private Button smallButton(String label, boolean primary) {
        Button button = new Button(this);
        button.setText(label);
        styleNeumorphicButton(button, primary ? STYLE_PRIMARY_GREEN : STYLE_MUTED_GRAY);
        button.setTextSize(13);
        return button;
    }

    private Button compactButton(String label, boolean primary) {
        Button button = new Button(this);
        button.setText(label);
        styleNeumorphicButton(button, primary ? STYLE_PRIMARY_GREEN : STYLE_MUTED_GRAY);
        return button;
    }

    private View albumLabelRow(AlbumWorkLabels labels, int imageCount) {
        LinearLayout row = new LinearLayout(this);
        row.setGravity(Gravity.CENTER_VERTICAL);
        ImageButton icon = compactToolbarButton(R.drawable.ic_album_tag, "查看作品标签");
        row.addView(icon, new LinearLayout.LayoutParams(dp(36), dp(36)));
        icon.setPadding(dp(9), dp(9), dp(9), dp(9));

        List<String> core = labels.core();
        int visibleCount = Math.min(core.size(), 4);
        String summary = visibleCount == 0 ? "未分类" : String.join(" · ", core.subList(0, visibleCount));
        TextView title = text(summary, 11, false);
        title.setTextColor(ThemePalette.getTextSecondary(this));
        title.setSingleLine(true);
        title.setEllipsize(TextUtils.TruncateAt.END);
        row.addView(title, new LinearLayout.LayoutParams(0, -2, 1f));
        if (core.size() > visibleCount) {
            TextView more = text("+" + (core.size() - visibleCount), 11, true);
            row.addView(more, new LinearLayout.LayoutParams(-2, -2));
        }
        View.OnClickListener details = v -> new AlertDialog.Builder(this, ThemePalette.dialogThemeRes(this))
                .setTitle("作品标签")
                .setMessage(labels.detail(imageCount))
                .setPositiveButton("关闭", null)
                .show();
        icon.setOnClickListener(details);
        row.setOnClickListener(details);
        return row;
    }

    private Button albumCopyButton(PlatformCopyParser.AvailableItem item, boolean used) {
        String label = PlatformCopyParser.albumLabel(item.buttonLabel);
        Button button = new Button(this);
        button.setText(used ? "✓ " + label : label);
        button.setContentDescription(label + (used ? "，已使用" : ""));
        button.setAllCaps(false);
        button.setTextSize(11.5f);
        button.setTypeface(Typeface.DEFAULT, used ? Typeface.BOLD : Typeface.NORMAL);
        button.setIncludeFontPadding(false);
        button.setLetterSpacing(0);
        button.setMinWidth(0);
        button.setMinimumWidth(dp(44));
        button.setMinHeight(0);
        button.setMinimumHeight(dp(36));
        button.setStateListAnimator(null);
        boolean dark = ThemePalette.isDarkMode(this);
        boolean xhs = label.startsWith("小红书") || item.platform == PlatformCopyParser.Platform.XHS
                || item.platform == PlatformCopyParser.Platform.XHS_2 || item.platform == PlatformCopyParser.Platform.XHS_3;
        int textColor;
        int background;
        android.graphics.drawable.Drawable bgDrawable;
        if (used) {
            textColor = ThemePalette.getBrandLightText(this);
            background = ThemePalette.getBrandLightBg(this);
            bgDrawable = roundWithStroke(background, 8, ThemePalette.getBrandSoftStroke(this));
        } else {
            textColor = xhs ? (dark ? 0xFFF4BCC5 : 0xFF853543) : ThemePalette.getTextPrimary(this);
            background = xhs ? (dark ? 0xFF482D35 : 0xFFFBECEF) : ThemePalette.getPillBg(this);
            bgDrawable = round(background, 8);
        }
        button.setTextColor(textColor);
        button.setBackground(new android.graphics.drawable.RippleDrawable(
                ColorStateList.valueOf(0x18000000),
                new android.graphics.drawable.InsetDrawable(bgDrawable, 0, dp(3), 0, dp(3)),
                null));
        button.setPadding(dp(7), dp(6), dp(7), dp(6));
        return button;
    }

    private void styleAlbumAction(Button button, String label, boolean destructive) {
        boolean dark = ThemePalette.isDarkMode(this);
        int textColor = destructive ? (dark ? 0xFFD48080 : 0xFFB45D5D) : (dark ? 0xFFE6E8EC : 0xFF34373A);
        int iconColor = destructive ? (dark ? 0xFFD48080 : 0xFFB45D5D) : (dark ? 0xFFA4AAB2 : 0xFF656A70);
        int bgColor = dark ? 0xFF262A2F : 0xFFEBECEE;
        int rippleColor = dark ? 0x22FFFFFF : 0x16000000;

        button.setText(label);
        button.setAllCaps(false);
        button.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f);
        button.setGravity(Gravity.CENTER);
        button.setMinWidth(0);
        button.setMinimumWidth(0);
        button.setMinHeight(dp(48));
        button.setMinimumHeight(dp(48));
        button.setIncludeFontPadding(false);
        button.setLetterSpacing(0);
        button.setSingleLine(true);
        button.setEllipsize(TextUtils.TruncateAt.END);
        button.setPadding(dp(8), dp(7), dp(8), dp(7));
        button.setStateListAnimator(null);
        button.setElevation(0);
        button.setTextColor(textColor);

        GradientDrawable capsule = new GradientDrawable();
        capsule.setColor(bgColor);
        capsule.setCornerRadius(dp(17));
        InsetDrawable visualPill = new InsetDrawable(capsule, 0, dp(7), 0, dp(7));
        button.setBackground(new RippleDrawable(ColorStateList.valueOf(rippleColor), visualPill, null));

        String iconKind = destructive ? "trash" : (label != null && label.contains("复制") ? "copy" : "refresh");
        Bitmap iconBitmap = buildActionVectorBitmap(iconKind, iconColor);
        button.setCompoundDrawablesRelative(null, null, null, null);
        BitmapDrawable spanDrawable = new BitmapDrawable(getResources(), iconBitmap);
        spanDrawable.setBounds(0, 0, iconBitmap.getWidth(), iconBitmap.getHeight());
        int spanAlign = Build.VERSION.SDK_INT >= 29 ? ImageSpan.ALIGN_CENTER : ImageSpan.ALIGN_BASELINE;
        SpannableStringBuilder styledLabel = new SpannableStringBuilder("  " + (label == null ? "" : label));
        styledLabel.setSpan(new ImageSpan(spanDrawable, spanAlign), 0, 1, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        button.setText(styledLabel);
    }

    private Bitmap buildActionVectorBitmap(String kind, int color) {
        int sizePx = Math.max(15, dp(15));
        String cacheKey = kind + "_" + color + "_" + sizePx;
        Bitmap cached = ACTION_ICON_CACHE.get(cacheKey);
        if (cached != null && !cached.isRecycled()) {
            return cached;
        }
        float scale = sizePx / 24f;
        Bitmap bmp = Bitmap.createBitmap(sizePx, sizePx, Bitmap.Config.ARGB_8888);
        Canvas canvas = new Canvas(bmp);
        Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        p.setStyle(Paint.Style.STROKE);
        p.setColor(color);
        p.setStrokeWidth(1.6f * scale);
        p.setStrokeCap(Paint.Cap.ROUND);
        p.setStrokeJoin(Paint.Join.ROUND);

        Path path = new Path();
        if ("trash".equals(kind)) {
            path.moveTo(3f * scale, 6f * scale);
            path.lineTo(21f * scale, 6f * scale);
            path.moveTo(6f * scale, 6f * scale);
            path.lineTo(7f * scale, 21f * scale);
            path.lineTo(17f * scale, 21f * scale);
            path.lineTo(18f * scale, 6f * scale);
            path.moveTo(9f * scale, 6f * scale);
            path.lineTo(9f * scale, 3f * scale);
            path.lineTo(15f * scale, 3f * scale);
            path.lineTo(15f * scale, 6f * scale);
        } else if ("copy".equals(kind)) {
            path.addRect(8f * scale, 8f * scale, 21f * scale, 21f * scale, Path.Direction.CW);
            path.moveTo(16f * scale, 8f * scale);
            path.lineTo(16f * scale, 3f * scale);
            path.lineTo(3f * scale, 3f * scale);
            path.lineTo(3f * scale, 16f * scale);
            path.lineTo(8f * scale, 16f * scale);
        } else {
            // refresh
            android.graphics.RectF arc = new android.graphics.RectF(3f * scale, 3f * scale, 21f * scale, 21f * scale);
            path.addArc(arc, 180f, 300f);
            path.moveTo(3f * scale, 12f * scale);
            path.lineTo(3f * scale, 5f * scale);
            path.moveTo(3f * scale, 12f * scale);
            path.lineTo(10f * scale, 12f * scale);
        }
        canvas.drawPath(path, p);
        ACTION_ICON_CACHE.putIfAbsent(cacheKey, bmp);
        return bmp;
    }

    private LinearLayout.LayoutParams compactButtonRowParams(boolean withLeftMargin) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-2, dp(36));
        if (withLeftMargin) params.setMargins(dp(8), 0, 0, 0);
        return params;
    }

    private ImageButton iconButton(int imageResource, String description) {
        ImageButton button = new ImageButton(this);
        button.setImageResource(imageResource);
        // 2026-10-22 深色适配：顶部圆形按钮跟随主题（深色暗墨绿底+亮绿图标）
        button.setImageTintList(ColorStateList.valueOf(ThemePalette.getBrandLightText(this)));
        button.setBackground(round(ThemePalette.getBrandLightBg(this), 21));
        button.setPadding(dp(9), dp(9), dp(9), dp(9));
        button.setContentDescription(description);
        return button;
    }

    private LinearLayout.LayoutParams iconParams(boolean withLeftMargin) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(dp(42), dp(42));
        if (withLeftMargin) params.setMargins(dp(3), 0, 0, 0);
        return params;
    }

    private TextView text(String value, int sp, boolean bold) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(sp);
        view.setTextColor(ThemePalette.getTextPrimary(this));
        if (bold) view.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        return view;
    }

    private GradientDrawable round(int color, int radiusDp) {
        GradientDrawable drawable = new GradientDrawable();
        drawable.setColor(color);
        drawable.setCornerRadius(dp(radiusDp));
        return drawable;
    }

    private GradientDrawable roundWithStroke(int color, int radiusDp, int strokeColor) {
        GradientDrawable drawable = round(color, radiusDp);
        drawable.setStroke(dp(1), strokeColor);
        return drawable;
    }

    private LinearLayout.LayoutParams margins(int left, int top, int right, int bottom) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.setMargins(left, top, right, bottom);
        return params;
    }

    private ImageButton pillModeButton(int imageResource, String description) {
        ImageButton button = new ImageButton(this);
        button.setImageResource(imageResource);
        button.setScaleType(ImageView.ScaleType.CENTER_INSIDE);
        button.setPadding(dp(7), dp(7), dp(7), dp(7));
        button.setContentDescription(description);
        return button;
    }

    private ImageButton compactToolbarButton(int imageResource, String description) {
        ImageButton button = new ImageButton(this);
        button.setImageResource(imageResource);
        button.setScaleType(ImageView.ScaleType.CENTER_INSIDE);
        button.setImageTintList(ColorStateList.valueOf(ThemePalette.getTextSecondary(this)));
        TypedValue feedback = new TypedValue();
        getTheme().resolveAttribute(android.R.attr.selectableItemBackgroundBorderless, feedback, true);
        button.setBackgroundResource(feedback.resourceId);
        button.setPadding(dp(11), dp(11), dp(11), dp(11));
        button.setContentDescription(description);
        return button;
    }

    private LinearLayout.LayoutParams compactIconParams(boolean withLeftMargin) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(dp(44), dp(44));
        if (withLeftMargin) params.setMargins(dp(4), 0, 0, 0);
        return params;
    }

    private void toast(String value) {
        try {
            Toast t = Toast.makeText(this, value, Toast.LENGTH_SHORT);
            t.setGravity(Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL, 0, dp(96));
            t.show();
        } catch (Exception e) {
            Toast.makeText(this, value, Toast.LENGTH_SHORT).show();
        }
    }
    private int dp(int value) { return Math.round(value * getResources().getDisplayMetrics().density); }
    private int dp(float value) { return Math.round(value * getResources().getDisplayMetrics().density); }

    // ==========================================
    // Online Gallery & Copy Preview Features
    // ==========================================

    private void updateSourceModeButtonStyle() {
        if (searchInput != null) {
            searchInput.setHint(isOnlineMode ? "搜索标题/地点" : "搜索标题/文件夹");
        }
        if (modeSlidingBar != null) {
            boolean darkModeNow = ThemePalette.isDarkMode(this);
            boolean glassStyle = ThemePalette.isFlClashGlassStyle(this);
            int idx = activeSourceMode == SOURCE_ONLINE ? 0 : (activeSourceMode == SOURCE_GALLERY ? 2 : 1);
            int accent;
            if (activeSourceMode == SOURCE_ONLINE) {
                accent = darkModeNow ? Color.rgb(86, 190, 240) : Color.rgb(2, 132, 199);
            } else if (activeSourceMode == SOURCE_GALLERY) {
                accent = darkModeNow ? Color.rgb(255, 205, 112) : Color.rgb(180, 83, 9);
            } else {
                accent = ThemePalette.getBrandLightText(this);
            }
            modeSlidingBar.setSelectedIndex(idx, true);
            modeSlidingBar.applyAppearance(darkModeNow, glassStyle, accent);
        }
    }

    private void selectSourceMode(int targetMode) {
        if (targetMode == activeSourceMode && !showingTrash && !showingOnlineRecycle && !fileMode) {
            if (targetMode == SOURCE_ONLINE) {
                toast("正在刷新电脑在线相册…");
                refreshOnlineWorks(true);
            } else if (targetMode == SOURCE_GALLERY && phoneGalleryPane != null) {
                phoneGalleryPane.refresh();
            }
            return;
        }
        if (fileMode) leaveFileMode();
        if (showingTrash) {
            showingTrash = false;
            enteredTrashFromOnline = false;
        }
        if (showingOnlineRecycle) {
            showingOnlineRecycle = false;
        }
        if (targetMode == SOURCE_ONLINE) {
            switchToOnlineMode();
        } else if (targetMode == SOURCE_GALLERY) {
            switchToPhoneGalleryMode();
        } else {
            switchToLocalMode();
        }
    }

    private void toggleSourceMode() {
        if (activeSourceMode == SOURCE_ONLINE) {
            selectSourceMode(SOURCE_LOCAL);
        } else {
            selectSourceMode(SOURCE_ONLINE);
        }
    }

    private void applyPhoneGallerySurface(boolean galleryActive) {
        if (phoneGalleryPane != null) {
            phoneGalleryPane.getView().setVisibility(galleryActive ? View.VISIBLE : View.GONE);
        }
        if (contentScroll != null) {
            contentScroll.setVisibility(galleryActive ? View.GONE : View.VISIBLE);
        }
        if (galleryActive) {
            setWorkHeaderCollapsed(false, false);
            if (onlineRecycleTabBar != null) onlineRecycleTabBar.setVisibility(View.GONE);
            if (localTrashTabBar != null) localTrashTabBar.setVisibility(View.GONE);
            if (collapsibleHeader != null) collapsibleHeader.setVisibility(View.GONE);
            if (categorySelector != null) categorySelector.setVisibility(View.GONE);
            if (searchBar != null) searchBar.setVisibility(View.GONE);
            if (statusRow != null) statusRow.setVisibility(View.GONE);
            if (quickTrashButton != null) quickTrashButton.setVisibility(View.GONE);
            if (headingText != null) headingText.setText("");
            if (scannedCountText != null) scannedCountText.setVisibility(View.GONE);
            if (modeButton != null) modeButton.setVisibility(View.GONE);
            if (leftModeButton != null) {
                leftModeButton.setImageResource(R.drawable.ic_album_refresh);
                leftModeButton.setContentDescription("刷新本机相册");
                leftModeButton.setVisibility(View.VISIBLE);
            }
            if (rightModeButton != null) rightModeButton.setVisibility(View.VISIBLE);
        } else {
            if (statusRow != null) statusRow.setVisibility(View.VISIBLE);
            if (collapsibleHeader != null) collapsibleHeader.setVisibility(View.VISIBLE);
            if (categorySelector != null) categorySelector.setVisibility(View.VISIBLE);
            if (searchBar != null) searchBar.setVisibility(View.VISIBLE);
            setWorkHeaderCollapsed(false, false);
            refreshWorkLiveBadge();
        if (phoneGalleryPane != null) phoneGalleryPane.refreshLiveChip();
        }
    }

    private void switchToPhoneGalleryMode() {
        activeSourceMode = SOURCE_GALLERY;
        isOnlineMode = false;
        stopOnlineAutoRefresh();
        onlineClient.stopBeaconListener();
        getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                .putInt(PREF_SOURCE_MODE, SOURCE_GALLERY)
                .putBoolean(PREF_IS_ONLINE_MODE, false)
                .apply();
        selectedWorkIds.clear();
        showingTrash = false;
        showingOnlineRecycle = false;
        updateSourceModeButtonStyle();
        applyPhoneGallerySurface(true);
        if (phoneGalleryPane != null) {
            phoneGalleryPane.onShown();
        }
        toast("已切换至：🖼️ 手机相册（本地图片与实况工坊）");
    }

    private void switchToLocalMode() {
        activeSourceMode = SOURCE_LOCAL;
        isOnlineMode = false;
        stopOnlineAutoRefresh();
        onlineClient.stopBeaconListener();   // 退出在线模式即停掉信标监听，避免后台耗电
        getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                .putInt(PREF_SOURCE_MODE, SOURCE_LOCAL)
                .putBoolean(PREF_IS_ONLINE_MODE, false)
                .apply();
        applyPhoneGallerySurface(false);
        updateSourceModeButtonStyle();
        selectedWorkIds.clear();
        quickTrashButton.setVisibility(View.GONE);
        if (modeButton != null) {
            modeButton.setImageResource(R.drawable.ic_file_folder);
            modeButton.setContentDescription("文件浏览");
            modeButton.setVisibility(View.VISIBLE);
        }
        leftModeButton.setVisibility(View.GONE);
        rightModeButton.setVisibility(View.VISIBLE);
        footerNote.setText("📱 手机本地作品：点击文案复制并唤起分享；长按文案按钮可全屏预览。");
        worksContainer.removeAllViews();
        showWorks();
        toast("已切换至：📱 手机本地作品库");
    }

    private void switchToOnlineMode() {
        activeSourceMode = SOURCE_ONLINE;
        isOnlineMode = true;
        applyPhoneGallerySurface(false);
        startOnlineBeaconListener();
        startOnlineAutoRefresh();
        getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                .putInt(PREF_SOURCE_MODE, SOURCE_ONLINE)
                .putBoolean(PREF_IS_ONLINE_MODE, true)
                .apply();
        updateSourceModeButtonStyle();
        selectedWorkIds.clear();
        quickTrashButton.setVisibility(View.GONE);
        showingTrash = false;
        showingOnlineRecycle = false;
        if (onlineRecycleTabBar != null) onlineRecycleTabBar.setVisibility(View.GONE);
        if (localTrashTabBar != null) localTrashTabBar.setVisibility(View.GONE);
        if (modeButton != null) modeButton.setVisibility(View.GONE);
        leftModeButton.setVisibility(View.GONE);
        rightModeButton.setVisibility(View.VISIBLE);
        footerNote.setText("💻 电脑在线作品：实时读取电脑首发成品，点击文案复制并唤起分享；长按文案按钮可全屏预览。");
        worksContainer.removeAllViews();
        toast("已切换至：💻 电脑在线相册");

        if (!onlineWorks.isEmpty()) {
            if (lastCategoriesResult != null) {
                updateOnlineCategoryCounts(lastCategoriesResult, onlineWorks);
            }
            // 秒开：先把已有数据（内存或开机预热好的磁盘快照）直接铺满屏幕，
            // 状态栏只说「正在后台刷新…」，不再出现阻塞感的「正在连接…」
            applyOnlineCategoryFilter(selectedOnlineCategory);
            statusText.setText("◌ 正在连接电脑");
            refreshOnlineWorks(false);
        } else {
            refreshOnlineWorks(true);
        }
    }

    /**
     * 【体感加速】开机预热：不做任何 UI 阻塞。
     *
     * 只读磁盘快照，让用户进入电脑在线模式时可以先看到上次内容。
     * 网络请求等用户明确切到电脑在线模式后再发，避免本地模式冷启动也触发在线列表/分类扫描。
     */
    private void primeOnlineWorksInBackground() {
        submitToWorker(() -> {
            final String cachedWorks = OnlineListCache.loadWorks(this);
            final String cachedCats = OnlineListCache.loadCategories(this);
            final String cachedFilterOpts = OnlineListCache.loadFilterOptions(this);
            final long snapAt = OnlineListCache.snapshotAtMs(this);
            if (cachedWorks == null) return;
            List<OnlineWorkEntry> parsed;
            OnlineGalleryClient.CategoriesResult cats = null;
            OnlineGalleryClient.FilterOptionsResult foParsed = null;
            try {
                parsed = OnlineGalleryClient.parseWorks(cachedWorks);
                if (cachedCats != null) cats = OnlineGalleryClient.parseCategories(cachedCats);
                if (cachedFilterOpts != null) foParsed = OnlineGalleryClient.parseFilterOptions(cachedFilterOpts);
            } catch (Exception e) {
                // 快照损坏：直接丢掉，下次成功请求会重写。
                // 注意这里不能只 log 不清理，否则每个冷启动都要白解析一次坏文件。
                Log.w("MainActivity", "在线列表快照解析失败，已丢弃: " + e.getMessage());
                OnlineListCache.clear(this);
                return;
            }
            if (parsed == null || parsed.isEmpty()) return;
            final List<OnlineWorkEntry> list = parsed;
            final OnlineGalleryClient.CategoriesResult catsFinal = cats;
            final OnlineGalleryClient.FilterOptionsResult foFinal = foParsed;
            uiHandler.post(() -> {
                // 已有更新的数据就别用旧快照盖掉（例如 onStart 里刚刷完）
                if (!onlineWorks.isEmpty()) return;
                onlineWorks.addAll(list);
                mergeLocalSentWorks();
                if (catsFinal != null) lastCategoriesResult = catsFinal;
                if (foFinal != null) lastFilterOptions = foFinal;
                onlineListFromSnapshot = true;
                onlineSnapshotAtMs = snapAt;
                if (isOnlineMode) {
                    // 【体感加速 bugfix】applyOnlineCategoryFilter 只筛作品，
                    // 不重建分类条；如果不显式 rebuild，分类条会一直空着，
                    // 离线或 categories 快照缺失时用户连「全部 N」都看不到。
                    updateOnlineCategoryCounts(lastCategoriesResult, onlineWorks);
                    applyOnlineCategoryFilter(selectedOnlineCategory);
                    statusText.setText("◌ 正在连接电脑");
                }
            });
        });
    }

    /**
     * 本地快照年龄的人话描述。
     * @return 例：「3 分钟前」；无快照时返回 null（调用方自行省略该行）。
     */
    private String snapshotAgeText() {
        long at = onlineSnapshotAtMs > 0 ? onlineSnapshotAtMs : OnlineListCache.snapshotAtMs(this);
        if (at <= 0) return null;
        long min = Math.max(0, (System.currentTimeMillis() - at) / 60_000L);
        if (min < 1) return "刚刚";
        if (min < 60) return min + " 分钟前";
        long hour = min / 60;
        if (hour < 48) return hour + " 小时前";
        return (hour / 24) + " 天前";
    }

    private void clearOnlineUiForHostChange() {
        selectedOnlineCategory = WorkCategory.ALL;
        onlineWorks.clear();
        lastCategoriesResult = null;
        onlineListFromSnapshot = false;
        onlineSnapshotAtMs = 0L;
        if (isOnlineMode && categoryBar != null) {
            updateOnlineCategoryCounts(null, java.util.Collections.emptyList());
        }
    }

    private void switchToHostRecord(OnlineGalleryClient.HostRecord host) {
        if (host == null || host.url.isEmpty()) return;
        onlineClient.switchToHost(host.hostId, host.hostName, host.url);
        clearOnlineUiForHostChange();
        onlineNeedsApproval = false;
        pendingApprovalPromptOnSwitch = true;
        if (!isOnlineMode) {
            selectSourceMode(SOURCE_ONLINE);
        } else {
            worksContainer.removeAllViews();
            scannedCountText.setText("0");
            statusText.setText("◌ 正在切换至 " + (host.hostName.isEmpty() ? host.url : host.hostName));
            refreshOnlineWorks(true);
        }
    }

    private void renderHostSwitcherRows(LinearLayout listBox, List<OnlineGalleryClient.HostRecord> hosts,
                                        AlertDialog dialogRef, TextView countHintView) {
        listBox.removeAllViews();
        String pairedId = onlineClient.getPairedHostId();
        String activeUrl = onlineClient.resolveBaseUrl();
        if (hosts == null || hosts.isEmpty()) {
            TextView empty = text("暂未发现其他电脑，可确认同一 Wi-Fi 后点右上「刷新」或右下「重新自动发现」。", 12, false);
            empty.setTextColor(ThemePalette.getTextMuted(this));
            empty.setPadding(0, dp(10), 0, dp(10));
            listBox.addView(empty);
            return;
        }
        for (OnlineGalleryClient.HostRecord host : hosts) {
            boolean isCurrent = (!pairedId.isEmpty() && pairedId.equals(host.hostId))
                    || (pairedId.isEmpty() && activeUrl.equals(host.url));
            LinearLayout row = new LinearLayout(this);
            row.setOrientation(LinearLayout.HORIZONTAL);
            row.setGravity(Gravity.CENTER_VERTICAL);
            row.setPadding(dp(12), dp(11), dp(12), dp(11));
            row.setBackground(round(isCurrent ? ThemePalette.getBrandLightBg(this) : ThemePalette.getPillBg(this), 14));
            LinearLayout.LayoutParams rowLp = new LinearLayout.LayoutParams(-1, -2);
            rowLp.setMargins(0, dp(8), 0, 0);

            TextView dot = text("●", 11, true);
            dot.setTextColor(host.online ? ThemePalette.getBrandLightText(this) : ThemePalette.getTextMuted(this));
            LinearLayout.LayoutParams dotLp = new LinearLayout.LayoutParams(-2, -2);
            dotLp.setMargins(0, 0, dp(8), 0);
            row.addView(dot, dotLp);

            LinearLayout infoCol = new LinearLayout(this);
            infoCol.setOrientation(LinearLayout.VERTICAL);
            String titleStr = (host.hostName.isEmpty() ? "在线相册电脑" : host.hostName)
                    + (host.online ? " · 在线" : " · 离线");
            TextView tView = text(titleStr, 14, true);
            tView.setTextColor(isCurrent ? ThemePalette.getBrandLightText(this) : ThemePalette.getTextPrimary(this));
            infoCol.addView(tView);

            TextView uView = text(host.url, 11, false);
            uView.setTextColor(ThemePalette.getTextSecondary(this));
            infoCol.addView(uView);

            row.addView(infoCol, new LinearLayout.LayoutParams(0, -2, 1f));

            if (isCurrent) {
                TextView badge = text("当前", 11, true);
                badge.setTextColor(ThemePalette.getBrandLightText(this));
                badge.setBackground(round(ThemePalette.getCardBg(this), 10));
                badge.setPadding(dp(9), dp(4), dp(9), dp(4));
                row.addView(badge);
            } else {
                TextView swBadge = text("切换", 11, true);
                swBadge.setTextColor(ThemePalette.getTextPrimary(this));
                swBadge.setBackground(round(ThemePalette.getCardBg(this), 10));
                swBadge.setPadding(dp(9), dp(4), dp(9), dp(4));
                LinearLayout.LayoutParams swLp = new LinearLayout.LayoutParams(-2, -2);
                swLp.setMargins(0, 0, dp(6), 0);
                row.addView(swBadge, swLp);

                Button removeBtn = smallButton("×", false);
                removeBtn.setOnClickListener(v -> {
                    v.performHapticFeedback(android.view.HapticFeedbackConstants.VIRTUAL_KEY);
                    onlineClient.removeSavedHost(!host.hostId.isEmpty() ? host.hostId : host.url);
                    List<OnlineGalleryClient.HostRecord> updated = onlineClient.getKnownHosts();
                    if (countHintView != null) {
                        countHintView.setText("共发现 " + updated.size() + " 台电脑（权限各自独立）");
                    }
                    renderHostSwitcherRows(listBox, updated, dialogRef, countHintView);
                });
                row.addView(removeBtn, new LinearLayout.LayoutParams(dp(34), dp(30)));
            }

            row.setOnClickListener(v -> {
                v.performHapticFeedback(android.view.HapticFeedbackConstants.VIRTUAL_KEY);
                if (dialogRef != null && dialogRef.isShowing()) dialogRef.dismiss();
                switchToHostRecord(host);
            });
            listBox.addView(row, rowLp);
        }
    }

    private void showOnlineStatusOrConfigDialog() {
        String serverUrl = onlineClient.resolveBaseUrl();
        String pairedName = onlineClient.getPairedHostName();
        String pairedId = onlineClient.getPairedHostId();
        boolean hasBound = !pairedId.isEmpty();

        ScrollView scroll = new ScrollView(this);
        LinearLayout body = new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(dp(18), dp(8), dp(18), dp(8));

        LinearLayout statusCard = new LinearLayout(this);
        statusCard.setOrientation(LinearLayout.VERTICAL);
        statusCard.setPadding(dp(12), dp(10), dp(12), dp(10));
        statusCard.setBackground(round(ThemePalette.getPillBg(this), 12));
        String headline = !isOnlineMode
                ? "📱 当前在手机本地模式"
                : (hasBound
                        ? "● 已连接 " + (pairedName.isEmpty() ? "电脑" : pairedName) + " · " + onlineWorks.size() + " 套作品"
                        : "○ 暂未绑定电脑（连接后自动防串台）");
        TextView headTv = text(headline, 13, true);
        headTv.setTextColor(ThemePalette.getTextPrimary(this));
        statusCard.addView(headTv);
        TextView subTv = text((serverUrl.isEmpty() ? "未检测到服务地址" : serverUrl) + " · 同网默认防串台", 11, false);
        subTv.setTextColor(ThemePalette.getTextSecondary(this));
        LinearLayout.LayoutParams subLp = new LinearLayout.LayoutParams(-1, -2);
        subLp.setMargins(0, dp(2), 0, 0);
        statusCard.addView(subTv, subLp);
        body.addView(statusCard);

        LinearLayout headerRow = new LinearLayout(this);
        headerRow.setOrientation(LinearLayout.HORIZONTAL);
        headerRow.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout.LayoutParams hrLp = new LinearLayout.LayoutParams(-1, -2);
        hrLp.setMargins(0, dp(14), 0, dp(2));

        TextView listHeader = text("局域网电脑（自动发现）", 13, true);
        listHeader.setTextColor(ThemePalette.getTextPrimary(this));
        headerRow.addView(listHeader, new LinearLayout.LayoutParams(0, -2, 1f));

        Button rescanBtn = smallButton("刷新", false);
        headerRow.addView(rescanBtn, new LinearLayout.LayoutParams(-2, dp(30)));
        body.addView(headerRow, hrLp);

        TextView scanHint = text("正在自动搜索同一 Wi-Fi 下的电脑…", 11, false);
        scanHint.setTextColor(ThemePalette.getTextMuted(this));
        body.addView(scanHint);

        LinearLayout hostListBox = new LinearLayout(this);
        hostListBox.setOrientation(LinearLayout.VERTICAL);
        body.addView(hostListBox, new LinearLayout.LayoutParams(-1, -2));

        scroll.addView(body);

        AlertDialog dialog = new AlertDialog.Builder(this, ThemePalette.dialogThemeRes(this))
                .setTitle("切换电脑 / 连接状态")
                .setView(scroll)
                .setNegativeButton("关闭", null)
                .setNeutralButton("手动输 IP", (d, w) -> showEditPcIpDialog())
                .setPositiveButton("重新自动发现", (d, w) -> {
                    onlineClient.unlockPairedHost();
                    clearOnlineUiForHostChange();
                    toast("正在自动搜索局域网电脑…");
                    refreshOnlineWorks(true);
                })
                .create();

        Runnable runBeaconScan = () -> {
            scanHint.setText("正在扫描同一 Wi-Fi 下的在线电脑…");
            onlineClient.scanAllBeacons(1200L, new OnlineGalleryClient.Callback<List<OnlineGalleryClient.HostRecord>>() {
                @Override
                public void onSuccess(List<OnlineGalleryClient.HostRecord> hosts) {
                    if (!dialog.isShowing() || isFinishing()) return;
                    scanHint.setText("共发现 " + hosts.size() + " 台电脑（权限各自独立，点击即切）");
                    renderHostSwitcherRows(hostListBox, hosts, dialog, scanHint);
                }

                @Override
                public void onError(Exception e) {
                    if (!dialog.isShowing() || isFinishing()) return;
                    scanHint.setText("扫描完成（显示已保存电脑列表）");
                }
            });
        };

        rescanBtn.setOnClickListener(v -> {
            v.performHapticFeedback(android.view.HapticFeedbackConstants.VIRTUAL_KEY);
            runBeaconScan.run();
        });

        renderHostSwitcherRows(hostListBox, onlineClient.getKnownHosts(), dialog, scanHint);
        dialog.show();
        runBeaconScan.run();
    }

    private boolean autoDiscovering = false;
    /** 上次自动发现的时间戳：用「冷却」代替「一次性开关」，保证失败后可反复重试 */
    private long lastAutoDiscoverAtMs = 0L;
    private long autoDiscoverRetryDelayMs = 15000L;
    private static final long AUTO_DISCOVER_MAX_RETRY_DELAY_MS = 120000L;

    /**
     * 电脑端会把已使用的作品物理移走到对应次数文件夹，但手机端已同步到本地，
     * 因此这里把本地仍存活的「已发送N次」副本合并回列表并置顶，直到用户手动删除。
     */
    private void mergeLocalSentWorks() {
        long nowMs = System.currentTimeMillis();
        CleanupSettings.Values cleanup = CleanupSettings.read(this);
        List<OnlineWorkLifecycle.Item> usedItems =
                OnlineWorkLifecycle.getActiveUsedItems(this, nowMs, cleanup.moveAfterMs());
        if (usedItems == null || usedItems.isEmpty()) return;

        for (OnlineWorkLifecycle.Item item : usedItems) {
            boolean present = false;
            for (OnlineWorkEntry w : onlineWorks) {
                if (w.id.equals(item.id)) {
                    present = true;
                    break;
                }
            }
            if (!present) {
                // 【反诈尸铁律】：服务端已物理删除或归档的作品，本地绝不可注入旧记录死灰复燃！
                // 彻底清除本地脏记录，确保多端删除即时同步消失。
                OnlineWorkLifecycle.deletePermanently(this, item.id);
            }
        }
        // 注意：排序一律遵循服务端与 sortOnlineWorks 统一定标，严禁按各手机本地 usedItems 自行重排破坏多端一致性
    }

    /**
     * 刷新在线作品列表。
     *
     * 当前可见刷新只请求一次 works；works 成功后才请求 categories，避免服务端同时扫描。
     * 有列表（内存或本地快照）时，状态栏只说「正在刷新…」，而不是把
     * 「正在连接电脑在线相册…」摆在用户面前。失败不清除已有快照：
     *    原来无论有没有数据都会 `handleOnlineError` 把容器清空换成错误卡片 ——
     *    电脑关机时用户连上次的内容都看不到。
     */
    private void refreshOnlineWorks(boolean userInitiated) {
        onlineNeedsApproval = false;
        statusText.setClickable(false);
        if (userInitiated || onlineWorks.isEmpty() || onlineListFromSnapshot) {
            statusText.setText("◌ 正在连接电脑");
            statusText.setContentDescription(null);
        }

        onlineClient.fetchWorks(null, null, currentSortKey, userInitiated, new OnlineGalleryClient.Callback<List<OnlineWorkEntry>>() {
            @Override
            public void onSuccess(List<OnlineWorkEntry> works) {
                autoDiscoverRetryDelayMs = 15000L;
                // 连通成功：记住这条可用地址，下次直接复用
                onlineClient.markBaseUrlGood(onlineClient.resolveBaseUrl());
                if (!isOnlineMode || showingTrash) return;
                onlineWorks.clear();
                if (works != null) {
                    long nowMs = System.currentTimeMillis();
                    java.util.Set<String> pendingUseIds = getPendingUseSyncIds();
                    for (OnlineWorkEntry w : works) {
                        java.util.Set<String> localVers = getLocalDispatchedVersions(w.id);
                        Long recentAt = recentLocalUseAtMs.get(w.id);
                        boolean recentlyClickedLocally = (recentAt != null && (nowMs - recentAt) < 15000L);
                        boolean hasPendingUseSync = pendingUseIds.contains(w.id);
                        if (w.useCount > 0 && hasPendingUseSync) {
                            clearPendingUseSync(w.id);
                            hasPendingUseSync = false;
                        } else if (w.useCount == 0 && hasPendingUseSync) {
                            retryPendingUseSync(w.id);
                        }
                        if (w.useCount == 0
                                && (w.dispatchedVersions == null || w.dispatchedVersions.isEmpty())
                                && (w.dispatchedTo == null || w.dispatchedTo.isEmpty())
                                && !hasPendingUseSync
                                && !recentlyClickedLocally) {
                            if (!localVers.isEmpty()) {
                                clearLocalDispatchedVersions(w.id);
                                localVers = Collections.emptySet();
                            }
                            OnlineWorkLifecycle.deletePermanently(MainActivity.this, w.id);
                        }
                        if (!localVers.isEmpty() || hasPendingUseSync) {
                            List<String> mergedVers = new ArrayList<>(w.dispatchedVersions);
                            List<String> mergedDisp = new ArrayList<>(w.dispatchedTo);
                            for (String lv : localVers) {
                                if (!mergedVers.contains(lv)) mergedVers.add(lv);
                                String tag = getDeviceName() + "(" + lv + ")";
                                if (!mergedDisp.contains(tag)) mergedDisp.add(tag);
                            }
                            if (hasPendingUseSync && mergedVers.isEmpty()) {
                                String pendingTag = getPendingUseSyncVersion(w.id);
                                if (!pendingTag.isEmpty()) {
                                    mergedVers.add(pendingTag);
                                    mergedDisp.add(getDeviceName() + "(" + pendingTag + ")");
                                }
                            }
                            int mergedCount = Math.max(w.useCount, Math.max(mergedVers.size(), hasPendingUseSync ? 1 : 0));
                            OnlineWorkEntry mergedEntry = new OnlineWorkEntry(
                                    w.id, w.title, w.destination, w.stage,
                                    mergedCount, w.maxUses, mergedCount > 0, Math.max(0, w.maxUses - mergedCount),
                                    mergedCount >= 2 ? "已发送" : "已发1次",
                                    w.images, w.imageCount, w.copyText, w.hasCopyText,
                                    mergedDisp, w.updatedAt, w.garbage, w.garbageRemark,
                                    w.path, w.firstSharedAtMs, w.expireAtMs,
                                    Math.max(w.lastUsedAtMs, recentAt != null ? recentAt : (hasPendingUseSync ? nowMs : 0L)),
                                    w.originDevice, mergedVers,
                                    w.season, w.flowType, w.tags, w.sourceImages, w.sourceNames,
                                    w.hasSourceCompare, w.maxSimilarity, w.similarityTag,
                                    w.pipelineBadge, w.formattedDate, w.imageCountText
                            );
                            mergedEntry.videoFilename = w.videoFilename;
                            mergedEntry.livePhotos = w.livePhotos;
                            mergedEntry.workLabels = w.workLabels;
                            mergedEntry.categoryRaw = w.categoryRaw;
                            mergedEntry.subCategory = w.subCategory;
                            mergedEntry.thirdCategory = w.thirdCategory;
                            mergedEntry.month = w.month;
                            mergedEntry.facets = w.facets;
                            onlineWorks.add(mergedEntry);
                        } else {
                            onlineWorks.add(w);
                        }
                    }
                }
                // DSH-135: 已使用的作品在到期前统一置顶在货架顶部，并按当前选中排序方式排序（多端同步置顶）
                sortOnlineWorks(onlineWorks, currentSortKey);
                mergeLocalSentWorks();
                onlineListFromSnapshot = false;
                onlineSnapshotAtMs = 0L;
                if (lastCategoriesResult != null) {
                    updateOnlineCategoryCounts(lastCategoriesResult, onlineWorks);
                }
                applyOnlineCategoryFilter(selectedOnlineCategory);
                String modeBanner = onlineClient.isRemoteCatalogActive()
                        ? "● 远程已连接" : "● 局域网已连接";
                boolean hasActiveFilter = activeOnlineFilterCount() > 0
                        || (searchQuery != null && !searchQuery.trim().isEmpty());
                boolean hitLineShown = hasActiveFilter && !onlineWorks.isEmpty() && lastRenderedOnlineCategoryTotal > 0;
                if (!hitLineShown) {
                    android.text.SpannableString coloredBanner = new android.text.SpannableString(modeBanner);
                    coloredBanner.setSpan(
                            new android.text.style.ForegroundColorSpan(ThemePalette.getBrandLightText(MainActivity.this)),
                            0, 1, android.text.Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
                    statusText.setText(coloredBanner);
                }
                statusText.setContentDescription(null);
                statusText.setClickable(false);
                finishVisibleRefresh(modeBanner);
                refreshOnlineCategoriesAfterWorks(userInitiated);
            }

            @Override
            public void onError(Exception error) {
                if (!isOnlineMode) return;
                if (OnlineGalleryClient.isApprovalRequired(error)) {
                    onlineNeedsApproval = true;
                    boolean shouldPopPrompt = pendingApprovalPromptOnSwitch;
                    pendingApprovalPromptOnSwitch = false;
                    clearOnlineUiForHostChange();
                    OnlineListCache.clear(MainActivity.this);
                    statusText.setText("○ 设备未授权 · 点击申请");
                    statusText.setContentDescription("设备未授权，点按申请访问权限");
                    statusText.setClickable(true);
                    finishVisibleRefresh("设备未授权，请申请访问权限");
                    renderOnlineApprovalCard();
                    onlineClient.fetchServerFingerprint(new OnlineGalleryClient.Callback<String>() {
                        @Override
                        public void onSuccess(String fp) {
                            if (onlineNeedsApproval && isOnlineMode && !isFinishing()) {
                                renderOnlineApprovalCard();
                            }
                        }

                        @Override
                        public void onError(Exception ignored) {}
                    });
                    if (shouldPopPrompt && !isFinishing()) {
                        showApprovalRequestDialog();
                    }
                    return;
                }
                if (!onlineWorks.isEmpty()) {
                    // 有快照/旧数据：保留用户已经看到的列表，只做软提示
                    String msg = OnlineGalleryClient.userFacingErrorMessage(error);
                    statusText.setText("○ 电脑离线");
                    statusText.setContentDescription("电脑离线，保留快照：" + msg);
                    finishVisibleRefresh("已保留本地快照（刷新失败）");
                } else {
                    handleOnlineError("读取作品列表失败", error);
                }
                tryAutoDiscoverPc(userInitiated);
            }
        });
    }

    /** 列表成功后再拉分类，避免两个服务端全量扫描入口同时争用扫描器。 */
    private void refreshOnlineCategoriesAfterWorks(boolean refresh) {
        onlineClient.fetchCategories(refresh, new OnlineGalleryClient.Callback<OnlineGalleryClient.CategoriesResult>() {
            @Override
            public void onSuccess(OnlineGalleryClient.CategoriesResult catResult) {
                if (!isOnlineMode || showingTrash) return;
                String prevCat = selectedOnlineCategory;
                lastCategoriesResult = catResult;
                updateOnlineCategoryCounts(catResult, onlineWorks);
                if (!onlineWorks.isEmpty() && !prevCat.equals(selectedOnlineCategory)) {
                    applyOnlineCategoryFilter(selectedOnlineCategory);
                }
            }

            @Override
            public void onError(Exception error) {
                // 分类失败不致命：列表照样能看，只有分类数字会缺
                Log.i("MainActivity", "在线分类刷新失败: " + error.getMessage());
            }
        });
        onlineClient.fetchFilterOptions(new OnlineGalleryClient.Callback<OnlineGalleryClient.FilterOptionsResult>() {
            @Override
            public void onSuccess(OnlineGalleryClient.FilterOptionsResult result) {
                lastFilterOptions = result;
                if (isOnlineMode && !showingTrash && !showingOnlineRecycle) {
                    updateActiveFilterChipsBar();
                }
            }
            @Override
            public void onError(Exception error) {
                Log.i("MainActivity", "在线筛选维度刷新失败: " + error.getMessage());
            }
        });
    }

    /**
     * 启动局域网信标监听：电脑端每 2 秒广播一次自身地址，手机被动接收即可，
     * 不必自己扫描。收到「新地址」时自动切过去并刷新 —— 在线相册稳定可读的关键。
     */
    private void startOnlineBeaconListener() {
        onlineClient.startBeaconListener(() -> {
            if (!isOnlineMode || statusText == null) return;
            statusText.setText("◌ 正在连接电脑");
            statusText.setContentDescription(null);
            refreshOnlineWorks(false);
        });
    }

    /**
     * 连接失败时自动在局域网搜索电脑在线相册服务。
     * 修复要点：早期版本用「一次性开关」，一旦首次搜索失败就永久放弃，
     * 导致纯 Wi-Fi 设备（vivo/华为）整个进程都卡在 127.0.0.1 读不到作品。
     * 现在失败后按 15/30/60/120 秒退避；手动重试可立即执行。
     */
    private void tryAutoDiscoverPc() {
        tryAutoDiscoverPc(false);
    }

    private void tryAutoDiscoverPc(boolean force) {
        if (autoDiscovering) return;
        // 自动恢复时已有本地快照就别打断用户；手动重试会绕过此保护。
        if (!force && onlineListFromSnapshot && onlineWorks != null && !onlineWorks.isEmpty()) {
            String age = snapshotAgeText();
            if (age != null) return;
        }
        long now = System.currentTimeMillis();
        if (!force && now - lastAutoDiscoverAtMs < autoDiscoverRetryDelayMs) return;
        lastAutoDiscoverAtMs = now;
        autoDiscovering = true;
        statusText.setText("◌ 正在连接电脑");
        onlineClient.discoverPcServer(new OnlineGalleryClient.Callback<String>() {
            @Override
            public void onSuccess(String baseUrl) {
                autoDiscovering = false;
                lastAutoDiscoverAtMs = System.currentTimeMillis();
                if (!isOnlineMode) return;
                refreshOnlineWorks(false);
            }

            @Override
            public void onError(Exception error) {
                autoDiscovering = false;
                lastAutoDiscoverAtMs = System.currentTimeMillis();
                autoDiscoverRetryDelayMs = Math.min(autoDiscoverRetryDelayMs * 2,
                        AUTO_DISCOVER_MAX_RETRY_DELAY_MS);
                if (!isOnlineMode) return;
                // 【0.8.43 修】不再覆盖 snapshot 状态条；改成在底部悄悄提示，让顶部状态栏继续显示「本地快照 · X 分钟前」。
                statusText.setText("○ 电脑离线");
                String snapNote = snapshotAgeText();
                if (snapNote != null) {
                    toast("⚠️ 暂时连不上电脑（本地快照 · " + snapNote + " 仍可秒开）");
                } else {
                    statusText.setContentDescription("电脑离线，可稍后点重试连接");
                }
            }
        });
    }

    private void handleOnlineError(String prefix, Exception error) {
        finishVisibleRefresh("连接失败");
        String msg = OnlineGalleryClient.userFacingErrorMessage(error);
        statusText.setText("○ 电脑离线");
        statusText.setContentDescription(prefix + "：" + msg);
        worksContainer.removeAllViews();
        scannedCountText.setText("0");

        LinearLayout errorCard = new LinearLayout(this);
        errorCard.setOrientation(LinearLayout.VERTICAL);
        errorCard.setPadding(dp(18), dp(24), dp(18), dp(24));
        errorCard.setBackground(round(ThemePalette.getCardBg(MainActivity.this), 16));
        errorCard.setGravity(Gravity.CENTER);

        TextView title = text("未连接到电脑在线相册", 16, true);
        title.setTextColor(ThemePalette.getDangerColor(MainActivity.this));
        errorCard.addView(title);

        TextView hint = text("请确认：\n1. 电脑端已启动在线相册服务（端口 45835）\n2. 手机与电脑连接同一 Wi-Fi 网络\n3. 电脑防火墙已放行 45835 端口", 13, false);
        hint.setTextColor(ThemePalette.getTextSecondary(MainActivity.this));
        hint.setLineSpacing(dp(3), 1.15f);
        LinearLayout.LayoutParams hintParams = new LinearLayout.LayoutParams(-1, -2);
        hintParams.setMargins(0, dp(12), 0, dp(16));
        errorCard.addView(hint, hintParams);

        LinearLayout btnRow = new LinearLayout(this);
        btnRow.setOrientation(LinearLayout.HORIZONTAL);
        btnRow.setGravity(Gravity.CENTER);

        Button retryBtn = smallButton("重试连接", true);
        retryBtn.setOnClickListener(v -> refreshOnlineWorks(true));
        btnRow.addView(retryBtn, new LinearLayout.LayoutParams(-2, dp(38)));

        Button setIpBtn = smallButton("切换 / 搜电脑", false);
        setIpBtn.setOnClickListener(v -> showOnlineStatusOrConfigDialog());
        LinearLayout.LayoutParams ipParams = new LinearLayout.LayoutParams(-2, dp(38));
        ipParams.setMargins(dp(12), 0, 0, 0);
        btnRow.addView(setIpBtn, ipParams);

        errorCard.addView(btnRow);
        worksContainer.addView(errorCard, new LinearLayout.LayoutParams(-1, -2));
    }

    // ==================== DSH-131: 分类 Tab 智能频次排序与长按 📌 钉住 ====================
    private static final String PREF_ONLINE_CATEGORIES = "online_category_prefs";
    private static final String KEY_PINNED_CATEGORIES = "pinned_categories_json";
    private static final String KEY_CATEGORY_USAGE_PREFIX = "cat_usage_";

    private List<String> getOnlinePinnedCategories() {
        android.content.SharedPreferences sp = getSharedPreferences(PREF_ONLINE_CATEGORIES, MODE_PRIVATE);
        String json = sp.getString(KEY_PINNED_CATEGORIES, "[]");
        List<String> list = new ArrayList<>();
        try {
            org.json.JSONArray arr = new org.json.JSONArray(json);
            for (int i = 0; i < arr.length(); i++) {
                String item = arr.optString(i);
                if (item != null && !item.isEmpty() && !list.contains(item)) {
                    list.add(item);
                }
            }
        } catch (Exception ignored) {}
        return list;
    }

    private void saveOnlinePinnedCategories(List<String> list) {
        android.content.SharedPreferences sp = getSharedPreferences(PREF_ONLINE_CATEGORIES, MODE_PRIVATE);
        org.json.JSONArray arr = new org.json.JSONArray();
        for (String item : list) {
            arr.put(item);
        }
        sp.edit().putString(KEY_PINNED_CATEGORIES, arr.toString()).apply();
    }

    private int getOnlineCategoryUsageCount(String catKey) {
        if (catKey == null) return 0;
        android.content.SharedPreferences sp = getSharedPreferences(PREF_ONLINE_CATEGORIES, MODE_PRIVATE);
        return sp.getInt(KEY_CATEGORY_USAGE_PREFIX + catKey, 0);
    }

    private void incrementOnlineCategoryUsageCount(String catKey) {
        if (catKey == null || catKey.isEmpty() || WorkCategory.ALL.equals(catKey) || "全部".equals(catKey)) return;
        android.content.SharedPreferences sp = getSharedPreferences(PREF_ONLINE_CATEGORIES, MODE_PRIVATE);
        int cur = sp.getInt(KEY_CATEGORY_USAGE_PREFIX + catKey, 0);
        sp.edit().putInt(KEY_CATEGORY_USAGE_PREFIX + catKey, cur + 1).apply();
    }

    private void toggleOnlinePinnedCategory(String catKey, String displayBase) {
        if (catKey == null || WorkCategory.ALL.equals(catKey) || "全部".equals(catKey)) return;
        List<String> pinned = getOnlinePinnedCategories();
        if (pinned.contains(catKey)) {
            pinned.remove(catKey);
            toast("已取消【" + displayBase + "】固定");
        } else {
            pinned.add(catKey);
            toast("📌 已将【" + displayBase + "】固定在前排最前");
        }
        saveOnlinePinnedCategories(pinned);
        updateOnlineCategoryCounts(lastCategoriesResult, onlineWorks);
        Button btn = onlineCategoryButtons.get(catKey);
        if (btn != null && categoryScrollView != null) {
            categoryScrollView.post(() -> {
                int scrollX = btn.getLeft() - (categoryScrollView.getWidth() - btn.getWidth()) / 2;
                categoryScrollView.smoothScrollTo(Math.max(0, scrollX), 0);
            });
        }
    }

    private static class CategoryDisplayItem {
        final String key;
        final String displayBase;
        final int count;
        final boolean isPinned;
        final int usageScore;

        CategoryDisplayItem(String key, String displayBase, int count, boolean isPinned, int usageScore) {
            this.key = key;
            this.displayBase = displayBase;
            this.count = count;
            this.isPinned = isPinned;
            this.usageScore = usageScore;
        }
    }

    private void updateOnlineCategoryCounts(OnlineGalleryClient.CategoriesResult catResult, List<OnlineWorkEntry> entries) {
        categoryBar.removeAllViews();
        onlineCategoryButtons.clear();
        onlineCategoryLabels.clear();

        boolean hasLiveEntries = entries != null && !entries.isEmpty();
        java.util.Map<String, Integer> liveCounts = new java.util.LinkedHashMap<>();
        if (hasLiveEntries) {
            for (OnlineWorkEntry w : entries) {
                String dest = w.destination;
                if (dest == null || dest.trim().isEmpty()) {
                    dest = w.categoryRaw;
                }
                if (dest == null || dest.trim().isEmpty()) continue;
                dest = dest.trim();
                liveCounts.put(dest, liveCounts.getOrDefault(dest, 0) + 1);
            }
        }
        int totalCount = hasLiveEntries ? entries.size() : (catResult != null ? catResult.total : 0);
        String allLabel = "全部 " + totalCount;
        Button allBtn = createOnlineCategoryButton(WorkCategory.ALL, "全部", allLabel,
                WorkCategory.ALL.equals(selectedOnlineCategory), false);
        categoryBar.addView(allBtn);
        onlineCategoryButtons.put(WorkCategory.ALL, allBtn);
        onlineCategoryLabels.put(WorkCategory.ALL, "全部");

        List<String> pinnedList = getOnlinePinnedCategories();
        java.util.Map<String, CategoryDisplayItem> rawItems = new java.util.LinkedHashMap<>();

        if (catResult != null && catResult.categories != null) {
            for (OnlineGalleryClient.CategoryItem cat : catResult.categories) {
                if ("全部".equals(cat.name) || WorkCategory.ALL.equals(cat.name) || rawItems.containsKey(cat.name)) continue;
                if ("待首发".equals(cat.name) || "已发1次".equals(cat.name) || "已发2次".equals(cat.name)) continue;
                int cnt = hasLiveEntries ? liveCounts.getOrDefault(cat.name, 0) : cat.count;
                if (cnt <= 0 && !cat.name.equals(selectedOnlineCategory)) continue;
                String displayBase = formatFolderLabel(cat.name);
                boolean isPinned = pinnedList.contains(cat.name);
                int score = getOnlineCategoryUsageCount(cat.name);
                rawItems.put(cat.name, new CategoryDisplayItem(cat.name, displayBase, cnt, isPinned, score));
            }
        } else {
            for (java.util.Map.Entry<String, Integer> item : liveCounts.entrySet()) {
                String k = item.getKey();
                if (WorkCategory.ALL.equals(k) || "全部".equals(k)) continue;
                if ("待首发".equals(k) || "已发1次".equals(k) || "已发2次".equals(k)) continue;
                if (item.getValue() <= 0 || rawItems.containsKey(k)) continue;
                String displayBase = formatFolderLabel(k);
                boolean isPinned = pinnedList.contains(k);
                int score = getOnlineCategoryUsageCount(k);
                rawItems.put(k, new CategoryDisplayItem(k, displayBase, item.getValue(), isPinned, score));
            }
        }

        // 【多端对齐铁律】货架与分类栏必须以服务端为唯一真源，保持绝对一致的顺序！
        // 严禁各设备按各自本地点击频次打乱排序，导致两台手机并排显示不同顺序。
        List<CategoryDisplayItem> sortedItems = new ArrayList<>();
        // 阶段 1: 📌 用户显式钉住项（如果有）
        for (String pinKey : pinnedList) {
            if (rawItems.containsKey(pinKey)) {
                sortedItems.add(rawItems.remove(pinKey));
            }
        }
        // 阶段 2: 保持服务端权威分类原始顺序
        sortedItems.addAll(rawItems.values());

        // 依次构建并挂载排序后的分类按钮
        for (CategoryDisplayItem item : sortedItems) {
            String fullLabel = item.displayBase + " " + item.count;
            Button btn = createOnlineCategoryButton(item.key, item.displayBase, fullLabel,
                    item.key.equals(selectedOnlineCategory), item.isPinned);
            categoryBar.addView(btn);
            onlineCategoryButtons.put(item.key, btn);
            onlineCategoryLabels.put(item.key, item.displayBase);
        }

        // 追加「♻️ 已发送」直达按钮，货架首页一眼可见并一键直达电脑端已发送库
        int sentTotal = 0;
        if (catResult != null && catResult.stages != null) {
            for (OnlineGalleryClient.CategoryItem s : catResult.stages) {
                if ("已发送".equals(s.name)) {
                    sentTotal = s.count;
                    break;
                }
            }
        }
        String sentLabel = sentTotal > 0 ? ("♻️ 已发送 " + sentTotal) : "♻️ 已发送";
        Button sentRecycleBtn = createOnlineCategoryButton("RECYCLE_SENT", "已发送", sentLabel, false, false);
        sentRecycleBtn.setOnClickListener(v -> {
            toast("电脑端回收站（_已发送）");
            showOnlineRecycle("sent");
        });
        categoryBar.addView(sentRecycleBtn);
    }

    private Button createOnlineCategoryButton(String key, String displayBase, String buttonText,
                                              boolean isSelected, boolean isPinned) {
        Button button = new Button(this);
        String finalLabel = isPinned ? ("📌 " + buttonText) : buttonText;
        button.setText(finalLabel);
        button.setAllCaps(false);
        button.setTextSize(12);
        button.setSingleLine(true);
        button.setEllipsize(null);
        button.setMinHeight(dp(36));
        button.setMinimumHeight(dp(36));
        button.setMinWidth(0);
        button.setMinimumWidth(dp(44));
        button.setPadding(dp(10), dp(2), dp(10), dp(2));
        button.setStateListAnimator(null);
        button.setElevation(0);
        button.setGravity(Gravity.CENTER);
        applyOnlineCategoryButtonStyle(button, isSelected, isPinned);

        button.setOnClickListener(v -> {
            incrementOnlineCategoryUsageCount(key);
            selectOnlineCategory(key, true);
        });

        if (!WorkCategory.ALL.equals(key) && !"全部".equals(key)) {
            button.setOnLongClickListener(v -> {
                v.performHapticFeedback(android.view.HapticFeedbackConstants.LONG_PRESS);
                toggleOnlinePinnedCategory(key, displayBase);
                return true;
            });
        }

        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-2, -2);
        params.setMargins(dp(2), 0, dp(2), 0);
        button.setLayoutParams(params);
        return button;
    }

    private void applyOnlineCategoryButtonStyle(Button button, boolean isSelected, boolean isPinned) {
        applyCategoryButtonStyle(button, isSelected);
    }

    private void selectOnlineCategory(String catKey, boolean showToast) {
        if (catKey == null || !onlineCategoryButtons.containsKey(catKey)) return;
        selectedOnlineCategory = catKey;
        OnlineFilterState.CategoryFilterState slot = currentOnlineFilterSlot();
        if (!slot.autoMemory) {
            slot.clearFilters();
        }
        String targetSort = (slot.sortMode == null || slot.sortMode.isEmpty() || "default".equals(slot.sortMode))
                ? DEFAULT_ONLINE_SORT : slot.sortMode;
        if (!targetSort.equals(currentSortKey)) {
            currentSortKey = targetSort;
            if (sortKeyButton != null) updateSortKeyButtonStyle();
            sortOnlineWorks(onlineWorks, currentSortKey);
        }
        List<String> pinnedList = getOnlinePinnedCategories();
        for (Map.Entry<String, Button> item : onlineCategoryButtons.entrySet()) {
            boolean isPinned = pinnedList.contains(item.getKey());
            applyOnlineCategoryButtonStyle(item.getValue(), item.getKey().equals(selectedOnlineCategory), isPinned);
        }
        updateFilterButtonStyle();
        applyOnlineCategoryFilter(selectedOnlineCategory);
        Button activeBtn = onlineCategoryButtons.get(catKey);
        if (activeBtn != null && categoryScrollView != null) {
            int scrollX = activeBtn.getLeft() - (categoryScrollView.getWidth() - activeBtn.getWidth()) / 2;
            categoryScrollView.smoothScrollTo(Math.max(0, scrollX), 0);
        }
        if (showToast) {
            String displayBase = onlineCategoryLabels.get(catKey);
            if (displayBase == null) displayBase = catKey;
            int fc = slot.activeCount();
            if (slot.autoMemory && fc > 0) {
                toast("已恢复「" + displayBase + "」上次保存的 " + fc + " 项筛选");
            } else {
                toast("已显示 " + displayBase);
            }
        }
    }

    // ==================================================================
    // 在线回收站（电脑端 45835）：已使用 / 已标记垃圾 双 Tab
    // ------------------------------------------------------------------
    // 电脑端阶段库：
    //   已使用   -> _已发送  ：点过平台按钮、useCount>=1
    //   已标记垃圾 -> _垃圾作品（后续参考分析）   ：手机端点删除判定为垃圾，永久保留
    // 「恢复」两个 Tab 通用：移回「已发送0次」+ 次数归零 + 撤销垃圾标记。
    // ==================================================================

    private Button recycleTabButton(String label) {
        Button btn = new Button(this);
        styleOnlineRecycleTab(btn, label, false, 0);
        return btn;
    }

    private void styleOnlineRecycleTab(Button btn, String label, boolean selected, int count) {
        if (btn == null) return;
        String text = (label == null ? "" : label) + (count > 0 ? " " + count : "");
        btn.setText(text);
        btn.setAllCaps(false);
        btn.setTextSize(13);
        btn.setTypeface(null, selected ? android.graphics.Typeface.BOLD : android.graphics.Typeface.NORMAL);
        btn.setPadding(dp(8), 0, dp(8), 0);
        if (selected) {
            btn.setTextColor(Color.WHITE);
            btn.setBackground(round(Color.rgb(15, 135, 88), 11));
        } else {
            btn.setTextColor(ThemePalette.getTextSecondary(MainActivity.this));
            btn.setBackground(round(ThemePalette.getPillBg(MainActivity.this), 11));
        }
    }

    private void refreshOnlineRecycleTabStyles() {
        styleOnlineRecycleTab(onlineRecycleSentTabButton, "已发送",
                "sent".equals(onlineRecycleTab), onlineRecycleSentCount);
        styleOnlineRecycleTab(onlineRecycleGarbageTabButton, "已标记垃圾",
                "garbage".equals(onlineRecycleTab), onlineRecycleGarbageCount);
    }

    private void refreshLocalTrashTabStyles() {
        styleOnlineRecycleTab(localTrashDeletedTabButton, "已删除",
                "deleted".equals(localTrashTab), localTrashDeletedCount);
        styleOnlineRecycleTab(localTrashGarbageTabButton, "已标记垃圾",
                "garbage".equals(localTrashTab), localTrashGarbageCount);
    }

    /** 切换手机本地回收站 Tab（已删除 / 已标记垃圾），与在线回收站的 selectOnlineRecycleTab 同构。 */
    private void selectLocalTrashTab(String tab) {
        localTrashTab = "garbage".equals(tab) ? "garbage" : "deleted";
        refreshLocalTrashTabStyles();
        refreshWorks();
    }

    private void selectOnlineRecycleTab(String tab) {
        String want = "garbage".equals(tab) ? "garbage" : "sent";
        onlineRecycleTab = want;
        onlineRecyclePageLimit = 30;
        refreshOnlineRecycleTabStyles();
        loadOnlineRecycle(want, true);
    }

    /** 进入在线回收站（顶栏「回收站」按钮在在线模式下走这里，不再错进本地回收站）。 */
    private void showOnlineRecycle(String tab) {
        selectedWorkIds.clear();
        quickTrashButton.setVisibility(View.GONE);
        showingTrash = false;
        enteredTrashFromOnline = false;
        showingOnlineRecycle = true;
        onlineRecycleTab = "garbage".equals(tab) ? "garbage" : "sent";
        onlineRecyclePageLimit = 30;
        onlineRecycleWorks.clear();

        if (collapsibleHeader != null) collapsibleHeader.setVisibility(View.GONE);
        if (collapsibleHeader != null) collapsibleHeader.setVisibility(View.GONE);
        if (searchBar != null) searchBar.setVisibility(View.GONE);
        categorySelector.setVisibility(View.GONE);
        if (onlineRecycleTabBar != null) onlineRecycleTabBar.setVisibility(View.VISIBLE);
        if (localTrashTabBar != null) localTrashTabBar.setVisibility(View.GONE);
        refreshOnlineRecycleTabStyles();

        leftModeButton.setImageResource(R.drawable.ic_album_back);
        leftModeButton.setContentDescription("返回在线作品");
        leftModeButton.setVisibility(View.VISIBLE);
        rightModeButton.setImageResource(R.drawable.ic_album_refresh);
        rightModeButton.setContentDescription("刷新在线回收站");
        headingText.setText("在线回收站");
        footerNote.setText("♻️ 在线回收站：读取电脑端「_已发送」与「_垃圾作品」两个阶段库。"
                + "点「恢复」即移回「已发送0次」并归零次数、撤销垃圾标记；垃圾样本库电脑端永久保留，不会自动清理。");
        worksContainer.removeAllViews();
        worksContainer.addView(recycleLocalTrashEntry(), margins(0, 0, 0, dp(10)));
        scannedCountText.setText("0");

        loadOnlineRecycle(onlineRecycleTab, false);
    }

    private void loadOnlineRecycle(String tab, boolean userInitiated) {
        final String want = "garbage".equals(tab) ? "garbage" : "sent";
        statusText.setText("正在读取电脑在线回收站…");
        onlineClient.fetchRecycle(want, new OnlineGalleryClient.Callback<OnlineGalleryClient.RecycleResult>() {
            @Override
            public void onSuccess(OnlineGalleryClient.RecycleResult result) {
                if (!isOnlineMode || !showingOnlineRecycle) return;
                // 两个 Tab 的角标数字用同一份 counts，保证与各自列表 total 严格一致
                onlineRecycleSentCount = result.sentCount;
                onlineRecycleGarbageCount = result.garbageCount;
                refreshOnlineRecycleTabStyles();
                if (!want.equals(onlineRecycleTab)) return; // 期间用户切了 Tab，丢弃过期结果
                onlineRecycleWorks.clear();
                onlineRecycleWorks.addAll(result.works);
                renderOnlineRecycleCards();
                statusText.setText("♻️ 在线回收站 · 已发送 " + onlineRecycleSentCount
                        + " · 已标记垃圾 " + onlineRecycleGarbageCount);
                finishVisibleRefresh("在线回收站已刷新");
            }

            @Override
            public void onError(Exception error) {
                if (!isOnlineMode || !showingOnlineRecycle) return;
                String msg = OnlineGalleryClient.userFacingErrorMessage(error);
                statusText.setText("读取在线回收站失败 (" + msg + ")");
                finishVisibleRefresh("读取失败");
            }
        });
    }

    private void renderOnlineRecycleCards() {
        if (!isOnlineMode || !showingOnlineRecycle) return;
        resetOnlineThumbScheduler();
        worksContainer.removeAllViews();
        scannedCountText.setText(String.valueOf(onlineRecycleWorks.size()));
        worksContainer.addView(recycleLocalTrashEntry(), margins(0, 0, 0, dp(10)));

        if (onlineRecycleWorks.isEmpty()) {
            String emptyMsg = "garbage".equals(onlineRecycleTab)
                    ? "电脑端「_垃圾作品」暂为空\n手机端判定删除的作品会永久保留在这里，供后续参考分析"
                    : "电脑端「_已发送」暂为空\n电脑端把文件发送到设备后会自动归档到这里";
            TextView empty = text(emptyMsg, 14, false);
            empty.setGravity(Gravity.CENTER);
            empty.setTextColor(ThemePalette.getTextMuted(MainActivity.this));
            empty.setPadding(dp(14), dp(28), dp(14), dp(28));
            empty.setBackground(round(ThemePalette.getCardBg(MainActivity.this), 18));
            worksContainer.addView(empty, new LinearLayout.LayoutParams(-1, -2));
            return;
        }

        int showCount = Math.min(onlineRecycleWorks.size(), onlineRecyclePageLimit);
        for (int i = 0; i < showCount; i++) {
            worksContainer.addView(onlineRecycleCard(onlineRecycleWorks.get(i)), margins(0, 0, 0, dp(10)));
        }

        if (onlineRecycleWorks.size() > showCount) {
            Button loadMoreBtn = new Button(this);
            loadMoreBtn.setText("加载更多 (已显示 " + showCount + " / " + onlineRecycleWorks.size() + " 套)");
            loadMoreBtn.setAllCaps(false);
            loadMoreBtn.setTextSize(13);
            loadMoreBtn.setTextColor(ThemePalette.getBrandLightText(MainActivity.this));
            loadMoreBtn.setBackground(roundWithStroke(ThemePalette.getCardBg(MainActivity.this), 14, ThemePalette.getBrandSoftStroke(MainActivity.this)));
            loadMoreBtn.setPadding(dp(16), dp(10), dp(16), dp(10));
            loadMoreBtn.setOnClickListener(v -> {
                onlineRecyclePageLimit += 30;
                renderOnlineRecycleCards();
            });
            LinearLayout.LayoutParams btnParams = new LinearLayout.LayoutParams(-1, dp(44));
            btnParams.setMargins(dp(12), dp(8), dp(12), dp(12));
            worksContainer.addView(loadMoreBtn, btnParams);
        }

    }

    /** 电脑回收站列表顶部保留「手机本地回收站」入口，避免在线模式再也进不去本地回收站。 */
    private View recycleLocalTrashEntry() {
        Button btn = new Button(this);
        btn.setText("切换到手机回收站");
        btn.setAllCaps(false);
        btn.setTextSize(13);
        btn.setTextColor(ThemePalette.getTextSecondary(MainActivity.this));
        btn.setBackground(roundWithStroke(ThemePalette.getCardBg(MainActivity.this), 14, ThemePalette.getDividerColor(MainActivity.this)));
        btn.setPadding(dp(14), dp(10), dp(14), dp(10));
        btn.setContentDescription("打开手机本地回收站");
        btn.setOnClickListener(v -> {
            toast("手机本地回收站");
            showTrash();
        });
        return btn;
    }

    // DSH-094：对称方向 —— 本地回收站（从在线模式进入时）顶部追加「电脑端回收站」入口，
    // 与 recycleLocalTrashEntry 互为镜像。
    private View buildOnlineRecycleEntry() {
        Button btn = new Button(this);
        btn.setText("切换到电脑回收站");
        btn.setAllCaps(false);
        btn.setTextSize(13);
        btn.setTextColor(ThemePalette.getInfoBadgeText(MainActivity.this));
        btn.setBackground(roundWithStroke(ThemePalette.getInfoBadgeBg(MainActivity.this), 14, ThemePalette.getInfoBadgeStroke(MainActivity.this)));
        btn.setPadding(dp(14), dp(10), dp(14), dp(10));
        btn.setContentDescription("打开电脑端回收站");
        btn.setOnClickListener(v -> {
            toast("电脑端回收站");
            showOnlineRecycle("sent");
        });
        return btn;
    }

    private View onlineRecycleCard(OnlineWorkEntry work) {
        LinearLayout card = card();
        card.setTag("online_recycle:" + work.id);
        card.setOrientation(LinearLayout.VERTICAL);
        if (work.garbage) {
            card.setBackground(roundWithStroke(ThemePalette.getCardBg(MainActivity.this), 16, ThemePalette.getCardStroke(MainActivity.this)));
            card.setElevation(0);
        }

        LinearLayout titleRow = new LinearLayout(this);
        titleRow.setOrientation(LinearLayout.HORIZONTAL);
        titleRow.setGravity(Gravity.CENTER_VERTICAL);

        String badgeText = work.garbage ? "🗑️ 垃圾样本" : ("✅ 已使用 " + Math.max(1, work.useCount) + " 次");
        TextView stageBadge = text(badgeText, 11, true);
        stageBadge.setTextColor(work.garbage ? ThemePalette.getDangerColor(MainActivity.this) : ThemePalette.getWarnBadgeText(MainActivity.this));
        stageBadge.setBackground(round(work.garbage ? ThemePalette.getDangerSoftBg(MainActivity.this) : ThemePalette.getWarnBadgeBg(MainActivity.this), 8));
        stageBadge.setPadding(dp(6), dp(2), dp(6), dp(2));
        LinearLayout.LayoutParams stageParams = new LinearLayout.LayoutParams(-2, -2);
        stageParams.setMargins(0, 0, dp(6), 0);
        titleRow.addView(stageBadge, stageParams);

        if (work.destination != null && !work.destination.isEmpty() && !"其他".equals(work.destination)) {
            TextView destBadge = text(work.destination, 11, true);
            destBadge.setTextColor(ThemePalette.getBrandLightText(MainActivity.this));
            destBadge.setBackground(round(ThemePalette.getBrandLightBg(MainActivity.this), 8));
            destBadge.setPadding(dp(6), dp(2), dp(6), dp(2));
            LinearLayout.LayoutParams destParams = new LinearLayout.LayoutParams(-2, -2);
            destParams.setMargins(0, 0, dp(6), 0);
            titleRow.addView(destBadge, destParams);
        }

        TextView name = text(formatDisplayTitle(work.title), 14, true);
        name.setMaxLines(1);
        name.setEllipsize(android.text.TextUtils.TruncateAt.END);
        titleRow.addView(name, new LinearLayout.LayoutParams(0, -2, 1));
        card.addView(titleRow);

        if (work.images != null && !work.images.isEmpty()) {
            card.addView(onlinePreviewStrip(work), margins(0, dp(4), 0, dp(2)));
        }

        StringBuilder detail = new StringBuilder();
        // 元信息统一口径（与 iOS `configureOnline` 逐字一致）：
        // `💻 电脑在线 · N 图 · 使用态` + 日期后缀（日期格式见 extractTimestampBadge）。
        detail.append("💻 电脑在线 · ").append(work.imageCount).append(" 图 · ")
              .append(work.useCount > 0 ? "已使用 " + work.useCount + " 次" : "未使用");
        String timeBadge = extractTimestampBadge(work.id);
        if (timeBadge.isEmpty()) timeBadge = extractTimestampBadge(work.title);
        if (!timeBadge.isEmpty()) detail.append(" · ").append(timeBadge);
        if (work.dispatchedTo != null && !work.dispatchedTo.isEmpty()) {
            detail.append("\n记录：").append(String.join("、", work.dispatchedTo));
        }
        if (work.garbage) {
            // DSH-093 A3：与本地回收站同一格式 —— 原本在线卡少了「🗑️ 垃圾样本」前缀
            detail.append(" · 🗑️ 垃圾样本\n垃圾备注：").append(work.garbageRemark.isEmpty() ? "（未填写）" : work.garbageRemark);
        }
        TextView meta = text(detail.toString(), 12, false);
        meta.setTextColor(ThemePalette.getTextSecondary(MainActivity.this));
        LinearLayout.LayoutParams metaParams = new LinearLayout.LayoutParams(-1, -2);
        metaParams.setMargins(0, dp(3), 0, dp(5));
        card.addView(meta, metaParams);

        LinearLayout actionRow = new LinearLayout(this);
        actionRow.setOrientation(LinearLayout.HORIZONTAL);
        actionRow.setGravity(Gravity.CENTER_VERTICAL);

        Button restore = compactButton("恢复", true);
        restore.setContentDescription("恢复回已发送0次");
        restore.setOnClickListener(v -> confirmRestoreOnlineRecycleWork(work));
        actionRow.addView(restore, new LinearLayout.LayoutParams(-2, dp(36)));

        Button second = new Button(this);
        LinearLayout.LayoutParams secondParams = new LinearLayout.LayoutParams(-2, dp(36));
        secondParams.setMargins(dp(8), 0, 0, 0);
        if (work.garbage) {
            second.setText("备注");
            styleNeumorphicButton(second, STYLE_MUTED_GRAY);
            second.setContentDescription("填写垃圾备注");
            second.setOnClickListener(v -> promptRemarkOnlineRecycle(work));
        } else {
            second.setText("删除");
            styleNeumorphicButton(second, STYLE_DANGER_WHITE);
            second.setContentDescription("判定为垃圾并移入垃圾样本库");
            second.setOnClickListener(v -> confirmDeleteOnlineWork(work));
        }
        actionRow.addView(second, secondParams);

        // 「复制路径」紧跟在第二个按钮之后：回收站里的作品同样复制电脑成品库路径
        LinearLayout.LayoutParams copyParams = new LinearLayout.LayoutParams(-2, dp(36));
        copyParams.setMargins(dp(8), 0, 0, 0);
        actionRow.addView(copyPathButton(work.path, work.garbage ? "垃圾样本" : "电脑在线作品", work.id), copyParams);

        LinearLayout.LayoutParams actionParams = new LinearLayout.LayoutParams(-1, -2);
        actionParams.setMargins(0, dp(8), 0, dp(2));
        card.addView(actionRow, actionParams);
        return card;
    }

    private void confirmRestoreOnlineRecycleWork(OnlineWorkEntry work) {
        String tail = "garbage".equals(onlineRecycleTab)
                ? "，并撤销垃圾标记。" : "，使用次数归零。";
        new AlertDialog.Builder(this, ThemePalette.dialogThemeRes(this))
                .setTitle("恢复作品")
                .setMessage("将把该作品移回电脑端「已发送0次（抖音小红书可发）」" + tail
                        + "\n\n恢复后它会重新出现在在线相册里。")
                .setNegativeButton("取消", null)
                .setPositiveButton("恢复", (dialog, which) ->
                        onlineClient.restoreWork(work.id, new OnlineGalleryClient.Callback<OnlineGalleryClient.ActionResult>() {
                            @Override
                            public void onSuccess(OnlineGalleryClient.ActionResult result) {
                                if (!showingOnlineRecycle) return;
                                toast(result.ok
                                        ? "♻️ 已恢复：" + (result.message.isEmpty() ? "回到已发送0次" : result.message)
                                        : "恢复失败：" + result.message);
                                if (result.ok) {
                                    removeFromOnlineRecycle(work.id);
                                    loadOnlineRecycle(onlineRecycleTab, false);
                                }
                            }

                            @Override
                            public void onError(Exception error) {
                                toast("恢复失败：" + (error != null ? error.getMessage() : "网络异常"));
                            }
                        }))
                .show();
    }

    private void promptRemarkOnlineRecycle(OnlineWorkEntry work) {
        final EditText input = new EditText(
                new android.view.ContextThemeWrapper(this, ThemePalette.dialogThemeRes(this)));
        input.setTextColor(ThemePalette.getTextPrimary(this));
        input.setHintTextColor(ThemePalette.getTextMuted(this));
        input.setHint("例如：文案公文味重 / 图片 AI 味浓 / 选题不合适");
        input.setText(work.garbageRemark);
        input.setSingleLine(false);
        input.setMaxLines(3);
        FrameLayout holder = new FrameLayout(this);
        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.WRAP_CONTENT);
        int pad = dp(16);
        lp.setMargins(pad, pad, pad, 0);
        holder.addView(input, lp);

        AlertDialog protectedInputDialog = new AlertDialog.Builder(this, ThemePalette.dialogThemeRes(this))
                .setTitle("垃圾备注（写入作品元数据）")
                .setView(holder)
                .setNegativeButton("取消", null)
                .setPositiveButton("保存备注", (dialog, which) -> {
                    String remark = input.getText().toString().trim();
                    onlineClient.remarkGarbage(work.id, remark,
                            new OnlineGalleryClient.Callback<OnlineGalleryClient.ActionResult>() {
                                @Override
                                public void onSuccess(OnlineGalleryClient.ActionResult result) {
                                    toast(result.ok ? "✅ 已写入垃圾备注" : "写入失败：" + result.message);
                                    if (result.ok && showingOnlineRecycle) {
                                        loadOnlineRecycle(onlineRecycleTab, false);
                                    }
                                }

                                @Override
                                public void onError(Exception error) {
                                    toast("写入失败：" + (error != null ? error.getMessage() : "网络异常"));
                                }
                            });
                })
                .create();
            // 带输入框的弹窗：禁止点击背景关闭 —— 误触一次就把打好的字全丢了（BUG_LEDGER DSH-084）。
            protectedInputDialog.setCanceledOnTouchOutside(false);
            protectedInputDialog.show();
    }

    private void removeFromOnlineRecycle(String workId) {
        for (int i = 0; i < onlineRecycleWorks.size(); i++) {
            if (onlineRecycleWorks.get(i).id.equals(workId)) {
                onlineRecycleWorks.remove(i);
                break;
            }
        }
        renderOnlineRecycleCards();
    }

    /** DSH-188：筛选指纹 = 分类 + 多维筛选槽位 + 季节 + 流量 + 搜索词（顺序无关）。 */
    private String onlineFilterSignature() {
        return String.valueOf(selectedOnlineCategory) + "|"
                + currentOnlineFilterSlot().signature() + "|"
                + new java.util.TreeSet<>(selectedSeasons) + "|"
                + new java.util.TreeSet<>(selectedFlowTypes) + "|"
                + (searchQuery == null ? "" : searchQuery.trim().toLowerCase(Locale.ROOT));
    }

    private void applyOnlineCategoryFilter(String catKey) {
        if (!isOnlineMode || showingTrash || showingOnlineRecycle) return;
        updateFilterButtonStyle();
        updateActiveFilterChipsBar();
        final String filterSig = onlineFilterSignature();
        final boolean filterChanged = !filterSig.equals(lastOnlineFilterSignature);
        lastOnlineFilterSignature = filterSig;
        if (filterChanged) {
            onlinePageLimit = 30;
        }
        String query = searchQuery == null ? "" : searchQuery.trim().toLowerCase(Locale.ROOT);
        String[] tokens = query.isEmpty() ? new String[0] : query.split("\\s+");

        long nowMs = System.currentTimeMillis();
        CleanupSettings.Values cleanup = CleanupSettings.read(this);
        long moveAfterMs = cleanup.moveAfterMs();

        java.util.Set<String> trashedIds = OnlineWorkLifecycle.getTrashedIds(this, nowMs, moveAfterMs);
        OnlineFilterState.CategoryFilterState slot = currentOnlineFilterSlot();

        currentOnlineFilteredEntries.clear();
        int categoryTotal = 0;
        for (OnlineWorkEntry work : onlineWorks) {
            if (trashedIds.contains(work.id)) continue;
            if (!matchesOnlineCategory(work, catKey)) continue;
            categoryTotal++;
            if (!slot.matches(work)) continue;
            if (tokens.length > 0) {
                StringBuilder extra = new StringBuilder();
                extra.append(work.destination).append(' ').append(work.categoryRaw).append(' ')
                     .append(work.subCategory).append(' ').append(work.thirdCategory).append(' ')
                     .append(OnlineFilterState.resolveMonth(work)).append(' ');
                if (work.facets != null) {
                    for (List<String> fvals : work.facets.values()) {
                        for (String fv : fvals) extra.append(fv).append(' ');
                    }
                }
                if (!matchesSearchTokens(work.title, extra.toString(), tokens)) continue;
            }
            currentOnlineFilteredEntries.add(work);
        }
        final int keepScrollY = (contentScroll != null && !filterChanged) ? contentScroll.getScrollY() : 0;
        renderOnlineWorksCards(currentOnlineFilteredEntries, false, categoryTotal);
        if (contentScroll != null) {
            if (filterChanged) {
                contentScroll.scrollTo(0, 0);
            } else {
                // DSH-188：后台刷新不打断用户正在看的位置
                final int y = keepScrollY;
                contentScroll.post(() -> contentScroll.scrollTo(0, y));
            }
        }
    }

    public void switchToNextOnlineCategory() {
        if (onlineCategoryButtons.size() <= 1 || !isOnlineMode) return;
        List<String> keys = new ArrayList<>(onlineCategoryButtons.keySet());
        int currentIndex = keys.indexOf(selectedOnlineCategory);
        if (currentIndex < 0) currentIndex = 0;
        if (currentIndex + 1 >= keys.size()) return;
        selectOnlineCategory(keys.get(currentIndex + 1), true);
    }

    public void switchToPreviousOnlineCategory() {
        if (onlineCategoryButtons.size() <= 1 || !isOnlineMode) return;
        List<String> keys = new ArrayList<>(onlineCategoryButtons.keySet());
        int currentIndex = keys.indexOf(selectedOnlineCategory);
        if (currentIndex <= 0) return;
        selectOnlineCategory(keys.get(currentIndex - 1), true);
    }

    private void renderOnlineWorksCards(List<OnlineWorkEntry> entries, boolean animate) {
        renderOnlineWorksCards(entries, animate, entries != null ? entries.size() : 0);
    }

    private void renderOnlineWorksCards(List<OnlineWorkEntry> entries, boolean animate, int categoryTotal) {
        if (!isOnlineMode || showingTrash || showingOnlineRecycle) return;
        resetOnlineThumbScheduler();
        worksContainer.setLayoutTransition(null);   // 渲染期间一律禁用，完成后恢复真源
        worksContainer.removeAllViews();
        onlineCardThumbIndex.clear();   // DSH-194：旧卡片的缩略图索引一并作废
        onlineRenderGeneration++;   // 作废一切在途分帧链
        onlineAutoLoadingMore = false;
        lastRenderedOnlineCategoryTotal = categoryTotal;
        boolean hasFilter = activeOnlineFilterCount() > 0
                || (searchQuery != null && !searchQuery.trim().isEmpty());
        headingText.setText("");
        if (hasFilter && categoryTotal > 0) {
            scannedCountText.setText(entries.size() + "/" + categoryTotal);
            String hitLine = "● 命中 " + entries.size() + " / " + categoryTotal + " 套";
            android.text.SpannableString ssHit = new android.text.SpannableString(hitLine);
            ssHit.setSpan(new android.text.style.ForegroundColorSpan(ThemePalette.getBrandLightText(this)),
                    0, 1, android.text.Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
            statusText.setText(ssHit);
        } else {
            scannedCountText.setText(String.valueOf(entries.size()));
            if (!onlineWorks.isEmpty() && !onlineNeedsApproval) {
                String modeBanner = onlineClient.isRemoteCatalogActive()
                        ? "● 远程已连接" : "● 局域网已连接";
                android.text.SpannableString ssMode = new android.text.SpannableString(modeBanner);
                ssMode.setSpan(new android.text.style.ForegroundColorSpan(ThemePalette.getBrandLightText(this)),
                        0, 1, android.text.Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
                statusText.setText(ssMode);
            }
        }

        if (entries.isEmpty()) {
            LinearLayout emptyCard = new LinearLayout(this);
            emptyCard.setOrientation(LinearLayout.VERTICAL);
            emptyCard.setGravity(Gravity.CENTER);
            emptyCard.setPadding(dp(16), dp(26), dp(16), dp(26));
            emptyCard.setBackground(round(ThemePalette.getCardBg(MainActivity.this), 18));

            String emptyMsg;
            if (hasFilter) {
                emptyMsg = categoryTotal > 0
                        ? "当前筛选条件下暂无作品\n当前分类共有 " + categoryTotal + " 套作品，已启用筛选未命中"
                        : "当前筛选条件下暂无作品";
            } else {
                emptyMsg = "当前电脑分类暂无作品";
            }
            TextView empty = text(emptyMsg, 14, false);
            empty.setGravity(Gravity.CENTER);
            empty.setTextColor(ThemePalette.getTextMuted(MainActivity.this));
            emptyCard.addView(empty, new LinearLayout.LayoutParams(-1, -2));

            if (hasFilter) {
                Button clearFilterBtn = smallButton("清空筛选", true);
                clearFilterBtn.setOnClickListener(v -> {
                    currentOnlineFilterSlot().clearFilters();
                    selectedSeasons.clear();
                    selectedFlowTypes.clear();
                    searchQuery = "";
                    if (searchInput != null) searchInput.setText("");
                    getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                            .remove(PREF_ONLINE_FILTER_SEASONS)
                            .remove(PREF_ONLINE_FILTER_FLOWS)
                            .apply();
                    persistOnlineFilterMemory();
                    updateFilterButtonStyle();
                    applyOnlineCategoryFilter(selectedOnlineCategory);
                    toast("已清空筛选条件");
                });
                LinearLayout.LayoutParams cfLp = new LinearLayout.LayoutParams(-2, dp(38));
                cfLp.topMargin = dp(14);
                emptyCard.addView(clearFilterBtn, cfLp);
            }

            worksContainer.addView(emptyCard, new LinearLayout.LayoutParams(-1, -2));
            renderedOnlineCardCount = 0;
            worksContainer.setLayoutTransition(worksContainerTransition);
            return;
        }

        final int showCount = Math.min(entries.size(), onlinePageLimit);
        renderedOnlineCardCount = showCount;

        if (entries.size() > showCount || showCount > ONLINE_FIRST_SCREEN_COUNT) {
            // 按钮先就位（恒在尾部），分帧追加插到它前面
            if (entries.size() > showCount) addOnlineLoadMoreButton(showCount, entries.size());
        }

        if (showCount <= ONLINE_FIRST_SCREEN_COUNT) {
            // 小列表：一次性同步渲染（现状行为，首屏零等待）
            for (int i = 0; i < showCount; i++) {
                View card = onlineWorkCard(entries.get(i));
                indexOnlineCardThumbs(card);
                worksContainer.addView(card, worksContainer.getChildCount() - (entries.size() > showCount ? 1 : 0), margins(0, 0, 0, dp(10)));
            }
            worksContainer.setLayoutTransition(worksContainerTransition);
            return;
        }

        // DSH-194：大列表分帧渲染 —— 首屏 30 张同步出，其余每帧 12 张流式补齐。
        // 否则 183+ 张卡一次性 inflate 会把 UI 线程按死 ~1-2s（自动刷新/返回在线页都走这条路），
        // 表现为「切个分类/回来一下整个界面冻住」。
        for (int i = 0; i < ONLINE_FIRST_SCREEN_COUNT; i++) {
            View card = onlineWorkCard(entries.get(i));
            indexOnlineCardThumbs(card);
            worksContainer.addView(card, worksContainer.getChildCount() - (entries.size() > showCount ? 1 : 0), margins(0, 0, 0, dp(10)));
        }
        renderedOnlineCardCount = ONLINE_FIRST_SCREEN_COUNT;
        onlineAutoLoadingMore = true;   // 渲染链在跑期间，禁止 auto-load 叠加追加（双链竞态会交错出重复卡）
        final int gen = onlineRenderGeneration;
        final boolean hasBtn = entries.size() > showCount;
        final int[] next = { ONLINE_FIRST_SCREEN_COUNT };
        final Runnable[] step = new Runnable[1];
        step[0] = () -> {
            if (gen != onlineRenderGeneration) return;   // 新渲染已接管容器（含 transition 与锁），旧链静默退出
            int insertAt = worksContainer.getChildCount() - (hasBtn ? 1 : 0);
            int end = Math.min(showCount, next[0] + ONLINE_RENDER_CHUNK);
            for (int i = next[0]; i < end; i++) {
                View card = onlineWorkCard(entries.get(i));
                indexOnlineCardThumbs(card);
                worksContainer.addView(card, insertAt++, margins(0, 0, 0, dp(10)));
            }
            next[0] = end;
            renderedOnlineCardCount = end;
            if (end < showCount) {
                uiHandler.post(step[0]);
            } else {
                worksContainer.setLayoutTransition(worksContainerTransition);
                onlineAutoLoadingMore = false;
            }
        };
        uiHandler.post(step[0]);
    }

    /** DSH-194：构建「加载更多」按钮并追加到容器尾部 */
    private void addOnlineLoadMoreButton(int shown, int total) {
        Button loadMoreBtn = new Button(this);
        loadMoreBtn.setTag(TAG_ONLINE_LOAD_MORE);
        loadMoreBtn.setText(onlineLoadMoreLabel(shown, total));
        loadMoreBtn.setAllCaps(false);
        loadMoreBtn.setTextSize(13);
        loadMoreBtn.setTextColor(ThemePalette.getBrandLightText(MainActivity.this));
        loadMoreBtn.setBackground(roundWithStroke(ThemePalette.getCardBg(MainActivity.this), 14, ThemePalette.getBrandSoftStroke(MainActivity.this)));
        loadMoreBtn.setPadding(dp(16), dp(10), dp(16), dp(10));
        loadMoreBtn.setOnClickListener(v -> expandOnlinePageLimit("click"));
        LinearLayout.LayoutParams btnParams = new LinearLayout.LayoutParams(-1, dp(44));
        btnParams.setMargins(dp(12), dp(8), dp(12), dp(24));
        worksContainer.addView(loadMoreBtn, btnParams);
    }

    /** DSH-194：加载更多按钮文案（点击与自动加载共用） */
    private String onlineLoadMoreLabel(int shown, int total) {
        return "加载更多作品 (已显示 " + shown + " / " + total + " 套)";
    }

    /**
     * DSH-194：扩大在线列表页上限 —— 增量追加，不再全量重建。
     *
     * 旧实现每次「加载更多」都 removeAllViews() 再把 60/90/120… 张卡片从头渲染一遍
     * （O(n²) 视图构建，真机实测 6 页后掉帧 5.26%、Slow issue draw commands 77、
     * TOTAL PSS 冲到 372MB）。现在只把新增的那 30 张卡片追加到按钮前面：
     * 滚动位置天然不动、已渲染卡片的位图与视图全部保留。
     */
    private void expandOnlinePageLimit(String trigger) {
        if (!isOnlineMode || showingTrash || showingOnlineRecycle) return;
        if (onlineAutoLoadingMore) return;
        final List<OnlineWorkEntry> entries = currentOnlineFilteredEntries;
        if (entries == null || renderedOnlineCardCount >= entries.size()) return;
        onlineAutoLoadingMore = true;
        onlinePageLimit += 30;
        Log.d("MainActivity", "DSH-194 loadMore " + trigger + " -> limit=" + onlinePageLimit
                + " rendered=" + renderedOnlineCardCount + "/" + entries.size());

        final int from = renderedOnlineCardCount;
        final int to = Math.min(entries.size(), onlinePageLimit);
        if (to > from) {
            worksContainer.setLayoutTransition(null);   // 追加期间禁用，完成后恢复真源
            // 「加载更多」按钮恒在容器末尾，新卡片插到它前面
            int insertBase = worksContainer.getChildCount();
            View last = insertBase > 0 ? worksContainer.getChildAt(insertBase - 1) : null;
            boolean hasLoadMore = last != null && TAG_ONLINE_LOAD_MORE.equals(last.getTag());
            if (hasLoadMore) insertBase--;
            // 分帧追加：一次 inflate 30 张卡（约 300 个视图）会让滑动中顿 ~150ms，
            // 拆成每帧 6 张，把卡顿摊薄到帧预算内（真机实测 99 分位 32ms→正常范围）
            final int insertAt0 = insertBase;
            final int CHUNK = 6;
            final int[] next = { from };
            final int generation = onlineRenderGeneration;
            final Runnable[] step = new Runnable[1];
            step[0] = () -> {
                // 全量重建（筛选/刷新）已发生 → 这批基于旧列表的追加作废。
                // 锁与 LayoutTransition 的所有权已移交新渲染链（它自己复位/恢复），
                // 这里什么都不要碰 —— 碰了反而会清掉新链的锁，重新打开双链竞态。
                if (generation != onlineRenderGeneration) return;
                int insertAt = insertAt0 + (next[0] - from);
                int end = Math.min(to, next[0] + CHUNK);
                for (int i = next[0]; i < end; i++) {
                    View card = onlineWorkCard(entries.get(i));
                    indexOnlineCardThumbs(card);
                    worksContainer.addView(card, insertAt++, margins(0, 0, 0, dp(10)));
                }
                next[0] = end;
                renderedOnlineCardCount = end;
                if (end < to) {
                    uiHandler.post(step[0]);
                } else {
                    worksContainer.setLayoutTransition(worksContainerTransition);
                    finishOnlineLoadMore(entries);
                }
            };
            step[0].run();
        } else {
            finishOnlineLoadMore(entries);
        }
    }

    /** DSH-194：追加收尾 —— 更新「加载更多」按钮文案；已全部展开则摘掉按钮 */
    private void finishOnlineLoadMore(List<OnlineWorkEntry> entries) {
        View last = worksContainer.getChildCount() > 0
                ? worksContainer.getChildAt(worksContainer.getChildCount() - 1) : null;
        if (last != null && TAG_ONLINE_LOAD_MORE.equals(last.getTag())) {
            if (renderedOnlineCardCount >= entries.size()) {
                worksContainer.removeView(last);
            } else if (last instanceof Button) {
                ((Button) last).setText(onlineLoadMoreLabel(renderedOnlineCardCount, entries.size()));
            }
        }
        onlineAutoLoadingMore = false;
    }

    /** DSH-194：滚动接近底部时自动加载更多（距底 < 1.2 屏即触发），按钮仍作兜底 */
    private void maybeAutoLoadMoreOnline() {
        if (!isOnlineMode || showingTrash || showingOnlineRecycle) return;
        if (onlineAutoLoadingMore) return;
        if (renderedOnlineCardCount <= 0 || renderedOnlineCardCount >= currentOnlineFilteredEntries.size()) return;
        if (contentScroll == null || contentScroll.getChildCount() == 0) return;
        View content = contentScroll.getChildAt(0);
        int remaining = content.getHeight() - (contentScroll.getScrollY() + contentScroll.getHeight());
        if (remaining < contentScroll.getHeight() * 1.2f) {
            expandOnlinePageLimit("auto-scroll");
        }
    }

    /** DSH-194：建卡时一次性收集该卡所有「online:」缩略图 ImageView 进平铺索引 */
    private void indexOnlineCardThumbs(View card) {
        List<ImageView> thumbs = new ArrayList<>();
        collectOnlineThumbs(card, thumbs);
        if (!thumbs.isEmpty()) onlineCardThumbIndex.put(card, thumbs);
    }

    private void collectOnlineThumbs(View view, List<ImageView> out) {
        if (view instanceof ImageView) {
            Object tag = view.getTag();
            if (tag instanceof String && ((String) tag).startsWith("online:")) {
                out.add((ImageView) view);
            }
            return;
        }
        if (view instanceof ViewGroup) {
            ViewGroup group = (ViewGroup) view;
            for (int i = 0; i < group.getChildCount(); i++) {
                collectOnlineThumbs(group.getChildAt(i), out);
            }
        }
    }

    /** DSH-194：离屏缩略图回收的节流时间戳 */
    private long lastOnlineThumbRecycleMs = 0L;
    /** DSH-194：回收压力门 —— 在途位图低于该值时完全不释放（正常浏览零扰动） */
    private static final int ONLINE_THUMB_RELEASE_GATE = 700;
    /** DSH-194：回绑窗口（±2.5 屏）与释放窗口（±4 屏）拉开迟滞，防边界抖动 */
    private static final float ONLINE_REBIND_SCREENS = 2.5f;
    private static final float ONLINE_RELEASE_SCREENS = 4.0f;

    /**
     * DSH-194：离屏缩略图「手动回收」。
     *
     * 在线列表是 ScrollView + 全量 inflate（无 RecyclerView 回收机制），
     * 全部 183+ 张卡展开后约 1500 个 ImageView 各自持有位图，真机实测
     * TOTAL PSS 冲到 692MB / Graphics 222MB —— 低内存机直接被系统杀。
     * 设计要点（全部真机实测调出来的）：
     * 1. 压力门：在途位图 < 700 张时一律不释放 —— 正常浏览（30~90 卡）零扰动；
     * 2. 迟滞窗口：回绑 ±2.5 屏、释放 ±4 屏 —— 边界卡片不会因来回滑反复摘戴；
     * 3. 回绑先查 LruCache，命中即 0ms 秒回，不占调度队列；
     * 4. 不 recycle() 位图 —— 同一实例可能还在 LruCache/其他视图里；
     * 5. 遍历走 onlineCardThumbIndex 平铺索引，滚动期零递归爬树。
     */
    private void maybeRecycleOffscreenOnlineThumbs() {
        if (!isOnlineMode || showingTrash || showingOnlineRecycle) return;
        if (contentScroll == null || worksContainer == null) return;
        long now = SystemClock.uptimeMillis();
        if (now - lastOnlineThumbRecycleMs < 250L) return;   // 滚动中每 250ms 扫一次足够
        lastOnlineThumbRecycleMs = now;
        int screenH = contentScroll.getHeight();
        if (screenH <= 0) return;
        int scrollY = contentScroll.getScrollY();
        int rebindTop = scrollY - (int) (screenH * ONLINE_REBIND_SCREENS);
        int rebindBottom = scrollY + (int) (screenH * (ONLINE_REBIND_SCREENS + 1));
        int releaseTop = scrollY - (int) (screenH * ONLINE_RELEASE_SCREENS);
        int releaseBottom = scrollY + (int) (screenH * (ONLINE_RELEASE_SCREENS + 1));
        int retained = 0, released = 0, rebinded = 0;
        // 第一遍：数在途位图 + 回绑近窗（回绑永远做，防灰块滞留）
        for (int i = 0; i < worksContainer.getChildCount(); i++) {
            View card = worksContainer.getChildAt(i);
            List<ImageView> thumbs = onlineCardThumbIndex.get(card);
            if (thumbs == null) continue;
            boolean inRebindWindow = card.getBottom() >= rebindTop && card.getTop() <= rebindBottom;
            for (ImageView iv : thumbs) {
                if (iv.getDrawable() != null) {
                    retained++;
                    continue;
                }
                if (!inRebindWindow) continue;
                Object tag = iv.getTag();
                if (!(tag instanceof String)) continue;
                final String cacheKey = (String) tag;
                // 先查内存 LruCache：命中即秒回，不占调度队列
                Bitmap hit = THUMBNAIL_CACHE.get(cacheKey);
                if (hit != null && !hit.isRecycled()) {
                    iv.setImageBitmap(hit);
                    rebinded++;
                    continue;
                }
                String rest = cacheKey.substring("online:".length());
                int sep = rest.indexOf(':');
                if (sep <= 0) continue;
                final String workId = rest.substring(0, sep);
                final String fileName = rest.substring(sep + 1);
                final ImageView thumbView = iv;
                rebinded++;
                scheduleOnlineThumb(() -> onlineClient.loadThumbnail(workId, fileName, new OnlineGalleryClient.Callback<Bitmap>() {
                    @Override
                    public void onSuccess(Bitmap result) {
                        if (result != null && !result.isRecycled()) {
                            THUMBNAIL_CACHE.put(cacheKey, result);
                            if (cacheKey.equals(thumbView.getTag())) {
                                thumbView.setImageBitmap(result);
                            }
                        }
                    }
                    @Override public void onError(Exception error) {}
                }));
            }
        }
        // 第二遍：超过压力门才释放远窗（迟滞带 ±2.5~±4 屏内的卡片保持不动）
        if (retained > ONLINE_THUMB_RELEASE_GATE) {
            for (int i = 0; i < worksContainer.getChildCount(); i++) {
                View card = worksContainer.getChildAt(i);
                List<ImageView> thumbs = onlineCardThumbIndex.get(card);
                if (thumbs == null) continue;
                if (card.getBottom() < releaseTop || card.getTop() > releaseBottom) {
                    for (ImageView iv : thumbs) {
                        if (iv.getDrawable() != null) {
                            iv.setImageDrawable(null);
                            released++;
                        }
                    }
                }
            }
        }
        if (released > 0 || rebinded > 0) {
            Log.d("MainActivity", "DSH-194 recycle thumbs: retained=" + retained + " released=" + released + " rebind=" + rebinded);
        }
        prefetchUpcomingOnlineThumbs(scrollY, screenH);
    }

    /** P21：按当前视口往下预取约 2 屏缩略图，避免翻页白块。 */
    private void prefetchUpcomingOnlineThumbs(int scrollY, int screenH) {
        if (onlineClient == null || worksContainer == null || screenH <= 0) return;
        int lookaheadTop = scrollY;
        int lookaheadBottom = scrollY + screenH * 3;
        List<String> keys = new ArrayList<>();
        for (int i = 0; i < worksContainer.getChildCount() && keys.size() < 24; i++) {
            View card = worksContainer.getChildAt(i);
            if (card.getBottom() < lookaheadTop || card.getTop() > lookaheadBottom) continue;
            List<ImageView> thumbs = onlineCardThumbIndex.get(card);
            if (thumbs == null) continue;
            for (ImageView iv : thumbs) {
                if (iv.getDrawable() != null) continue;
                Object tag = iv.getTag();
                if (!(tag instanceof String)) continue;
                String s = (String) tag;
                if (!s.startsWith("online:")) continue;
                String rest = s.substring("online:".length());
                int sep = rest.indexOf(':');
                if (sep <= 0) continue;
                keys.add(rest.substring(0, sep) + "::" + rest.substring(sep + 1));
                if (keys.size() >= 24) break;
            }
        }
        if (!keys.isEmpty()) {
            onlineClient.prefetchThumbnails(keys);
        }
    }

    private View onlineWorkCard(OnlineWorkEntry work) {
        LinearLayout card = card();
        card.setTag("online:" + work.id);
        card.setOrientation(LinearLayout.VERTICAL);

        final boolean isUsed = work.used || work.useCount > 0;
        if (isUsed) {
            card.setBackground(roundWithStroke(
                    ThemePalette.getCardUsedBg(this), 16, ThemePalette.getCardUsedStroke(this)));
            card.setElevation(0);
        }

        LinearLayout badgeRow = new LinearLayout(this);
        badgeRow.setOrientation(LinearLayout.HORIZONTAL);
        badgeRow.setGravity(Gravity.CENTER_VERTICAL);
        boolean hasBadge = false;

        // Destination badge
        if (work.destination != null && !work.destination.isEmpty() && !"其他".equals(work.destination)) {
            TextView destBadge = text(work.destination, 11, true);
            destBadge.setTextColor(ThemePalette.getBrandLightText(MainActivity.this));
            destBadge.setBackground(isUsed
                    ? roundWithStroke(ThemePalette.getBrandLightBg(MainActivity.this), 8, ThemePalette.getBrandSoftStroke(MainActivity.this))
                    : round(ThemePalette.getBrandLightBg(MainActivity.this), 8));
            destBadge.setPadding(dp(6), dp(2), dp(6), dp(2));
            LinearLayout.LayoutParams destParams = new LinearLayout.LayoutParams(-2, -2);
            destParams.setMargins(0, 0, dp(6), 0);
            badgeRow.addView(destBadge, destParams);
            hasBadge = true;
        }

        // Usage protection status badge; online share has no automatic expiration.
        if (isUsed) {
            String statusText = "📌 已置顶 · 已用 " + Math.max(1, work.useCount) + " 次";
            TextView useBadge = text(statusText, 11, true);
            useBadge.setTextColor(ThemePalette.getBrandLightText(MainActivity.this));
            useBadge.setBackground(roundWithStroke(
                    ThemePalette.getBrandLightBg(MainActivity.this), 8, ThemePalette.getBrandSoftStroke(MainActivity.this)));
            useBadge.setPadding(dp(6), dp(2), dp(6), dp(2));
            LinearLayout.LayoutParams useBadgeParams = new LinearLayout.LayoutParams(-2, -2);
            useBadgeParams.setMargins(0, 0, dp(6), 0);
            badgeRow.addView(useBadge, useBadgeParams);
            hasBadge = true;
        }

        if (hasBadge) {
            card.addView(badgeRow, margins(0, 0, 0, dp(4)));
        }

        String displayTitle = formatDisplayTitle(work.title);
        if (isUsed) {
            displayTitle = "📌 " + displayTitle;
        }
        TextView name = text(displayTitle, 15, true);
        name.setMaxLines(2);
        name.setEllipsize(android.text.TextUtils.TruncateAt.END);
        card.addView(name, margins(0, 0, 0, dp(2)));

        if (work.images != null && !work.images.isEmpty()) {
            if ("compare".equals(currentViewMode)) {
                card.addView(onlineComparePreviewStrip(work), margins(0, dp(4), 0, dp(2)));
            } else if ("list".equals(currentViewMode)) {
                card.addView(onlineListPreviewStrip(work), margins(0, dp(4), 0, dp(2)));
            } else {
                card.addView(onlinePreviewStrip(work), margins(0, dp(4), 0, dp(2)));
            }
        }

        StringBuilder detail = new StringBuilder();
        // Source and production date are shown from the explicit label projection only.
        String countText = (work.imageCountText != null && !work.imageCountText.trim().isEmpty())
                ? work.imageCountText.trim()
                : (Math.max(0, work.imageCount) + "图");
        detail.append(countText);

        if ("compare".equals(currentViewMode)) {
            if (work.videoFilename != null && !work.videoFilename.isEmpty()) {
                int coverCount = work.images != null ? work.images.size() : 0;
                detail.append(" · 视频 · ").append(coverCount).append(" 张封面");
            } else if (work.similarityTag != null && !work.similarityTag.isEmpty()) {
                detail.append(" · ").append(work.similarityTag.replace("🛡️", "").replace("🆚", "").trim());
            } else if (work.maxSimilarity > 0) {
                detail.append(" · 原图相似度 ").append((int) Math.round(work.maxSimilarity * 100)).append("%");
            } else if (work.hasSourceCompare) {
                detail.append(" · 支持原图对比");
            }
        }
        if (work.useCount > 0 && work.dispatchedTo != null && !work.dispatchedTo.isEmpty()) {
            String compact = formatCompactDispatchedRecords(work.dispatchedTo);
            if (!compact.isEmpty()) {
                detail.append("\n记录：").append(compact);
            }
        }
        TextView meta = text(detail.toString(), 12, false);
        meta.setTextColor(ThemePalette.getTextSecondary(MainActivity.this));
        LinearLayout.LayoutParams metaParams = new LinearLayout.LayoutParams(-1, -2);
        metaParams.setMargins(0, dp(3), 0, dp(5));
        card.addView(meta, metaParams);
        card.addView(albumLabelRow(work.workLabels, work.imageCount));

        FlowLayout platformRow = new FlowLayout(this);
        platformRow.setClipChildren(false);
        platformRow.setClipToPadding(false);
        // 【2026-09-23】同本地作品卡：按钮顺序 = 解析结果原始顺序（文案块先后顺序），
        // 不摘项、不 rank；高度 WRAP_CONTENT，单行靠 minHeight 兜 36dp，多行自动长高。
        platformRow.setCenterRows(true);
        platformRow.setHorizontalSpacing(dp(4));
        platformRow.setVerticalSpacing(dp(4));

        List<PlatformCopyParser.AvailableItem> rawPlatforms = PlatformCopyParser.parseAvailablePlatforms(work.copyText);
        List<PlatformCopyParser.AvailableItem> platforms = enrichPlatformSuite(rawPlatforms, work.copyText, work.title);
        // 【文案缺失守卫】剔除 <<<...>>> 标记后实质字数不足 = 空壳作品：
        // 不渲染任何可点击文案按钮（防止合成兜底冒充真实文案），置灰标红提示。
        boolean copyMissing = isCopySubstanceMissing(work.copyText);
        if (copyMissing) {
            Button missing = new Button(this);
            missing.setText("⚠️ 文案缺失（空壳作品，不可分发）");
            missing.setEnabled(false);
            missing.setAlpha(0.55f);
            missing.setTextSize(12);
            styleNeumorphicButton(missing, STYLE_MUTED_GRAY);
            missing.setTextColor(ThemePalette.getDangerColor(MainActivity.this));
            missing.setContentDescription("该在线作品文案缺失，已禁止分发");
            platformRow.addView(missing, new ViewGroup.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        }
        for (PlatformCopyParser.AvailableItem item : (copyMissing
                ? new ArrayList<PlatformCopyParser.AvailableItem>() : platforms)) {
            String extracted = (item.copyText != null && !item.copyText.isEmpty())
                    ? item.copyText : PlatformCopyParser.extractPlatformCopy(work.copyText, item.platform);

            // DSH-130-B, DSH-137 & DSH-142: 判定该版本按钮是否已被使用或分发（多重来源：本地持久化缓存、dispatchedVersions、dispatchedTo，支持跨端别名模糊匹配）
            java.util.Set<String> localDispatched = getLocalDispatchedVersions(work.id);
            boolean isVersionDispatched = PlatformCopyParser.isPlatformOrVersionDispatched(
                    item.buttonLabel,
                    item.platform != null ? item.platform.code : null,
                    localDispatched,
                    work.dispatchedVersions,
                    work.dispatchedTo
            );
            Button btn = albumCopyButton(item, isVersionDispatched);
            btn.setOnClickListener(v -> handleOnlineWorkUse(work, item.platform.code, item.buttonLabel, extracted));
            btn.setOnLongClickListener(v -> {
                showCopyPreviewDialog(work.id, work.title, item.buttonLabel, extracted,
                        updatedText -> handleOnlineWorkUse(work, item.platform.code, item.buttonLabel, updatedText));
                return true;
            });
            platformRow.addView(btn, new ViewGroup.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        }

        // DSH-108：参考 iOS 底部三按钮布局 = 重置 → 复制路径 → 删除
        // 三按钮从 platformRow 拆出，单独一行横排在平台按钮下方。
        // 重置按钮 DSH-108 同步去掉 useCount>0 守卫（与 DSH-105 iOS 对齐），常驻可见。
        Button reset = new Button(this);
        styleAlbumAction(reset, "重置状态", false);
        reset.setContentDescription("重置电脑在线作品使用记录");
        reset.setOnClickListener(v -> confirmResetOnlineWork(work.id));

        Button delete = new Button(this);
        styleAlbumAction(delete, "删除", true);
        delete.setContentDescription("删除电脑在线作品");
        delete.setOnClickListener(v -> confirmDeleteOnlineWork(work));

        LinearLayout bottomActionRow = new LinearLayout(this);
        bottomActionRow.setOrientation(LinearLayout.HORIZONTAL);
        bottomActionRow.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout.LayoutParams bottomParams = new LinearLayout.LayoutParams(-1, -2);
        bottomParams.setMargins(0, dp(4), 0, dp(2));
        Button copyPath = copyPathButton(work.path, "电脑在线作品", work.id);
        styleAlbumAction(copyPath, "复制路径", false);
        LinearLayout.LayoutParams resetParams = new LinearLayout.LayoutParams(0, dp(48), 1f);
        resetParams.setMargins(0, 0, dp(4), 0);
        LinearLayout.LayoutParams copyPathParams = new LinearLayout.LayoutParams(0, dp(48), 1f);
        copyPathParams.setMargins(dp(4), 0, dp(4), 0);
        LinearLayout.LayoutParams deleteParams = new LinearLayout.LayoutParams(0, dp(48), 1f);
        deleteParams.setMargins(dp(4), 0, 0, 0);
        bottomActionRow.addView(reset, resetParams);
        bottomActionRow.addView(copyPath, copyPathParams);
        bottomActionRow.addView(delete, deleteParams);

        LinearLayout.LayoutParams platformRowParams = new LinearLayout.LayoutParams(-1, -2);
        platformRowParams.setMargins(0, dp(8), 0, dp(2));
        card.addView(platformRow, platformRowParams);
        card.addView(bottomActionRow, bottomParams);

        return card;
    }

    private List<PlatformCopyParser.AvailableItem> enrichPlatformSuite(
            List<PlatformCopyParser.AvailableItem> rawPlatforms, String rawText, String title) {
        // 【2026-09-28 用户铁律对齐】
        // 手机端文案按钮必须 100% 忠实于物理文件夹里文案.txt 实际识别到的版本块！
        // 严禁凭空合成兜底按钮（如将种草文案冒充大纲方案版、剥除规避营销版话题标签等）。
        // 直接采纳 parseAvailablePlatforms 的真实解析结果，保证每个按钮对应的文案与话题 100% 保真。
        if (rawPlatforms != null && !rawPlatforms.isEmpty()) {
            return new ArrayList<>(rawPlatforms);
        }
        return Collections.emptyList();
    }

    /** 剔除 <<<...>>> 协议标记、空白与盲文空格（U+2800）后的文案实质内容。 */
    private static String copySubstance(String text) {
        if (text == null) return "";
        // 【2026-09-21 DSH-088】正则与 iOS `PlatformCopyParser.copySubstance` **逐字一致**：
        // 用 `<<+[^<>]*>>+` 连畸形标记（如只有两个 `>` 的 `<<<DOUYIN_END>>`）一起剥掉。
        // 取证：全库 642 份 `文案.txt` 新旧正则各算一次实质字数，跨过 30 字判线的 = 0 份。
        String s = text.replaceAll("<<+[^<>]*>>+", "");
        return s.replaceAll("[\\s\\u2800]", "");
    }

    /** 空壳作品判定：文案实质字数不足 30 字视为缺失，禁止合成兜底冒充真实文案。 */
    private static boolean isCopySubstanceMissing(String copyText) {
        return copySubstance(copyText).length() < 30;
    }

    private void confirmResetOnlineWork(String workId) {
        new AlertDialog.Builder(this, ThemePalette.dialogThemeRes(this))
                .setTitle("重置使用状态")
                .setMessage("是否重置该电脑在线作品为待首发状态？")
                .setNegativeButton("取消", null)
                .setPositiveButton("重置", (dialog, which) -> {
                    onlineClient.resetWork(workId, new OnlineGalleryClient.Callback<OnlineGalleryClient.ActionResult>() {
                        @Override
                        public void onSuccess(OnlineGalleryClient.ActionResult res) {
                            if (res != null && res.ok) {
                                clearLocalDispatchedVersions(workId);
                                clearPendingUseSync(workId);
                                OnlineWorkLifecycle.deletePermanently(MainActivity.this, workId);
                                if (workId.contains("__link_")) {
                                    OnlineWorkLifecycle.deletePermanently(MainActivity.this, workId.split("__link_")[0]);
                                }
                                toast(res.message.isEmpty() ? "已重置为待首发状态" : res.message);
                                for (int i = 0; i < onlineWorks.size(); i++) {
                                    OnlineWorkEntry old = onlineWorks.get(i);
                                    if (old.id.equals(workId) || (workId.contains("__link_") && old.id.equals(workId.split("__link_")[0]))) {
                                        OnlineWorkEntry updated = new OnlineWorkEntry(
                                                old.id, old.title, old.destination, "已发送0次",
                                                0, old.maxUses, false, old.maxUses > 0 ? old.maxUses : 10, "",
                                                old.images, old.imageCount, old.copyText, old.hasCopyText,
                                                new ArrayList<>(), System.currentTimeMillis(), old.garbage, old.garbageRemark,
                                                old.path, 0L, 0L, 0L, "", Collections.emptyList(),
                                                old.season, old.flowType, old.tags, old.sourceImages, old.sourceNames,
                                                old.hasSourceCompare, old.maxSimilarity, old.similarityTag,
                                                old.pipelineBadge, old.formattedDate, old.imageCountText
                                        );
                                        updated.videoFilename = old.videoFilename;
                                        updated.livePhotos = old.livePhotos;
                                        updated.workLabels = old.workLabels;
                                        onlineWorks.set(i, updated);
                                        break;
                                    }
                                }
                                applyOnlineCategoryFilter(selectedOnlineCategory);
                            } else {
                                String err = (res != null && !res.message.isEmpty()) ? res.message : "重置失败";
                                toast(err);
                            }
                        }

                        @Override
                        public void onError(Exception error) {
                            toast("重置失败: " + error.getMessage());
                        }
                    });
                })
                .show();
    }

    private void confirmDeleteOnlineWork(OnlineWorkEntry work) {
        String msg = "手机端：移入回收站（右上角垃圾箱可随时恢复）\n\n电脑端：用过的作品移入「_已发送」，从没用过的才移入垃圾样本库并标记垃圾\n\n选择「备注并删除」可先填写垃圾原因备注。";

        new AlertDialog.Builder(this, ThemePalette.dialogThemeRes(this))
                .setTitle("删除未发送作品")
                .setMessage(msg)
                .setNegativeButton("取消", null)
                .setNeutralButton("备注并删除", (dialog, which) -> promptRemarkThenDeleteOnlineWork(work))
                .setPositiveButton("删除", (dialog, which) -> doDeleteOnlineWork(work, ""))
                .show();
    }

    private void promptRemarkThenDeleteOnlineWork(OnlineWorkEntry work) {
        final android.widget.EditText input = new android.widget.EditText(
                new android.view.ContextThemeWrapper(this, ThemePalette.dialogThemeRes(this)));
        input.setTextColor(ThemePalette.getTextPrimary(this));
        input.setHintTextColor(ThemePalette.getTextMuted(this));
        input.setHint("例如：文案公文味重 / 图片 AI 味浓 / 选题不合适");
        input.setSingleLine(false);
        input.setMaxLines(3);
        android.widget.FrameLayout holder = new android.widget.FrameLayout(this);
        android.widget.FrameLayout.LayoutParams lp = new android.widget.FrameLayout.LayoutParams(
                android.widget.FrameLayout.LayoutParams.MATCH_PARENT,
                android.widget.FrameLayout.LayoutParams.WRAP_CONTENT);
        int pad = (int) (16 * getResources().getDisplayMetrics().density);
        lp.setMargins(pad, pad, pad, 0);
        holder.addView(input, lp);

        AlertDialog protectedInputDialog = new AlertDialog.Builder(this, ThemePalette.dialogThemeRes(this))
                .setTitle("垃圾备注（随作品写入元数据）")
                .setView(holder)
                .setNegativeButton("取消", null)
                .setPositiveButton("确认删除", (dialog, which) -> doDeleteOnlineWork(work, input.getText().toString()))
                .create();
            // 带输入框的弹窗：禁止点击背景关闭 —— 误触一次就把打好的字全丢了（BUG_LEDGER DSH-084）。
            protectedInputDialog.setCanceledOnTouchOutside(false);
            protectedInputDialog.show();
    }

    private void doDeleteOnlineWork(OnlineWorkEntry work, String remark) {
        // 1. 立即记入手机本地回收站
        OnlineWorkLifecycle.moveToTrash(this, work, System.currentTimeMillis());

        // 2. 异步通知电脑端按「用过 / 没用过」规则归档；结果通过回调反馈
        onlineClient.deleteWork(work.id, remark, new OnlineGalleryClient.Callback<OnlineGalleryClient.DeleteResult>() {
            @Override
            public void onSuccess(OnlineGalleryClient.DeleteResult result) {
                if (result == null || !result.ok) {
                    String detail = result == null || result.message.isEmpty() ? "电脑端未能完成归档" : result.message;
                    toast("手机回收站已完成；电脑端同步失败：" + detail);
                    return;
                }
                String detail = result != null && result.message != null && !result.message.isEmpty()
                        ? result.message
                        : "已按「用过 / 没用过」规则完成物理归档";
                toast("✔ 电脑端：" + detail);
            }

            @Override
            public void onError(Exception error) {
                // 手机端回收站照常生效；明确告知电脑端没有确认归档及原因
                String errDetail = (error != null && error.getMessage() != null && !error.getMessage().trim().isEmpty())
                        ? error.getMessage().trim()
                        : "";
                if (errDetail.contains("只读") || errDetail.contains("批准") || errDetail.contains("禁止") || errDetail.contains("已获电脑")) {
                    toast("手机回收站已完成；电脑端未归档：" + errDetail + "，请从回收站恢复");
                } else {
                    toast("手机回收站已完成；电脑端未确认归档，请从回收站恢复后重试");
                }
            }
        });

        toast(remark == null || remark.trim().isEmpty()
                ? "🗑️ 已移到手机回收站（可恢复）；电脑端归档同步中"
                : "🗑️ 已备注并移到手机回收站（可恢复）；电脑端归档同步中");

        for (int i = 0; i < onlineWorks.size(); i++) {
            if (onlineWorks.get(i).id.equals(work.id)) {
                onlineWorks.remove(i);
                break;
            }
        }
        for (int i = 0; i < currentOnlineFilteredEntries.size(); i++) {
            if (currentOnlineFilteredEntries.get(i).id.equals(work.id)) {
                currentOnlineFilteredEntries.remove(i);
                break;
            }
        }

        java.io.File localDl = new java.io.File(getFilesDir(), "work-library/online/" + work.id);
        if (localDl.exists() && localDl.isDirectory()) {
            java.io.File[] sub = localDl.listFiles();
            if (sub != null) for (java.io.File sf : sub) sf.delete();
            localDl.delete();
        }

        updateOnlineCategoryCounts(lastCategoriesResult, onlineWorks);
        applyOnlineCategoryFilter(selectedOnlineCategory);
    }


    private View onlineTrashCard(OnlineWorkLifecycle.Item item) {
        LinearLayout card = card();
        card.setTag("trash_online:" + item.id);
        card.setOrientation(LinearLayout.VERTICAL);

        LinearLayout titleRow = new LinearLayout(this);
        titleRow.setOrientation(LinearLayout.HORIZONTAL);
        titleRow.setGravity(Gravity.CENTER_VERTICAL);

        TextView originBadge = text("💻 在线作品", 11, true);
        originBadge.setTextColor(ThemePalette.getInfoBadgeText(MainActivity.this));
        originBadge.setBackground(round(ThemePalette.getInfoBadgeBg(MainActivity.this), 8));
        originBadge.setPadding(dp(6), dp(2), dp(6), dp(2));
        LinearLayout.LayoutParams originParams = new LinearLayout.LayoutParams(-2, -2);
        originParams.setMargins(0, 0, dp(6), 0);
        titleRow.addView(originBadge, originParams);

        if (item.destination != null && !item.destination.isEmpty() && !"其他".equals(item.destination)) {
            TextView destBadge = text(item.destination, 11, true);
            destBadge.setTextColor(ThemePalette.getBrandLightText(MainActivity.this));
            destBadge.setBackground(round(ThemePalette.getBrandLightBg(MainActivity.this), 8));
            destBadge.setPadding(dp(6), dp(2), dp(6), dp(2));
            LinearLayout.LayoutParams destParams = new LinearLayout.LayoutParams(-2, -2);
            destParams.setMargins(0, 0, dp(6), 0);
            titleRow.addView(destBadge, destParams);
        }

        String displayTitle = formatDisplayTitle(item.title);
        TextView name = text(displayTitle, 14, true);
        name.setMaxLines(1);
        name.setEllipsize(TextUtils.TruncateAt.END);
        titleRow.addView(name, new LinearLayout.LayoutParams(0, -2, 1));
        card.addView(titleRow);

        if (item.images != null && !item.images.isEmpty()) {
            card.addView(onlineImagesPreviewStrip(item.id, item.title, item.images), margins(0, dp(4), 0, dp(2)));
        }

        String timeStr = "";
        if (item.trashedAtMs > 0) {
            java.text.SimpleDateFormat sdf = new java.text.SimpleDateFormat("MM-dd HH:mm", Locale.getDefault());
            timeStr = " · 移入时间 " + sdf.format(new java.util.Date(item.trashedAtMs));
        }
        TextView meta = text(item.images.size() + " 张图片" + timeStr + " · 遵循手机端设置保留", 12, false);
        meta.setTextColor(ThemePalette.getTextSecondary(MainActivity.this));
        LinearLayout.LayoutParams metaParams = new LinearLayout.LayoutParams(-1, -2);
        metaParams.setMargins(0, dp(3), 0, dp(8));
        card.addView(meta, metaParams);

        LinearLayout btnRow = new LinearLayout(this);
        btnRow.setOrientation(LinearLayout.HORIZONTAL);
        btnRow.setGravity(Gravity.CENTER_VERTICAL);

        Button restoreBtn = smallButton("恢复", false);
        restoreBtn.setOnClickListener(v -> {
            restoreBtn.setEnabled(false);
            toast("正在从电脑回收站恢复…");
            onlineClient.restoreWork(item.id, new OnlineGalleryClient.Callback<OnlineGalleryClient.ActionResult>() {
                @Override
                public void onSuccess(OnlineGalleryClient.ActionResult res) {
                    restoreBtn.setEnabled(true);
                    if (res != null && res.ok) {
                        OnlineWorkLifecycle.restoreFromTrash(MainActivity.this, item.id);
                        toast("已恢复到电脑在线相册");
                        refreshWorks();
                        if (isOnlineMode) refreshOnlineWorks(true);
                    } else {
                        String msg = res != null && !res.message.isEmpty() ? res.message : "电脑端恢复失败";
                        toast(msg);
                    }
                }
                @Override
                public void onError(Exception error) {
                    restoreBtn.setEnabled(true);
                    toast("恢复失败（请确认电脑在线并有读写权限）：" + OnlineGalleryClient.userFacingErrorMessage(error));
                }
            });
        });
        btnRow.addView(restoreBtn, new LinearLayout.LayoutParams(0, dp(40), 1));

        Button delBtn = smallButton("彻底删除", true);
        delBtn.setTextColor(ThemePalette.getDangerColor(MainActivity.this));
        delBtn.setBackground(roundWithStroke(ThemePalette.getCardBg(MainActivity.this), 12, ThemePalette.getDangerSoftStroke(MainActivity.this)));
        LinearLayout.LayoutParams delParams = new LinearLayout.LayoutParams(0, dp(40), 1);
        delParams.setMargins(dp(10), 0, 0, 0);
        delBtn.setLayoutParams(delParams);
        delBtn.setOnClickListener(v -> {
            new AlertDialog.Builder(this, ThemePalette.dialogThemeRes(this))
                    .setTitle("彻底删除")
                    .setMessage("彻底删除后无法恢复，确定删除？")
                    .setNegativeButton("取消", null)
                    .setPositiveButton("彻底删除", (dialog, which) -> {
                        OnlineWorkLifecycle.deletePermanently(this, item.id);
                        toast("已彻底删除");
                        refreshWorks();
                    })
                    .show();
        });
        btnRow.addView(delBtn);

        card.addView(btnRow, margins(0, dp(4), 0, dp(2)));
        return card;
    }

    private View onlinePreviewStrip(OnlineWorkEntry work) {
        return onlineImagesPreviewStrip(work.id, work.title, work.images);
    }

    private View onlineImagesPreviewStrip(String workId, String workTitle, List<String> images) {
        HorizontalScrollView scroll = new HorizontalScrollView(this);
        scroll.setTag("image_swipe_zone");
        scroll.setHorizontalScrollBarEnabled(false);
        scroll.setFillViewport(false);
        scroll.setClipChildren(true);
        scroll.setClipToPadding(true);

        LinearLayout strip = new LinearLayout(this);
        strip.setOrientation(LinearLayout.HORIZONTAL);
        strip.setGravity(Gravity.CENTER_VERTICAL);
        strip.setPadding(0, 0, dp(2), 0);

        int thumbW = dp(84);
        int thumbH = dp(112);

        for (int i = 0; i < images.size(); i++) {
            String imageName = images.get(i);
            ImageView thumbView = new ImageView(this);
            thumbView.setScaleType(ImageView.ScaleType.CENTER_CROP);
            thumbView.setBackground(round(ThemePalette.getPillBg(MainActivity.this), 8));
            thumbView.setClipToOutline(true);

            LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(thumbW, thumbH);
            params.setMargins(0, 0, dp(6), 0);

            String cacheKey = "online:" + workId + ":" + imageName;
            // DSH-194：tag 无条件带上 cacheKey —— 离屏回收（releaseOnlineCardThumbs）靠它识别
            thumbView.setTag(cacheKey);
            Bitmap cached = THUMBNAIL_CACHE.get(cacheKey);
            if (cached != null && !cached.isRecycled()) {
                thumbView.setImageBitmap(cached);
            } else {
                final String finalCacheKey = cacheKey;
                scheduleOnlineThumb(() -> onlineClient.loadThumbnail(workId, imageName, new OnlineGalleryClient.Callback<Bitmap>() {
                    @Override
                    public void onSuccess(Bitmap result) {
                        if (result != null && !result.isRecycled()) {
                            THUMBNAIL_CACHE.put(finalCacheKey, result);
                            if (finalCacheKey.equals(thumbView.getTag())) {
                                thumbView.setImageBitmap(result);
                            }
                        }
                    }

                    @Override
                    public void onError(Exception error) {}
                }));
            }

            final int imgIndex = i;
            final ImageView finalThumb = thumbView;
            thumbView.setOnClickListener(v -> {
                Bitmap currentBm = null;
                if (finalThumb.getDrawable() instanceof BitmapDrawable) {
                    currentBm = ((BitmapDrawable) finalThumb.getDrawable()).getBitmap();
                }
                showOnlineImageDialog(workId, workTitle, images, imgIndex, currentBm);
            });
            strip.addView(thumbView, params);
        }

        scroll.addView(strip);
        return scroll;
    }

    /** 紧凑列表视图走马灯（较小尺寸缩略图，提升单屏信息密度） */
    private View onlineListPreviewStrip(OnlineWorkEntry work) {
        HorizontalScrollView scroll = new HorizontalScrollView(this);
        scroll.setTag("image_swipe_zone");
        scroll.setHorizontalScrollBarEnabled(false);
        scroll.setFillViewport(false);
        scroll.setClipChildren(true);
        scroll.setClipToPadding(true);

        LinearLayout strip = new LinearLayout(this);
        strip.setOrientation(LinearLayout.HORIZONTAL);
        strip.setGravity(Gravity.CENTER_VERTICAL);
        strip.setPadding(0, 0, dp(2), 0);

        int thumbW = dp(60);
        int thumbH = dp(80);

        for (int i = 0; i < work.images.size(); i++) {
            String imageName = work.images.get(i);
            ImageView thumbView = new ImageView(this);
            thumbView.setScaleType(ImageView.ScaleType.CENTER_CROP);
            thumbView.setBackground(round(ThemePalette.getPillBg(MainActivity.this), 6));
            thumbView.setClipToOutline(true);

            LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(thumbW, thumbH);
            params.setMargins(0, 0, dp(5), 0);

            String cacheKey = "online:" + work.id + ":" + imageName;
            // DSH-194：tag 无条件带上 cacheKey —— 离屏回收（releaseOnlineCardThumbs）靠它识别
            thumbView.setTag(cacheKey);
            Bitmap cached = THUMBNAIL_CACHE.get(cacheKey);
            if (cached != null && !cached.isRecycled()) {
                thumbView.setImageBitmap(cached);
            } else {
                final String finalCacheKey = cacheKey;
                scheduleOnlineThumb(() -> onlineClient.loadThumbnail(work.id, imageName, new OnlineGalleryClient.Callback<Bitmap>() {
                    @Override
                    public void onSuccess(Bitmap result) {
                        if (result != null && !result.isRecycled()) {
                            THUMBNAIL_CACHE.put(finalCacheKey, result);
                            if (finalCacheKey.equals(thumbView.getTag())) {
                                thumbView.setImageBitmap(result);
                            }
                        }
                    }
                    @Override public void onError(Exception error) {}
                }));
            }

            final int imgIndex = i;
            final ImageView finalThumbList = thumbView;
            thumbView.setOnClickListener(v -> {
                Bitmap currentBm = null;
                if (finalThumbList.getDrawable() instanceof BitmapDrawable) {
                    currentBm = ((BitmapDrawable) finalThumbList.getDrawable()).getBitmap();
                }
                showOnlineImageDialog(work.id, work.title, work.images, imgIndex, currentBm);
            });
            strip.addView(thumbView, params);
        }

        scroll.addView(strip);
        return scroll;
    }

    /** 对比视图专用双图预览条（左：原素材 / 右：AI成品） */
    private View onlineComparePreviewStrip(OnlineWorkEntry work) {
        HorizontalScrollView scroll = new HorizontalScrollView(this);
        scroll.setTag("image_swipe_zone");
        scroll.setHorizontalScrollBarEnabled(false);
        scroll.setFillViewport(false);
        scroll.setClipChildren(true);
        scroll.setClipToPadding(true);

        LinearLayout strip = new LinearLayout(this);
        strip.setOrientation(LinearLayout.HORIZONTAL);
        strip.setGravity(Gravity.CENTER_VERTICAL);
        strip.setPadding(0, 0, dp(2), 0);

        int total = work.images != null ? work.images.size() : 0;
        // Account for the outer page/card gutters so one paired tile fills the visible strip without clipping.
        int cardWidthDp = Math.min(Math.max(getResources().getConfiguration().screenWidthDp - 64, 256), 360);
        int imageWidthDp = (cardWidthDp - 26) / 2;
        int imageHeightDp = Math.round(imageWidthDp * 4f / 3f);
        int cardHeightDp = imageHeightDp + 27;
        boolean isVideoWork = work.videoFilename != null && !work.videoFilename.isEmpty();
        if (isVideoWork) {
            int singleTileWidthDp = imageWidthDp + 10;
            for (int i = 0; i < total; i++) {
                final int pageIndex = i;
                String outImg = work.images.get(i);
                LinearLayout vCard = new LinearLayout(this);
                vCard.setOrientation(LinearLayout.VERTICAL);
                vCard.setBackground(round(ThemePalette.getCardBg(MainActivity.this), 10));
                vCard.setPadding(dp(5), dp(3), dp(5), dp(5));
                LinearLayout.LayoutParams vParams = new LinearLayout.LayoutParams(dp(singleTileWidthDp), dp(cardHeightDp));
                vParams.setMargins(0, 0, dp(8), 0);

                String covTitle = total > 1 ? ("封面 " + (i + 1)) : "视频封面";
                TextView vHeader = text(covTitle, 10, true);
                vHeader.setTextColor(ThemePalette.getBrandLightText(MainActivity.this));
                vHeader.setGravity(Gravity.CENTER);
                vCard.addView(vHeader, new LinearLayout.LayoutParams(-1, dp(18)));

                FrameLayout covBox = new FrameLayout(this);
                covBox.setBackground(round(ThemePalette.getPillBg(MainActivity.this), 6));
                covBox.setClipToOutline(true);
                ImageView covIv = new ImageView(this);
                covIv.setScaleType(ImageView.ScaleType.CENTER_CROP);
                covBox.addView(covIv, new FrameLayout.LayoutParams(-1, -1));

                TextView playCircle = text("▶", 14, true);
                playCircle.setTextColor(Color.WHITE);
                playCircle.setGravity(Gravity.CENTER);
                playCircle.setPadding(dp(2), 0, 0, 0);
                playCircle.setBackground(round(Color.argb(150, 0, 0, 0), 17));
                covBox.addView(playCircle, new FrameLayout.LayoutParams(dp(34), dp(34), Gravity.CENTER));

                TextView vidBadge = text("视频", 9, true);
                vidBadge.setTextColor(Color.WHITE);
                vidBadge.setGravity(Gravity.CENTER);
                vidBadge.setBackground(round(Color.argb(220, 20, 115, 75), 4));
                FrameLayout.LayoutParams vbLp = new FrameLayout.LayoutParams(dp(36), dp(18), Gravity.BOTTOM | Gravity.END);
                vbLp.setMargins(0, 0, dp(6), dp(6));
                covBox.addView(vidBadge, vbLp);

                String outCacheKey = "online:" + work.id + ":" + outImg;
                covIv.setTag(outCacheKey);
                Bitmap outCached = THUMBNAIL_CACHE.get(outCacheKey);
                if (outCached != null && !outCached.isRecycled()) {
                    covIv.setImageBitmap(outCached);
                } else {
                    final String fOutKey = outCacheKey;
                    scheduleOnlineThumb(() -> onlineClient.loadThumbnail(work.id, outImg, new OnlineGalleryClient.Callback<Bitmap>() {
                        @Override public void onSuccess(Bitmap result) {
                            if (result != null && !result.isRecycled()) {
                                THUMBNAIL_CACHE.put(fOutKey, result);
                                if (fOutKey.equals(covIv.getTag())) covIv.setImageBitmap(result);
                            }
                        }
                        @Override public void onError(Exception e) {}
                    }));
                }

                vCard.addView(covBox, new LinearLayout.LayoutParams(-1, dp(imageHeightDp)));
                vCard.setOnClickListener(v -> {
                    Bitmap curBm = (covIv.getDrawable() instanceof BitmapDrawable)
                            ? ((BitmapDrawable) covIv.getDrawable()).getBitmap() : null;
                    showOnlineImageDialog(work.id, work.title, work.images, pageIndex, curBm, false);
                });
                strip.addView(vCard, vParams);
            }
            scroll.addView(strip);
            return scroll;
        }
        for (int i = 0; i < total; i++) {
            final int pageIndex = i;
            String outImg = work.images.get(i);
            String srcImg = (work.sourceImages != null && i < work.sourceImages.size())
                    ? work.sourceImages.get(i) : null;

            // 对比卡片与 iOS 保持相近的宽度和 3:4 双图尺寸，主页一次能看清一组素材/成品。
            LinearLayout card = new LinearLayout(this);
            card.setOrientation(LinearLayout.VERTICAL);
            card.setBackground(round(ThemePalette.getCardBg(MainActivity.this), 10));
            card.setPadding(dp(5), dp(3), dp(5), dp(5));
            LinearLayout.LayoutParams cardParams = new LinearLayout.LayoutParams(dp(cardWidthDp), dp(cardHeightDp));
            cardParams.setMargins(0, 0, dp(8), 0);

            // 标头：P1 素材 ➔ 成品
            TextView header = text("P" + (i + 1) + " 素材 ➔ 成品", 10, true);
            header.setTextColor(ThemePalette.getBrandLightText(MainActivity.this));
            header.setGravity(Gravity.CENTER);
            card.addView(header, new LinearLayout.LayoutParams(-1, dp(18)));

            // 双图并排
            LinearLayout row = new LinearLayout(this);
            row.setOrientation(LinearLayout.HORIZONTAL);
            row.setGravity(Gravity.CENTER);

            // 左：素材
            FrameLayout leftBox = new FrameLayout(this);
            leftBox.setBackground(round(ThemePalette.getPillBg(MainActivity.this), 6));
            leftBox.setClipToOutline(true);
            ImageView leftIv = new ImageView(this);
            leftIv.setScaleType(ImageView.ScaleType.CENTER_CROP);
            leftBox.addView(leftIv, new FrameLayout.LayoutParams(-1, -1));
            TextView leftBadge = text("素材", 9, true);
            leftBadge.setTextColor(Color.WHITE);
            leftBadge.setGravity(Gravity.CENTER);
            leftBadge.setBackground(round(Color.argb(170, 0, 0, 0), 4));
            FrameLayout.LayoutParams leftBadgeParams = new FrameLayout.LayoutParams(dp(42), dp(20), Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
            leftBadgeParams.bottomMargin = dp(8);
            leftBox.addView(leftBadge, leftBadgeParams);

            if (srcImg != null && !srcImg.isEmpty()) {
                String cacheKey = "online:" + work.id + ":" + srcImg;
                leftIv.setTag(cacheKey);   // DSH-194：离屏回收靠 tag 识别，无条件带上
                Bitmap cached = THUMBNAIL_CACHE.get(cacheKey);
                if (cached != null && !cached.isRecycled()) {
                    leftIv.setImageBitmap(cached);
                } else {
                    final String fKey = cacheKey;
                    scheduleOnlineThumb(() -> onlineClient.loadThumbnail(work.id, srcImg, new OnlineGalleryClient.Callback<Bitmap>() {
                        @Override
                        public void onSuccess(Bitmap result) {
                            if (result != null && !result.isRecycled()) {
                                THUMBNAIL_CACHE.put(fKey, result);
                                if (fKey.equals(leftIv.getTag())) {
                                    leftIv.setImageBitmap(result);
                                }
                            }
                        }
                        @Override public void onError(Exception e) {}
                    }));
                }
            } else {
                TextView noSrc = text("无原图", 9, false);
                noSrc.setTextColor(ThemePalette.getTextMuted(MainActivity.this));
                FrameLayout.LayoutParams noSrcParams = new FrameLayout.LayoutParams(-2, -2, Gravity.CENTER);
                leftBox.addView(noSrc, noSrcParams);
            }

            // 右：成品
            FrameLayout rightBox = new FrameLayout(this);
            rightBox.setBackground(round(ThemePalette.getPillBg(MainActivity.this), 6));
            rightBox.setClipToOutline(true);
            ImageView rightIv = new ImageView(this);
            rightIv.setScaleType(ImageView.ScaleType.CENTER_CROP);
            rightBox.addView(rightIv, new FrameLayout.LayoutParams(-1, -1));
            TextView rightBadge = text("成品", 9, true);
            rightBadge.setTextColor(Color.WHITE);
            rightBadge.setGravity(Gravity.CENTER);
            rightBadge.setBackground(round(Color.argb(220, 20, 115, 75), 4));
            FrameLayout.LayoutParams rightBadgeParams = new FrameLayout.LayoutParams(dp(42), dp(20), Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
            rightBadgeParams.bottomMargin = dp(8);
            rightBox.addView(rightBadge, rightBadgeParams);

            String outCacheKey = "online:" + work.id + ":" + outImg;
            rightIv.setTag(outCacheKey);   // DSH-194：离屏回收靠 tag 识别，无条件带上
            Bitmap outCached = THUMBNAIL_CACHE.get(outCacheKey);
            if (outCached != null && !outCached.isRecycled()) {
                rightIv.setImageBitmap(outCached);
            } else {
                final String fOutKey = outCacheKey;
                scheduleOnlineThumb(() -> onlineClient.loadThumbnail(work.id, outImg, new OnlineGalleryClient.Callback<Bitmap>() {
                    @Override
                    public void onSuccess(Bitmap result) {
                        if (result != null && !result.isRecycled()) {
                            THUMBNAIL_CACHE.put(fOutKey, result);
                            if (fOutKey.equals(rightIv.getTag())) {
                                rightIv.setImageBitmap(result);
                            }
                        }
                    }
                    @Override public void onError(Exception e) {}
                }));
            }

            LinearLayout.LayoutParams halfParams = new LinearLayout.LayoutParams(dp(imageWidthDp), dp(imageHeightDp));
            row.addView(leftBox, halfParams);
            LinearLayout.LayoutParams rightHalfParams = new LinearLayout.LayoutParams(dp(imageWidthDp), dp(imageHeightDp));
            rightHalfParams.setMargins(dp(6), 0, 0, 0);
            row.addView(rightBox, rightHalfParams);

            card.addView(row, new LinearLayout.LayoutParams(-1, dp(imageHeightDp)));
            card.setOnClickListener(v -> showOnlineCompareDialog(work, pageIndex));
            strip.addView(card, cardParams);
        }

        scroll.addView(strip);
        return scroll;
    }

    /** 全屏同框对比弹窗：原素材 vs AI 成品同框核验预览 */
    private void showOnlineCompareDialog(OnlineWorkEntry work, int imageIndex) {
        if (work != null && work.videoFilename != null && !work.videoFilename.isEmpty()) {
            showOnlineImageDialog(work.id, work.title, work.images, imageIndex, null, false);
            return;
        }
        if (work == null || work.images == null || work.images.isEmpty()) return;
        final int total = work.images.size();
        final int[] currentIndex = new int[]{Math.max(0, Math.min(imageIndex, total - 1))};
        final int[] pageGeneration = new int[]{0};
        final int[] comparePrefetchGeneration = new int[]{0};
        final boolean[] isHorizontal = new boolean[]{false}; // 默认上下同框

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.BLACK);
        int compareInsetPadding = dp(10);
        root.setPadding(compareInsetPadding, compareInsetPadding, compareInsetPadding, compareInsetPadding);
        // Android 15+ lets fullscreen dialog content draw behind the navigation bar.
        // Keep the footer and page controls inside the visible area on gesture and 3-button nav.
        root.setOnApplyWindowInsetsListener((view, insets) -> {
            int leftInset;
            int rightInset;
            int bottomInset;
            if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.R) {
                android.graphics.Insets safeInsets = insets.getInsets(
                        android.view.WindowInsets.Type.systemBars()
                                | android.view.WindowInsets.Type.displayCutout());
                leftInset = safeInsets.left;
                rightInset = safeInsets.right;
                bottomInset = safeInsets.bottom;
            } else {
                leftInset = insets.getSystemWindowInsetLeft();
                rightInset = insets.getSystemWindowInsetRight();
                bottomInset = insets.getSystemWindowInsetBottom();
            }
            // The fullscreen theme hides the status bar; its reported top inset is
            // still non-zero on some devices, so only consume side and bottom insets.
            view.setPadding(compareInsetPadding + leftInset, compareInsetPadding,
                    compareInsetPadding + rightInset, compareInsetPadding + bottomInset);
            return insets;
        });

        // 顶部导航栏：控件靠左，关闭按钮独立固定在右上角。
        FrameLayout topBar = new FrameLayout(this);
        topBar.setPadding(0, 0, 0, dp(8));
        LinearLayout topControls = new LinearLayout(this);
        topControls.setOrientation(LinearLayout.HORIZONTAL);
        topControls.setGravity(Gravity.CENTER_VERTICAL);
        FrameLayout.LayoutParams topControlsParams = new FrameLayout.LayoutParams(-1, -1,
                Gravity.TOP | Gravity.START);
        topControlsParams.rightMargin = dp(42);
        topBar.addView(topControls, topControlsParams);

        TextView titleView = text("对比视图", 12, true);
        titleView.setTextColor(Color.WHITE);
        titleView.setBackground(round(Color.rgb(45, 50, 48), 8));
        titleView.setSingleLine(true);
        titleView.setGravity(Gravity.CENTER);
        titleView.setIncludeFontPadding(false);
        titleView.setContentDescription("对比视图，" + work.title);
        LinearLayout.LayoutParams titleParams = new LinearLayout.LayoutParams(dp(88), dp(32));
        titleParams.setMargins(0, 0, dp(4), 0);
        topControls.addView(titleView, titleParams);

        boolean hasSimilarity = work.maxSimilarity > 0;
        TextView simBadge = text(hasSimilarity
                ? ("相似度 " + (int) Math.round(work.maxSimilarity * 100) + "%") : "", 12, true);
        simBadge.setTextColor(Color.rgb(90, 240, 140));
        simBadge.setBackground(round(Color.rgb(45, 50, 48), 8));
        simBadge.setGravity(Gravity.CENTER);
        simBadge.setPadding(dp(10), dp(4), dp(10), dp(4));
        simBadge.setVisibility(hasSimilarity ? View.VISIBLE : View.GONE);
        LinearLayout.LayoutParams simParams = new LinearLayout.LayoutParams(-2, dp(32));
        simParams.setMargins(dp(4), 0, dp(4), 0);
        topControls.addView(simBadge, simParams);

        Button toggleLayoutBtn = new Button(this);
        toggleLayoutBtn.setText("上下同框");
        toggleLayoutBtn.setTextSize(12);
        toggleLayoutBtn.setTextColor(Color.WHITE);
        toggleLayoutBtn.setGravity(Gravity.CENTER);
        toggleLayoutBtn.setBackground(round(Color.rgb(45, 50, 48), 8));
        toggleLayoutBtn.setPadding(dp(4), 0, dp(4), 0);
        toggleLayoutBtn.setIncludeFontPadding(false);
        toggleLayoutBtn.setMinWidth(0);
        toggleLayoutBtn.setMinimumWidth(0);
        toggleLayoutBtn.setMinimumHeight(0);
        toggleLayoutBtn.setAllCaps(false);
        toggleLayoutBtn.setContentDescription("当前上下同框，点击切换左右并排");
        LinearLayout.LayoutParams toggleParams = new LinearLayout.LayoutParams(dp(88), dp(32));
        toggleParams.setMargins(0, 0, dp(4), 0);
        topControls.addView(toggleLayoutBtn, toggleParams);

        Button closeBtn = new Button(this);
        closeBtn.setText("×");
        closeBtn.setTextSize(14);
        closeBtn.setTextColor(Color.WHITE);
        closeBtn.setGravity(Gravity.CENTER);
        closeBtn.setPadding(0, 0, 0, 0);
        closeBtn.setIncludeFontPadding(false);
        closeBtn.setMinWidth(0);
        closeBtn.setMinimumWidth(0);
        closeBtn.setMinimumHeight(0);
        closeBtn.setAllCaps(false);
        closeBtn.setContentDescription("关闭对比视图");
        closeBtn.setBackground(round(Color.rgb(55, 60, 58), 16));
        FrameLayout.LayoutParams closeParams = new FrameLayout.LayoutParams(dp(36), dp(32),
                Gravity.TOP | Gravity.END);
        topBar.addView(closeBtn, closeParams);

        root.addView(topBar, new LinearLayout.LayoutParams(-1, dp(40)));

        // 中间主对比容器（可横向并排或纵向排布）
        LinearLayout compareContainer = new LinearLayout(this);
        compareContainer.setOrientation(LinearLayout.VERTICAL);
        compareContainer.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams compParams = new LinearLayout.LayoutParams(-1, 0, 1.0f);
        root.addView(compareContainer, compParams);

        // 左/上：素材容器
        FrameLayout leftFrame = new FrameLayout(this);
        leftFrame.setBackgroundColor(Color.BLACK);
        ImageView leftImage = new ImageView(this);
        leftImage.setScaleType(ImageView.ScaleType.FIT_CENTER);
        leftImage.setAdjustViewBounds(true);
        FrameLayout.LayoutParams leftImageParams = new FrameLayout.LayoutParams(-1, -1, Gravity.CENTER);
        leftFrame.addView(leftImage, leftImageParams);

        TextView leftBadge = text("素材", 10, true);
        leftBadge.setTextColor(Color.rgb(205, 215, 210));
        leftBadge.setGravity(Gravity.CENTER);
        leftBadge.setBackgroundColor(Color.TRANSPARENT);
        leftBadge.setPadding(0, 0, 0, 0);
        leftBadge.setVisibility(View.GONE);
        FrameLayout.LayoutParams lBadgeParams = new FrameLayout.LayoutParams(-2, dp(20), Gravity.TOP | Gravity.START);
        leftFrame.addView(leftBadge, lBadgeParams);

        TextView leftProgress = text("", 10, false);
        leftProgress.setTextColor(Color.rgb(200, 200, 200));
        leftProgress.setBackground(round(Color.argb(190, 0, 0, 0), 4));
        leftProgress.setPadding(dp(6), dp(2), dp(6), dp(2));
        leftProgress.setVisibility(View.GONE);
        FrameLayout.LayoutParams lProgParams = new FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM | Gravity.END);
        lProgParams.setMargins(0, 0, dp(8), dp(8));
        leftFrame.addView(leftProgress, lProgParams);

        TextView leftEmpty = text("该页未关联素材\n或原图已删除", 12, false);
        leftEmpty.setTextColor(Color.GRAY);
        leftEmpty.setGravity(Gravity.CENTER);
        leftFrame.addView(leftEmpty, new FrameLayout.LayoutParams(-2, -2, Gravity.CENTER));

        // 右/下：成品容器
        FrameLayout rightFrame = new FrameLayout(this);
        rightFrame.setBackgroundColor(Color.BLACK);
        ImageView rightImage = new ImageView(this);
        rightImage.setScaleType(ImageView.ScaleType.FIT_CENTER);
        rightImage.setAdjustViewBounds(true);
        FrameLayout.LayoutParams rightImageParams = new FrameLayout.LayoutParams(-1, -1, Gravity.CENTER);
        rightFrame.addView(rightImage, rightImageParams);

        TextView rightBadge = text("成品", 10, true);
        rightBadge.setTextColor(Color.rgb(90, 240, 140));
        rightBadge.setGravity(Gravity.CENTER);
        rightBadge.setBackgroundColor(Color.TRANSPARENT);
        rightBadge.setPadding(0, 0, 0, 0);
        rightBadge.setVisibility(View.GONE);
        FrameLayout.LayoutParams rBadgeParams = new FrameLayout.LayoutParams(-2, dp(20), Gravity.TOP | Gravity.START);
        rightFrame.addView(rightBadge, rBadgeParams);

        TextView rightProgress = text("", 10, false);
        rightProgress.setTextColor(Color.rgb(200, 200, 200));
        rightProgress.setBackground(round(Color.argb(190, 0, 0, 0), 4));
        rightProgress.setPadding(dp(6), dp(2), dp(6), dp(2));
        rightProgress.setVisibility(View.GONE);
        FrameLayout.LayoutParams rProgParams = new FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM | Gravity.END);
        rProgParams.setMargins(0, 0, dp(8), dp(8));
        rightFrame.addView(rightProgress, rProgParams);

        // 底部控制栏（Insets 监听已处理导航栏底部安全区，这里仅留基础内边距）
        final int compareSafeBottom = dp(12);
        LinearLayout bottomBar = new LinearLayout(this);
        bottomBar.setOrientation(LinearLayout.HORIZONTAL);
        bottomBar.setGravity(Gravity.CENTER);
        bottomBar.setPadding(0, dp(10), 0, compareSafeBottom);

        Button prevBtn = new Button(this);
        prevBtn.setText("‹");
        prevBtn.setContentDescription("上一页");
        prevBtn.setTextSize(20);
        prevBtn.setTypeface(Typeface.DEFAULT_BOLD);
        prevBtn.setTextColor(Color.WHITE);
        prevBtn.setGravity(Gravity.CENTER);
        prevBtn.setPadding(0, 0, 0, 0);
        prevBtn.setIncludeFontPadding(false);
        prevBtn.setBackground(round(Color.rgb(45, 50, 48), 22));

        TextView pageText = text("P1 / P1", 12, true);
        pageText.setTextColor(Color.WHITE);
        pageText.setGravity(Gravity.CENTER);

        Button nextBtn = new Button(this);
        nextBtn.setText("›");
        nextBtn.setContentDescription("下一页");
        nextBtn.setTextSize(20);
        nextBtn.setTypeface(Typeface.DEFAULT_BOLD);
        nextBtn.setTextColor(Color.WHITE);
        nextBtn.setGravity(Gravity.CENTER);
        nextBtn.setPadding(0, 0, 0, 0);
        nextBtn.setIncludeFontPadding(false);
        nextBtn.setBackground(round(Color.rgb(45, 50, 48), 22));

        bottomBar.addView(prevBtn, new LinearLayout.LayoutParams(dp(44), dp(44)));
        LinearLayout.LayoutParams pageParams = new LinearLayout.LayoutParams(dp(84), -2);
        pageParams.setMargins(dp(12), 0, dp(12), 0);
        bottomBar.addView(pageText, pageParams);
        bottomBar.addView(nextBtn, new LinearLayout.LayoutParams(dp(44), dp(44)));

        root.addView(bottomBar, new LinearLayout.LayoutParams(-1, -2));

        android.app.Dialog dialog = new android.app.Dialog(this, android.R.style.Theme_Black_NoTitleBar_Fullscreen);
        dialog.setContentView(root);
        dialog.setCancelable(true);
        dialog.setCanceledOnTouchOutside(false);
        dialog.setOnDismissListener(ignored -> comparePrefetchGeneration[0]++);
        closeBtn.setOnClickListener(v -> dialog.dismiss());

        // 重新排布函数
        Runnable updateLayoutStructure = () -> {
            compareContainer.removeAllViews();
            FrameLayout.LayoutParams lp = (FrameLayout.LayoutParams) leftBadge.getLayoutParams();
            FrameLayout.LayoutParams rp = (FrameLayout.LayoutParams) rightBadge.getLayoutParams();
            if (isHorizontal[0]) {
                compareContainer.setOrientation(LinearLayout.HORIZONTAL);
                compareContainer.setGravity(Gravity.CENTER);
                // Leave a compact label strip below the bitmap while FIT_CENTER
                // continues to show the complete image without cropping.
                leftImage.setPadding(0, 0, 0, dp(24));
                rightImage.setPadding(0, 0, 0, dp(24));
                LinearLayout.LayoutParams p1 = new LinearLayout.LayoutParams(0, -1, 1.0f);
                p1.gravity = Gravity.CENTER_VERTICAL;
                p1.setMargins(0, 0, dp(6), 0);
                LinearLayout.LayoutParams p2 = new LinearLayout.LayoutParams(0, -1, 1.0f);
                p2.gravity = Gravity.CENTER_VERTICAL;
                compareContainer.addView(leftFrame, p1);
                compareContainer.addView(rightFrame, p2);
                toggleLayoutBtn.setText("左右并排");
                toggleLayoutBtn.setContentDescription("当前左右并排，点击切换上下同框");
                if (lp != null) {
                    lp.gravity = Gravity.TOP | Gravity.START;
                    lp.setMargins(0, 0, 0, 0);
                    leftBadge.setLayoutParams(lp);
                }
                if (rp != null) {
                    rp.gravity = Gravity.TOP | Gravity.START;
                    rp.setMargins(0, 0, 0, 0);
                    rightBadge.setLayoutParams(rp);
                }
                leftFrame.post(() -> {
                    if (leftBadge.getVisibility() == View.VISIBLE) {
                        positionCompareOverlayOnImage(leftFrame, leftImage, leftBadge, true);
                    }
                    if (leftProgress.getVisibility() == View.VISIBLE) {
                        positionCompareOverlayOnImage(leftFrame, leftImage, leftProgress, false);
                    }
                });
                rightFrame.post(() -> {
                    if (rightBadge.getVisibility() == View.VISIBLE) {
                        positionCompareOverlayOnImage(rightFrame, rightImage, rightBadge, true);
                    }
                    if (rightProgress.getVisibility() == View.VISIBLE) {
                        positionCompareOverlayOnImage(rightFrame, rightImage, rightProgress, false);
                    }
                });
            } else {
                compareContainer.setOrientation(LinearLayout.VERTICAL);
                compareContainer.setGravity(Gravity.CENTER);
                leftImage.setPadding(0, 0, 0, 0);
                rightImage.setPadding(0, 0, 0, 0);
                LinearLayout.LayoutParams p1 = new LinearLayout.LayoutParams(-1, 0, 1.0f);
                p1.setMargins(0, 0, 0, dp(6));
                LinearLayout.LayoutParams p2 = new LinearLayout.LayoutParams(-1, 0, 1.0f);
                compareContainer.addView(leftFrame, p1);
                compareContainer.addView(rightFrame, p2);
                toggleLayoutBtn.setText("上下同框");
                toggleLayoutBtn.setContentDescription("当前上下同框，点击切换左右并排");
                if (lp != null) {
                    lp.gravity = Gravity.TOP | Gravity.START;
                    lp.setMargins(0, 0, 0, 0);
                    leftBadge.setLayoutParams(lp);
                }
                if (rp != null) {
                    rp.gravity = Gravity.TOP | Gravity.START;
                    rp.setMargins(0, 0, 0, 0);
                    rightBadge.setLayoutParams(rp);
                }
                leftFrame.post(() -> {
                    if (leftBadge.getVisibility() == View.VISIBLE) {
                        positionCompareOverlayOnImage(leftFrame, leftImage, leftBadge, false);
                    }
                    if (leftProgress.getVisibility() == View.VISIBLE) {
                        positionCompareOverlayOnImage(leftFrame, leftImage, leftProgress, false);
                    }
                });
                rightFrame.post(() -> {
                    if (rightBadge.getVisibility() == View.VISIBLE) {
                        positionCompareOverlayOnImage(rightFrame, rightImage, rightBadge, false);
                    }
                    if (rightProgress.getVisibility() == View.VISIBLE) {
                        positionCompareOverlayOnImage(rightFrame, rightImage, rightProgress, false);
                    }
                });
            }
        };

        leftImage.addOnLayoutChangeListener((view, left, top, right, bottom,
                                             oldLeft, oldTop, oldRight, oldBottom) -> {
            if (leftProgress.getVisibility() == View.VISIBLE) {
                positionCompareOverlayOnImage(leftFrame, leftImage, leftProgress, false);
            }
            if (leftBadge.getVisibility() == View.VISIBLE) {
                positionCompareOverlayOnImage(leftFrame, leftImage, leftBadge, isHorizontal[0]);
            }
        });
        rightImage.addOnLayoutChangeListener((view, left, top, right, bottom,
                                              oldLeft, oldTop, oldRight, oldBottom) -> {
            if (rightProgress.getVisibility() == View.VISIBLE) {
                positionCompareOverlayOnImage(rightFrame, rightImage, rightProgress, false);
            }
            if (rightBadge.getVisibility() == View.VISIBLE) {
                positionCompareOverlayOnImage(rightFrame, rightImage, rightBadge, isHorizontal[0]);
            }
        });

        toggleLayoutBtn.setOnClickListener(v -> {
            isHorizontal[0] = !isHorizontal[0];
            updateLayoutStructure.run();
        });

        // 刷新单页内容
        final org.json.JSONObject[] cachedSim = {null};
        final Runnable applySimBadge = () -> {
            if (!dialog.isShowing()) return;
            org.json.JSONObject sim = cachedSim[0];
            if (sim == null || !sim.optBoolean("ok", false)) {
                simBadge.setVisibility(View.GONE);
                return;
            }
            org.json.JSONArray pagesArr = sim.optJSONArray("pages");
            int curIdx = currentIndex[0];
            String label = "";
            if (pagesArr != null && curIdx >= 0 && curIdx < pagesArr.length()) {
                org.json.JSONObject pObj = pagesArr.optJSONObject(curIdx);
                if (pObj != null && "ok".equals(pObj.optString("status"))) {
                    int blk = (int) Math.round(pObj.optDouble("blockMaxSim", 0) * 100);
                    int dh = (int) Math.round(pObj.optDouble("dhashSim", 0) * 100);
                    label = "参考相似度 · 块" + blk + "%";
                    if ("近重复提醒".equals(pObj.optString("advisoryLabel"))) {
                        label = "⚠️ " + label + "（全图" + dh + "%）";
                        simBadge.setTextColor(Color.rgb(255, 200, 90));
                    } else {
                        simBadge.setTextColor(Color.rgb(120, 230, 175));
                    }
                } else if (pObj != null && "no_source".equals(pObj.optString("status"))) {
                    label = "无原图";
                    simBadge.setTextColor(Color.LTGRAY);
                }
            } else if (sim.optDouble("maxBlockSim", -1) >= 0) {
                label = "参考块 " + (int) Math.round(sim.optDouble("maxBlockSim") * 100) + "%";
                simBadge.setTextColor(Color.rgb(120, 230, 175));
            }
            if (!label.isEmpty()) {
                simBadge.setText(label);
                simBadge.setVisibility(View.VISIBLE);
                simBadge.setOnClickListener(v -> toast("T15 辅助参考（v1）：仅供核验参考，不替代授权与完整质检"));
            } else {
                simBadge.setVisibility(View.GONE);
            }
        };
        Runnable renderPage = () -> {
            int idx = currentIndex[0];
            final int requestGeneration = ++pageGeneration[0];
            final int requestPrefetchGeneration = ++comparePrefetchGeneration[0];
            // Never leave the previous page visible under the new page number while
            // this page's thumbnail/original is still loading or has failed.
            leftImage.setImageDrawable(null);
            rightImage.setImageDrawable(null);
            leftEmpty.setVisibility(View.GONE);
            leftBadge.setVisibility(View.GONE);
            rightBadge.setVisibility(View.GONE);
            leftProgress.setVisibility(View.GONE);
            rightProgress.setVisibility(View.GONE);
            applySimBadge.run();
            pageText.setText("P" + (idx + 1) + " / P" + total);
            prevBtn.setEnabled(idx > 0);
            prevBtn.setAlpha(idx > 0 ? 1f : 0.4f);
            nextBtn.setEnabled(idx < total - 1);
            nextBtn.setAlpha(idx < total - 1 ? 1f : 0.4f);

            String outImg = work.images.get(idx);
            String srcImg = (work.sourceImages != null && idx < work.sourceImages.size())
                    ? work.sourceImages.get(idx) : null;
            final boolean hasSourceImage = srcImg != null && !srcImg.isEmpty();
            final int[] visibleOriginalsRemaining = new int[]{hasSourceImage ? 2 : 1};
            final boolean[] comparePrefetchStarted = new boolean[]{false};

            // Prepare only the next two pages. They remain idle until both visible originals
            // finish (success or failure), then each image is loaded one at a time.
            final List<String> comparePrefetchImages = new ArrayList<>();
            for (int p = idx + 1; p <= idx + 2 && p < total; p++) {
                String nextOutput = work.images.get(p);
                if (nextOutput != null && !nextOutput.isEmpty()) {
                    comparePrefetchImages.add(nextOutput);
                }
                if (work.sourceImages != null && p < work.sourceImages.size()) {
                    String nextSource = work.sourceImages.get(p);
                    if (nextSource != null && !nextSource.isEmpty()) {
                        comparePrefetchImages.add(nextSource);
                    }
                }
            }
            // loadFullImage has no cancel handle; generation checks stop the queue after at most one already-started request completes.
            final Runnable[] startNextComparePrefetch = new Runnable[1];
            startNextComparePrefetch[0] = () -> {
                if (!dialog.isShowing() || currentIndex[0] != idx
                        || pageGeneration[0] != requestGeneration
                        || comparePrefetchGeneration[0] != requestPrefetchGeneration) {
                    return;
                }
                if (comparePrefetchImages.isEmpty()) return;
                final String nextImage = comparePrefetchImages.remove(0);
                onlineClient.loadFullImage(work.id, nextImage, new OnlineGalleryClient.Callback<Bitmap>() {
                    @Override public void onSuccess(Bitmap bitmap) {
                        startNextComparePrefetch[0].run();
                    }
                    @Override public void onError(Exception error) {
                        startNextComparePrefetch[0].run();
                    }
                });
            };
            final Runnable maybeStartComparePrefetch = () -> {
                if (visibleOriginalsRemaining[0] > 0 || comparePrefetchStarted[0]) return;
                if (!dialog.isShowing() || currentIndex[0] != idx
                        || pageGeneration[0] != requestGeneration
                        || comparePrefetchGeneration[0] != requestPrefetchGeneration) {
                    return;
                }
                comparePrefetchStarted[0] = true;
                startNextComparePrefetch[0].run();
            };
            final Runnable visibleOriginalFinished = () -> {
                if (visibleOriginalsRemaining[0] > 0) {
                    visibleOriginalsRemaining[0]--;
                }
                maybeStartComparePrefetch.run();
            };

            // 1. 成品图：优先缩略图秒开占位（0ms 防黑屏）
            String outThumbKey = "online:" + work.id + ":" + outImg;
            Bitmap cachedOutThumb = THUMBNAIL_CACHE.get(outThumbKey);
            if (cachedOutThumb != null && !cachedOutThumb.isRecycled()) {
                rightImage.setImageBitmap(cachedOutThumb);
            } else {
                onlineClient.loadThumbnail(work.id, outImg, new OnlineGalleryClient.Callback<Bitmap>() {
                    @Override
                    public void onSuccess(Bitmap result) {
                        if (currentIndex[0] == idx && result != null && !result.isRecycled()) {
                            THUMBNAIL_CACHE.put(outThumbKey, result);
                            if (rightImage.getDrawable() == null) {
                                rightImage.setImageBitmap(result);
                                if (rightProgress.getVisibility() == View.VISIBLE) {
                                    positionCompareOverlayOnImage(rightFrame, rightImage, rightProgress, false);
                                }
                            }
                        }
                    }
                    @Override public void onError(Exception e) {}
                });
            }

            // 异步加载成品 100% 高清原图（带百分比进度）
            rightProgress.setVisibility(View.VISIBLE);
            rightProgress.setText("高清原图加载中 0%");
            positionCompareOverlayOnImage(rightFrame, rightImage, rightProgress, false);
            onlineClient.loadFullImage(work.id, outImg, new OnlineGalleryClient.ProgressCallback<Bitmap>() {
                @Override
                public void onProgress(int percent) {
                    if (dialog.isShowing() && currentIndex[0] == idx
                            && pageGeneration[0] == requestGeneration) {
                        rightProgress.setVisibility(View.VISIBLE);
                        rightProgress.setText("高清原图加载中 " + percent + "%");
                        positionCompareOverlayOnImage(rightFrame, rightImage, rightProgress, false);
                    }
                }
                @Override
                public void onSuccess(Bitmap result) {
                    if (dialog.isShowing() && currentIndex[0] == idx
                            && pageGeneration[0] == requestGeneration && result != null && !result.isRecycled()) {
                        rightImage.setImageBitmap(result);
                        rightBadge.setVisibility(View.VISIBLE);
                        positionCompareOverlayOnImage(rightFrame, rightImage, rightBadge, isHorizontal[0]);
                        rightProgress.setVisibility(View.GONE);
                    }
                    visibleOriginalFinished.run();
                }
                @Override public void onError(Exception e) {
                    if (dialog.isShowing() && currentIndex[0] == idx
                            && pageGeneration[0] == requestGeneration) {
                        rightProgress.setText("原图加载失败");
                        positionCompareOverlayOnImage(rightFrame, rightImage, rightProgress, false);
                    }
                    visibleOriginalFinished.run();
                }
            });

            // 2. 原素材图：优先缩略图秒开占位（0ms 防黑屏）
            if (srcImg != null && !srcImg.isEmpty()) {
                leftEmpty.setVisibility(View.GONE);
                String srcThumbKey = "online:" + work.id + ":" + srcImg;
                Bitmap cachedSrcThumb = THUMBNAIL_CACHE.get(srcThumbKey);
                if (cachedSrcThumb != null && !cachedSrcThumb.isRecycled()) {
                    leftImage.setImageBitmap(cachedSrcThumb);
                } else {
                    onlineClient.loadThumbnail(work.id, srcImg, new OnlineGalleryClient.Callback<Bitmap>() {
                        @Override
                        public void onSuccess(Bitmap result) {
                            if (currentIndex[0] == idx && result != null && !result.isRecycled()) {
                                THUMBNAIL_CACHE.put(srcThumbKey, result);
                                if (leftImage.getDrawable() == null) {
                                    leftImage.setImageBitmap(result);
                                    if (leftProgress.getVisibility() == View.VISIBLE) {
                                        positionCompareOverlayOnImage(leftFrame, leftImage, leftProgress, false);
                                    }
                                }
                            }
                        }
                        @Override public void onError(Exception e) {}
                    });
                }

                // 异步加载原素材 100% 高清原图（带百分比进度）
                leftProgress.setVisibility(View.VISIBLE);
                leftProgress.setText("高清原图加载中 0%");
                positionCompareOverlayOnImage(leftFrame, leftImage, leftProgress, false);
                onlineClient.loadFullImage(work.id, srcImg, new OnlineGalleryClient.ProgressCallback<Bitmap>() {
                    @Override
                    public void onProgress(int percent) {
                        if (dialog.isShowing() && currentIndex[0] == idx
                                && pageGeneration[0] == requestGeneration) {
                            leftProgress.setVisibility(View.VISIBLE);
                            leftProgress.setText("高清原图加载中 " + percent + "%");
                            positionCompareOverlayOnImage(leftFrame, leftImage, leftProgress, false);
                        }
                    }
                    @Override
                    public void onSuccess(Bitmap result) {
                        if (dialog.isShowing() && currentIndex[0] == idx
                                && pageGeneration[0] == requestGeneration && result != null && !result.isRecycled()) {
                            leftImage.setImageBitmap(result);
                            leftEmpty.setVisibility(View.GONE);
                            leftBadge.setVisibility(View.VISIBLE);
                            positionCompareOverlayOnImage(leftFrame, leftImage, leftBadge, isHorizontal[0]);
                            leftProgress.setVisibility(View.GONE);
                        }
                        visibleOriginalFinished.run();
                    }
                    @Override public void onError(Exception e) {
                        if (dialog.isShowing() && currentIndex[0] == idx
                                && pageGeneration[0] == requestGeneration) {
                            leftProgress.setText("素材原图加载失败");
                            positionCompareOverlayOnImage(leftFrame, leftImage, leftProgress, false);
                            if (leftImage.getDrawable() == null) {
                                leftEmpty.setVisibility(View.VISIBLE);
                            }
                        }
                        visibleOriginalFinished.run();
                    }
                });
            } else {
                leftImage.setImageBitmap(null);
                leftEmpty.setVisibility(View.VISIBLE);
                leftProgress.setVisibility(View.GONE);
            }

            // Visible originals have priority; the callbacks start this guarded serial queue
            // only after all visible originals have finished.
        };

        prevBtn.setOnClickListener(v -> {
            if (currentIndex[0] > 0) {
                currentIndex[0]--;
                renderPage.run();
            }
        });

        nextBtn.setOnClickListener(v -> {
            if (currentIndex[0] < total - 1) {
                currentIndex[0]++;
                renderPage.run();
            }
        });

        // 手势检测：左右滑动整张对比图切换页码；点击素材区进原素材整套大图，点击成品区进成品整套大图
        final android.view.GestureDetector.SimpleOnGestureListener swipeFlingBase =
                new android.view.GestureDetector.SimpleOnGestureListener() {
                    @Override
                    public boolean onFling(android.view.MotionEvent e1, android.view.MotionEvent e2, float velocityX, float velocityY) {
                        if (e1 == null || e2 == null) return false;
                        float diffX = e2.getX() - e1.getX();
                        float diffY = e2.getY() - e1.getY();
                        if (Math.abs(diffX) > Math.abs(diffY) && Math.abs(diffX) > 80 && Math.abs(velocityX) > 150) {
                            if (diffX > 0 && currentIndex[0] > 0) {
                                currentIndex[0]--;
                                renderPage.run();
                                return true;
                            } else if (diffX < 0 && currentIndex[0] < total - 1) {
                                currentIndex[0]++;
                                renderPage.run();
                                return true;
                            }
                        }
                        return false;
                    }
                };

        final android.view.GestureDetector leftGestureDetector = new android.view.GestureDetector(this,
                new android.view.GestureDetector.SimpleOnGestureListener() {
                    @Override
                    public boolean onSingleTapUp(android.view.MotionEvent e) {
                        if (!dialog.isShowing()) return false;
                        List<String> validSources = new ArrayList<>();
                        int mappedIndex = 0;
                        if (work.sourceImages != null) {
                            for (int i = 0; i < work.sourceImages.size(); i++) {
                                String sImg = work.sourceImages.get(i);
                                if (sImg == null || sImg.trim().isEmpty()) continue;
                                if (i == currentIndex[0]) {
                                    mappedIndex = validSources.size();
                                }
                                validSources.add(sImg);
                            }
                        }
                        if (validSources.isEmpty()) {
                            toast("该作品暂无可放大浏览的原素材");
                            return true;
                        }
                        android.graphics.drawable.Drawable d = leftImage.getDrawable();
                        Bitmap currentBm = (d instanceof android.graphics.drawable.BitmapDrawable)
                                ? ((android.graphics.drawable.BitmapDrawable) d).getBitmap() : null;
                        showOnlineImageDialog(work.id, work.title, validSources, mappedIndex, currentBm, true);
                        return true;
                    }
                    @Override
                    public boolean onFling(android.view.MotionEvent e1, android.view.MotionEvent e2, float velocityX, float velocityY) {
                        return swipeFlingBase.onFling(e1, e2, velocityX, velocityY);
                    }
                });

        final android.view.GestureDetector rightGestureDetector = new android.view.GestureDetector(this,
                new android.view.GestureDetector.SimpleOnGestureListener() {
                    @Override
                    public boolean onSingleTapUp(android.view.MotionEvent e) {
                        if (!dialog.isShowing()) return false;
                        android.graphics.drawable.Drawable d = rightImage.getDrawable();
                        Bitmap currentBm = (d instanceof android.graphics.drawable.BitmapDrawable)
                                ? ((android.graphics.drawable.BitmapDrawable) d).getBitmap() : null;
                        showOnlineImageDialog(work.id, work.title, work.images, currentIndex[0], currentBm, false);
                        return true;
                    }
                    @Override
                    public boolean onFling(android.view.MotionEvent e1, android.view.MotionEvent e2, float velocityX, float velocityY) {
                        return swipeFlingBase.onFling(e1, e2, velocityX, velocityY);
                    }
                });

        leftFrame.setOnTouchListener((v, event) -> {
            leftGestureDetector.onTouchEvent(event);
            return true;
        });
        View.OnTouchListener rightTouchListener = (v, event) -> {
            rightGestureDetector.onTouchEvent(event);
            return true;
        };
        rightFrame.setOnTouchListener(rightTouchListener);
        compareContainer.setOnTouchListener(rightTouchListener);

        updateLayoutStructure.run();
        dialog.show();

        // 彻底消除浅色外线框与边缘发光，全屏沉浸呈现
        android.view.Window win = dialog.getWindow();
        if (win != null) {
            win.setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(Color.BLACK));
            win.getDecorView().setBackgroundColor(Color.BLACK);
            win.setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT);
            win.setGravity(Gravity.FILL);
            win.setDimAmount(0f);
            win.clearFlags(android.view.WindowManager.LayoutParams.FLAG_DIM_BEHIND);
            win.setStatusBarColor(Color.BLACK);
            win.setNavigationBarColor(Color.BLACK);
        }
        renderPage.run();
        if (work.hasSourceCompare) {
            onlineClient.fetchCompareSimilarity(work.id, new OnlineGalleryClient.Callback<org.json.JSONObject>() {
                @Override
                public void onSuccess(org.json.JSONObject sim) {
                    if (!dialog.isShowing() || sim == null || !sim.optBoolean("ok", false)) return;
                    cachedSim[0] = sim;
                    applySimBadge.run();
                }
                @Override public void onError(Exception e) {}
            });
        }
    }

    /**
     * Aligns compare status and side-by-side captions to the bitmap's actual FIT_CENTER
     * rectangle, rather than the larger black pane around it.
     */
    private void positionCompareOverlayOnImage(FrameLayout frame, ImageView image,
                                               TextView overlay, boolean belowImage) {
        if (frame == null || image == null || overlay == null) return;
        frame.post(() -> {
            if (overlay.getParent() != frame || overlay.getVisibility() != View.VISIBLE
                    || frame.getWidth() <= 0 || frame.getHeight() <= 0
                    || image.getWidth() <= 0 || image.getHeight() <= 0) {
                return;
            }

            int contentWidth = Math.max(1, image.getWidth()
                    - image.getPaddingLeft() - image.getPaddingRight());
            int contentHeight = Math.max(1, image.getHeight()
                    - image.getPaddingTop() - image.getPaddingBottom());
            android.graphics.drawable.Drawable drawable = image.getDrawable();
            int sourceWidth = drawable == null ? contentWidth : drawable.getIntrinsicWidth();
            int sourceHeight = drawable == null ? contentHeight : drawable.getIntrinsicHeight();
            if (sourceWidth <= 0 || sourceHeight <= 0) {
                sourceWidth = contentWidth;
                sourceHeight = contentHeight;
            }

            float scale = Math.min(contentWidth / (float) sourceWidth,
                    contentHeight / (float) sourceHeight);
            float displayedWidth = sourceWidth * scale;
            float displayedHeight = sourceHeight * scale;
            float imageLeft = image.getLeft() + image.getPaddingLeft()
                    + (contentWidth - displayedWidth) / 2f;
            float imageTop = image.getTop() + image.getPaddingTop()
                    + (contentHeight - displayedHeight) / 2f;
            float imageRight = imageLeft + displayedWidth;
            float imageBottom = imageTop + displayedHeight;

            int maxOverlayWidth = Math.max(1, Math.round(displayedWidth) - dp(8));
            int maxOverlayHeight = Math.max(1, Math.round(displayedHeight) - dp(8));
            if (belowImage) {
                overlay.measure(
                        View.MeasureSpec.makeMeasureSpec(frame.getWidth(), View.MeasureSpec.AT_MOST),
                        View.MeasureSpec.makeMeasureSpec(frame.getHeight(), View.MeasureSpec.AT_MOST));
            } else {
                overlay.setMaxWidth(maxOverlayWidth);
                overlay.setMaxHeight(maxOverlayHeight);
                overlay.setSingleLine(true);
                overlay.setEllipsize(android.text.TextUtils.TruncateAt.END);
                overlay.setTextScaleX(1f);
                overlay.measure(
                        View.MeasureSpec.makeMeasureSpec(maxOverlayWidth, View.MeasureSpec.AT_MOST),
                        View.MeasureSpec.makeMeasureSpec(maxOverlayHeight, View.MeasureSpec.AT_MOST));
                float textWidth = overlay.getPaint().measureText(
                        overlay.getText() == null ? "" : overlay.getText().toString());
                float availableTextWidth = Math.max(1, maxOverlayWidth
                        - overlay.getPaddingLeft() - overlay.getPaddingRight());
                float textScale = textWidth <= 0f ? 1f : Math.min(1f, availableTextWidth / textWidth);
                overlay.setTextScaleX(Math.max(0.65f, textScale));
                overlay.measure(
                        View.MeasureSpec.makeMeasureSpec(maxOverlayWidth, View.MeasureSpec.AT_MOST),
                        View.MeasureSpec.makeMeasureSpec(maxOverlayHeight, View.MeasureSpec.AT_MOST));
            }
            int overlayWidth = overlay.getMeasuredWidth();
            int overlayHeight = overlay.getMeasuredHeight();
            int left;
            int top;
            if (belowImage) {
                left = Math.round((imageLeft + imageRight - overlayWidth) / 2f);
                top = Math.round(imageBottom) + dp(2);
                top = Math.min(top, frame.getHeight() - overlayHeight);
            } else {
                left = Math.round(imageRight) - overlayWidth - dp(4);
                top = Math.round(imageBottom) - overlayHeight - dp(4);
                left = Math.max(left, Math.round(imageLeft) + dp(4));
                top = Math.max(top, Math.round(imageTop) + dp(4));
            }
            left = Math.max(0, Math.min(left, frame.getWidth() - overlayWidth));
            top = Math.max(0, Math.min(top, frame.getHeight() - overlayHeight));

            FrameLayout.LayoutParams params = (FrameLayout.LayoutParams) overlay.getLayoutParams();
            if (params.gravity != (Gravity.TOP | Gravity.START)
                    || params.leftMargin != left || params.topMargin != top
                    || params.rightMargin != 0 || params.bottomMargin != 0) {
                params.gravity = Gravity.TOP | Gravity.START;
                params.setMargins(left, top, 0, 0);
                overlay.setLayoutParams(params);
            }
        });
    }

    /**
     * 列表切换时清掉旧分组未启动的任务，并保留当前列表顶部图像的加载顺序。
     * 正在传输的请求会自然结束；新页面不再排在旧页面的整批请求之后。
     */
    private void resetOnlineThumbScheduler() {
        onlineThumbPending.clear();
        onlineThumbBurst = ONLINE_THUMB_BURST_BUDGET;
        if (onlineClient != null) {
            int canceled = onlineClient.cancelPendingThumbnails();
            if (canceled > 0) {
                Log.i("MainActivity", "discarded stale queued online thumbnails=" + canceled);
            }
        }
    }

    /** 提交一个在线缩略图加载任务：预算内立即执行，超出则入队按节拍渐进放行。 */
    private void scheduleOnlineThumb(Runnable task) {
        if (onlineThumbBurst > 0) {
            onlineThumbBurst--;
            task.run();
            return;
        }
        onlineThumbPending.addLast(task);
        if (onlineThumbPending.size() > 300) {
            onlineThumbPending.pollLast();
        }
        if (!onlineThumbDraining) {
            onlineThumbDraining = true;
            uiHandler.postDelayed(this::drainOnlineThumbs, ONLINE_THUMB_DRAIN_INTERVAL_MS);
        }
    }

    /** 每拍放行少量任务，既不压死线程池，也能在不滚动时把整页图片补完。 */
    private void drainOnlineThumbs() {
        int n = 0;
        while (n < ONLINE_THUMB_DRAIN_STEP && !onlineThumbPending.isEmpty()) {
            Runnable task = onlineThumbPending.pollFirst();
            if (task == null) break;
            task.run();
            n++;
        }
        if (!onlineThumbPending.isEmpty()) {
            uiHandler.postDelayed(this::drainOnlineThumbs, ONLINE_THUMB_DRAIN_INTERVAL_MS);
        } else {
            onlineThumbDraining = false;
        }
    }

    private void showOnlineImageDialog(OnlineWorkEntry work, int imageIndex) {
        showOnlineImageDialog(work.id, work.title, work.images, imageIndex);
    }

    private void showOnlineImageDialog(String workId, String workTitle, List<String> images, int imageIndex) {
        showOnlineImageDialog(workId, workTitle, images, imageIndex, null, false);
    }

    private void showOnlineImageDialog(String workId, String workTitle, List<String> images, int imageIndex, Bitmap initialBitmap) {
        showOnlineImageDialog(workId, workTitle, images, imageIndex, initialBitmap, false);
    }

    private void showOnlineImageDialog(String workId, String workTitle, List<String> images, int imageIndex, Bitmap initialBitmap, boolean isSourceMode) {
        if (images == null || images.isEmpty() || imageIndex < 0 || imageIndex >= images.size()) return;
        OnlineWorkEntry foundVideoWork = null;
        if (!isSourceMode) {
            for (OnlineWorkEntry w : onlineWorks) {
                if (w.id.equals(workId) && w.videoFilename != null && !w.videoFilename.isEmpty()) {
                    foundVideoWork = w;
                    break;
                }
            }
        }
        final OnlineWorkEntry videoWork = foundVideoWork;
        final boolean isVideoCoverMode = videoWork != null;

        final Dialog dialog = new Dialog(this, android.R.style.Theme_Black_NoTitleBar_Fullscreen);
        final List<String> mutableImages = new ArrayList<>(images);
        final int[] currentIndex = new int[]{imageIndex};
        final boolean[] userToggledLive = new boolean[]{false};

        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.BLACK);

        // 1. 核心手势缩放与全屏大图组件 (0ms 秒开 + 双指捏合 + 双击放大 + 左右滑动 + 下滑退出 + Live 动效)
        final ZoomableImageView fullView = new ZoomableImageView(this);
        fullView.setBackgroundColor(Color.BLACK);
        if (initialBitmap != null && !initialBitmap.isRecycled()) {
            fullView.setImageBitmap(initialBitmap);
        }
        root.addView(fullView, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));

        final Runnable[] renderHolder = new Runnable[1];
        final Runnable stepPrev = () -> {
            if (currentIndex[0] > 0) {
                currentIndex[0]--;
                fullView.performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP);
                renderHolder[0].run();
            }
        };
        final Runnable stepNext = () -> {
            if (currentIndex[0] < mutableImages.size() - 1) {
                currentIndex[0]++;
                fullView.performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP);
                renderHolder[0].run();
            }
        };

        final UnifiedPreviewChrome[] chromeHolder = new UnifiedPreviewChrome[1];
        final UnifiedPreviewChrome chrome = new UnifiedPreviewChrome(
                this,
                root,
                isSourceMode,
                new UnifiedPreviewChrome.LiveFrameConsumer() {
                    @Override public void apply(float zoom, float offsetX, float offsetY) {
                        fullView.setLiveOverlay(zoom, offsetX, offsetY);
                    }
                    @Override public void clear() {
                        fullView.clearLiveOverlay();
                    }
                },
                new UnifiedPreviewChrome.Callbacks() {
                    @Override public void onPrev() { stepPrev.run(); }
                    @Override public void onNext() { stepNext.run(); }
                    @Override public void onClose() { dialog.dismiss(); }
                    @Override public void onRetryLoad() { renderHolder[0].run(); }
                    @Override public void onLiveToggled(boolean liveOn) {
                        userToggledLive[0] = true;
                    }
                    @Override public void onAiEdit() {
                        if (isSourceMode) return;
                        int idx = currentIndex[0];
                        if (idx < 0 || idx >= mutableImages.size()) return;
                        String activeFile = mutableImages.get(idx);
                        Bitmap activeBmp = null;
                        if (fullView.getDrawable() instanceof BitmapDrawable) {
                            Bitmap candidate = ((BitmapDrawable) fullView.getDrawable()).getBitmap();
                            if (candidate != null && !candidate.isRecycled()) activeBmp = candidate;
                        }
                        showOnlineAiEditSheet(workId, workTitle, idx + 1, activeFile, activeBmp, (newToken) -> {
                            if (newToken != null && !newToken.isEmpty() && idx < mutableImages.size()) {
                                mutableImages.set(idx, newToken);
                                syncOnlineWorkImageReplaced(workId, mutableImages);
                            }
                            if (dialog.isShowing()) {
                                renderHolder[0].run();
                            }
                        });
                    }
                    @Override public void onDelete() {
                        if (isSourceMode) return;
                        if (mutableImages.size() <= 1) {
                            new AlertDialog.Builder(MainActivity.this, ThemePalette.dialogThemeRes(MainActivity.this))
                                    .setTitle("无法删除单张")
                                    .setMessage("作品至少需保留 1 张图片。如需整套下架，请直接在相册卡片底部点击「删除」按钮。")
                                    .setPositiveButton("我知道了", null)
                                    .show();
                            return;
                        }
                        int curr = currentIndex[0];
                        if (curr < 0 || curr >= mutableImages.size()) return;
                        String targetImg = mutableImages.get(curr);
                        new AlertDialog.Builder(MainActivity.this, ThemePalette.dialogThemeRes(MainActivity.this))
                                .setTitle("删除单张图片")
                                .setMessage("确定要删除第 " + (curr + 1) + " 张图片（" + targetImg + "）吗？\n\n图片将安全备份至垃圾样本库，作品其余图片仍将保留。")
                                .setNegativeButton("取消", null)
                                .setPositiveButton("删除单图", (d, which) -> {
                                    chromeHolder[0].setLoadingStatus(true, true, "删除中…");
                                    onlineClient.deleteImage(workId, targetImg, getDeviceName(), new OnlineGalleryClient.Callback<OnlineGalleryClient.DeleteImageResult>() {
                                        @Override public void onSuccess(OnlineGalleryClient.DeleteImageResult result) {
                                            chromeHolder[0].setLoadingStatus(false, false, "");
                                            if (result != null && result.ok) {
                                                toast("已删除单图: " + targetImg);
                                                mutableImages.remove(targetImg);
                                                if (result.remainingImages != null && !result.remainingImages.isEmpty()) {
                                                    mutableImages.clear();
                                                    mutableImages.addAll(result.remainingImages);
                                                }
                                                syncOnlineWorkImageDeleted(workId, mutableImages);
                                                if (mutableImages.isEmpty()) {
                                                    dialog.dismiss();
                                                } else {
                                                    if (currentIndex[0] >= mutableImages.size()) {
                                                        currentIndex[0] = Math.max(0, mutableImages.size() - 1);
                                                    }
                                                    renderHolder[0].run();
                                                }
                                            } else {
                                                String errMsg = (result != null && result.error != null && !result.error.isEmpty()) ? result.error : "删除失败";
                                                if (result != null && result.remainingImages != null && !result.remainingImages.isEmpty()
                                                        && !result.remainingImages.equals(mutableImages)) {
                                                    mutableImages.clear();
                                                    mutableImages.addAll(result.remainingImages);
                                                    syncOnlineWorkImageDeleted(workId, mutableImages);
                                                    if (currentIndex[0] >= mutableImages.size()) {
                                                        currentIndex[0] = Math.max(0, mutableImages.size() - 1);
                                                    }
                                                    renderHolder[0].run();
                                                    toast("图片列表已同步更新（" + errMsg + "）");
                                                } else {
                                                    toast(errMsg);
                                                }
                                            }
                                        }
                                        @Override public void onError(Exception error) {
                                            chromeHolder[0].setLoadingStatus(false, false, "");
                                            toast("删除请求失败: " + error.getMessage());
                                        }
                                    });
                                })
                                .show();
                    }
                    @Override public void onSave(boolean liveOn) {
                        int curr = currentIndex[0];
                        if (curr < 0 || curr >= mutableImages.size()) return;
                        String targetImg = mutableImages.get(curr);
                        toast(liveOn ? "正在下载原图并保存实况…" : "正在保存原图到相册…");
                        onlineClient.downloadSingleImageFile(workId, targetImg, false, false, null, new OnlineGalleryClient.Callback<java.io.File>() {
                            @Override public void onSuccess(java.io.File file) {
                                UnifiedPreviewChrome.saveImageFileToGallery(MainActivity.this, file, file.getName(), liveOn);
                            }
                            @Override public void onError(Exception e) {
                                toast("原图下载失败：" + e.getMessage());
                            }
                        });
                    }
                    @Override public void onShare(boolean liveOn) {
                        int curr = currentIndex[0];
                        if (curr < 0 || curr >= mutableImages.size()) return;
                        String targetImg = mutableImages.get(curr);
                        if (isVideoCoverMode) {
                            boolean embedCover = getSharedPreferences(PREFS, MODE_PRIVATE)
                                    .getBoolean(PREF_VIDEO_SHARE_EMBED_COVER, true);
                            if (embedCover) {
                                openOrShareOnlineVideo(videoWork, null, true, targetImg);
                            } else {
                                onlineClient.downloadSingleImageFile(workId, targetImg, false, false, null, new OnlineGalleryClient.Callback<java.io.File>() {
                                    @Override public void onSuccess(java.io.File file) {
                                        UnifiedPreviewChrome.saveImageFileToGallery(MainActivity.this, file, file.getName(), false);
                                    }
                                    @Override public void onError(Exception e) {}
                                });
                                openOrShareOnlineVideo(videoWork, null, true, null);
                            }
                            return;
                        }
                        toast(liveOn ? "正在准备实况分享…" : "正在准备高清原图分享…");
                        onlineClient.downloadSingleImageFile(workId, targetImg, false, false, null, new OnlineGalleryClient.Callback<java.io.File>() {
                            @Override public void onSuccess(java.io.File file) {
                                UnifiedPreviewChrome.shareImageFileToSystem(MainActivity.this, file, file.getName(), liveOn);
                            }
                            @Override public void onError(Exception e) {
                                toast("原图下载失败：" + e.getMessage());
                            }
                        });
                    }
                }
        );
        chromeHolder[0] = chrome;

        if (isVideoCoverMode) {
            chrome.setLiveControlsVisible(false);
            chrome.setShareButtonLabel("分享视频");

            Button playBtn = new Button(this);
            playBtn.setStateListAnimator(null);
            playBtn.setElevation(0);
            playBtn.setAllCaps(false);
            playBtn.setText("▶ 播放视频");
            playBtn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
            playBtn.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
            playBtn.setTextColor(Color.WHITE);
            playBtn.setContentDescription("播放视频");
            playBtn.setPadding(dp(22), 0, dp(22), 0);
            playBtn.setBackground(roundWithStroke(Color.argb(190, 16, 20, 24), 22, Color.argb(120, 255, 255, 255)));
            playBtn.setOnClickListener(v -> openOrShareOnlineVideo(videoWork, null, false, null));
            root.addView(playBtn, new FrameLayout.LayoutParams(-2, dp(44), Gravity.CENTER));

            Button embedToggle = new Button(this);
            embedToggle.setStateListAnimator(null);
            embedToggle.setElevation(0);
            embedToggle.setAllCaps(false);
            embedToggle.setIncludeFontPadding(false);
            embedToggle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
            embedToggle.setPadding(dp(14), 0, dp(14), 0);
            final Runnable syncToggle = () -> {
                boolean on = getSharedPreferences(PREFS, MODE_PRIVATE)
                        .getBoolean(PREF_VIDEO_SHARE_EMBED_COVER, true);
                embedToggle.setText(on ? "✓ 分享时封面叠进第1帧" : "○ 分享时存封面到相册 + 发原视频");
                embedToggle.setTextColor(on ? Color.rgb(167, 243, 208) : Color.rgb(226, 232, 240));
                embedToggle.setBackground(roundWithStroke(
                        on ? Color.argb(200, 6, 95, 70) : Color.argb(180, 30, 34, 40),
                        16,
                        on ? Color.argb(150, 52, 211, 153) : Color.argb(90, 255, 255, 255)));
            };
            syncToggle.run();
            embedToggle.setOnClickListener(v -> {
                boolean next = !getSharedPreferences(PREFS, MODE_PRIVATE)
                        .getBoolean(PREF_VIDEO_SHARE_EMBED_COVER, true);
                getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                        .putBoolean(PREF_VIDEO_SHARE_EMBED_COVER, next).apply();
                syncToggle.run();
                toast(next ? "已开启：分享时将当前封面叠进第1帧" : "已切换：分享时自动存封面到相册 + 发原视频");
            });
            int safeBot = Math.max(dp(22), ScreenInsets.getNavigationBarHeight(this) + dp(12));
            FrameLayout.LayoutParams etLp = new FrameLayout.LayoutParams(-2, dp(32), Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
            etLp.bottomMargin = safeBot + dp(56);
            root.addView(embedToggle, etLp);
        }

        fullView.setOnSwipeListener(new ZoomableImageView.OnSwipeListener() {
            @Override public void onSwipeLeft() { stepNext.run(); }
            @Override public void onSwipeRight() { stepPrev.run(); }
        });
        fullView.setOnDismissListener(dialog::dismiss);

        renderHolder[0] = () -> {
            String imageName = mutableImages.get(currentIndex[0]);
            chrome.updateCounter(
                    (isVideoCoverMode ? "封面 " : (isSourceMode ? "素材 P " : "P ")) + (currentIndex[0] + 1) + " / " + mutableImages.size(),
                    currentIndex[0] > 0,
                    currentIndex[0] < mutableImages.size() - 1
            );

            if (!isVideoCoverMode && !userToggledLive[0]) {
                boolean hasLive = false;
                for (OnlineWorkEntry w : onlineWorks) {
                    if (w.id.equals(workId) && w.livePhotos != null) {
                        hasLive = w.livePhotos.containsKey(imageName) && w.livePhotos.get(imageName) != null && !w.livePhotos.get(imageName).isEmpty();
                        break;
                    }
                }
                chrome.setLiveState(hasLive);
            }

            // 1. 先展示缩略图占位 (0 秒白屏)
            String cacheKeyThumb = "online:" + workId + ":" + imageName;
            Bitmap cachedThumb = THUMBNAIL_CACHE.get(cacheKeyThumb);
            if (cachedThumb != null && !cachedThumb.isRecycled()) {
                fullView.setImageBitmap(cachedThumb);
            }

            // 2. 高清原画内存缓存检测
            String cacheKeyFull = "online:full:" + workId + ":" + imageName;
            Bitmap cachedFull = THUMBNAIL_CACHE.get(cacheKeyFull);
            if (cachedFull != null && !cachedFull.isRecycled()) {
                fullView.setImageBitmap(cachedFull);
                chrome.setLoadingStatus(false, false, "");
                prefetchOnlineImages(workId, mutableImages, currentIndex[0]);
                return;
            }

            // 3. 异步拉取 100% 原画
            chrome.setLoadingStatus(true, true, "原图…");
            final int requestIndex = currentIndex[0];

            onlineClient.loadFullImage(workId, imageName, new OnlineGalleryClient.ProgressCallback<Bitmap>() {
                @Override
                public void onProgress(int percent) {
                    if (currentIndex[0] == requestIndex) {
                        chrome.setLoadingStatus(true, true, "原图 " + percent + "%");
                    }
                }

                @Override
                public void onSuccess(Bitmap result) {
                    if (currentIndex[0] >= mutableImages.size() || !mutableImages.get(currentIndex[0]).equals(imageName)) return;
                    if (result != null && !result.isRecycled()) {
                        THUMBNAIL_CACHE.put(cacheKeyFull, result);
                        fullView.setImageBitmap(result);
                        AlphaAnimation fade = new AlphaAnimation(0.7f, 1.0f);
                        fade.setDuration(160);
                        fullView.startAnimation(fade);
                    }
                    chrome.setLoadingStatus(false, false, "");
                }

                @Override
                public void onError(Exception error) {
                    chrome.setLoadingStatus(true, false, "⚠️ 点击重试");
                }
            });

            // 4. 同作品大图后台并发静默预加载
            prefetchOnlineImages(workId, mutableImages, currentIndex[0]);
        };

        dialog.setContentView(root);
        dialog.setOnDismissListener(d -> {
            chrome.stopLive();
            onlinePrefetchVersion++;
        });

        if (dialog.getWindow() != null) {
            dialog.getWindow().setBackgroundDrawable(new ColorDrawable(Color.BLACK));
            dialog.getWindow().setLayout(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT);
        }

        dialog.show();
        renderHolder[0].run();
    }

    interface AiEditConfirmCallback {
        void onConfirmed(String newImageToken, Bitmap editedBitmap);
    }

    private interface AiReplaceTokenCallback {
        void onReplaced(String newImageToken);
    }

    private static int aiDp(Activity host, int dpVal) {
        return Math.round(dpVal * host.getResources().getDisplayMetrics().density);
    }

    private static GradientDrawable aiRound(Activity host, int color, int radiusDp) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(color);
        d.setCornerRadius(aiDp(host, radiusDp));
        return d;
    }

    private static TextView aiText(Activity host, String value, int sp, boolean bold) {
        TextView tv = new TextView(host);
        tv.setText(value);
        tv.setTextSize(sp);
        if (bold) tv.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        return tv;
    }

    private void showOnlineAiEditSheet(
            String workId, String workTitle, int pageIndex, String activeImageToken,
            Bitmap previewOverride, AiReplaceTokenCallback replaceCallback) {
        openSharedAiEditSheet(
                this, onlineClient, getDeviceName(), workId, workTitle, pageIndex,
                activeImageToken, previewOverride,
                (newToken, unusedBmp) -> {
                    if (replaceCallback != null) replaceCallback.onReplaced(newToken);
                });
    }

    private void showOnlineAiEditChat(
            String workId, String workTitle, int pageIndex, String activeImageToken,
            String initialPrompt, AiReplaceTokenCallback replaceCallback) {
        openSharedAiEditChat(
                this, onlineClient, getDeviceName(), workId, workTitle, pageIndex,
                activeImageToken, initialPrompt,
                (newToken, unusedBmp) -> {
                    if (replaceCallback != null) replaceCallback.onReplaced(newToken);
                });
    }

    static void openSharedAiEditSheet(
            Activity host,
            OnlineGalleryClient client,
            String deviceName,
            String workId,
            String workTitle,
            int pageIndex,
            String activeImageToken,
            Bitmap previewOverride,
            AiEditConfirmCallback confirmCallback) {
        final Dialog sheetDlg = new Dialog(host, android.R.style.Theme_Black_NoTitleBar_Fullscreen);
        LinearLayout outer = new LinearLayout(host);
        outer.setOrientation(LinearLayout.VERTICAL);
        outer.setBackgroundColor(Color.rgb(12, 12, 14));
        outer.setGravity(Gravity.BOTTOM);

        // Top current photo preview area: shrunk & centered cleanly in upper-middle space without ghosting
        final int previewTopPad = Math.max(aiDp(host, 24), ScreenInsets.getStatusBarHeight(host) + aiDp(host, 18));
        final int previewSidePad = aiDp(host, 28);
        final int previewBottomPad = aiDp(host, 18);
        FrameLayout previewZone = new FrameLayout(host);
        previewZone.setPadding(previewSidePad, previewTopPad, previewSidePad, previewBottomPad);
        ImageView previewImg = new ImageView(host);
        previewImg.setScaleType(ImageView.ScaleType.FIT_CENTER);
        previewImg.setAdjustViewBounds(true);
        if (Build.VERSION.SDK_INT >= 21) {
            previewImg.setOutlineProvider(new ViewOutlineProvider() {
                @Override public void getOutline(View view, android.graphics.Outline outline) {
                    outline.setRoundRect(0, 0, view.getWidth(), view.getHeight(), aiDp(host, 14));
                }
            });
            previewImg.setClipToOutline(true);
        }
        previewZone.addView(previewImg, new FrameLayout.LayoutParams(-2, -2, Gravity.CENTER));
        outer.addView(previewZone, new LinearLayout.LayoutParams(-1, 0, 1.0f));

        previewImg.setScaleX(1.06f);
        previewImg.setScaleY(1.06f);
        previewImg.setAlpha(0f);
        previewImg.animate().scaleX(1f).scaleY(1f).alpha(1f).setDuration(180).start();

        Bitmap cachedFull = THUMBNAIL_CACHE.get("online:full:" + workId + ":" + activeImageToken);
        boolean hasSharpOverride = previewOverride != null && !previewOverride.isRecycled()
                && Math.max(previewOverride.getWidth(), previewOverride.getHeight()) >= 800;
        if (hasSharpOverride) {
            previewImg.setImageBitmap(previewOverride);
        } else if (cachedFull != null && !cachedFull.isRecycled()) {
            previewImg.setImageBitmap(cachedFull);
        } else {
            Bitmap placeholder = (previewOverride != null && !previewOverride.isRecycled())
                    ? previewOverride
                    : THUMBNAIL_CACHE.get("online:" + workId + ":" + activeImageToken);
            if (placeholder != null && !placeholder.isRecycled()) {
                previewImg.setImageBitmap(placeholder);
            }
            if (!workId.startsWith("__local_ai__:") && !activeImageToken.isEmpty()) {
                client.loadFullImage(workId, activeImageToken, new OnlineGalleryClient.Callback<Bitmap>() {
                    @Override public void onSuccess(Bitmap fullBmp) {
                        if (fullBmp != null && !fullBmp.isRecycled()) {
                            THUMBNAIL_CACHE.put("online:full:" + workId + ":" + activeImageToken, fullBmp);
                            if (sheetDlg.isShowing()) previewImg.setImageBitmap(fullBmp);
                        }
                    }
                    @Override public void onError(Exception e) {
                        if (previewImg.getDrawable() == null) {
                            client.loadThumbnail(workId, activeImageToken, new OnlineGalleryClient.Callback<Bitmap>() {
                                @Override public void onSuccess(Bitmap b) { if (sheetDlg.isShowing() && b != null) previewImg.setImageBitmap(b); }
                                @Override public void onError(Exception ignored) {}
                            });
                        }
                    }
                });
            }
        }

        // Level 2 rounded dark panel (#1C1C1E) wrapped in ScrollView so IME never clips input/send
        final ScrollView sheetScroll = new ScrollView(host);
        sheetScroll.setVerticalScrollBarEnabled(false);
        sheetScroll.setFillViewport(false);
        final LinearLayout sheet = new LinearLayout(host);
        sheet.setOrientation(LinearLayout.VERTICAL);
        sheet.setBackground(aiRound(host, Color.rgb(28, 28, 30), 22));
        final int safeNavBottom = Math.max(aiDp(host, 22), ScreenInsets.getNavigationBarHeight(host) + aiDp(host, 12));
        sheet.setPadding(aiDp(host, 16), aiDp(host, 10), aiDp(host, 16), safeNavBottom);
        sheetScroll.addView(sheet, new FrameLayout.LayoutParams(-1, -2));

        View handle = new View(host);
        handle.setBackground(aiRound(host, Color.rgb(110, 110, 115), 4));
        LinearLayout.LayoutParams hLp = new LinearLayout.LayoutParams(aiDp(host, 36), aiDp(host, 4));
        hLp.gravity = Gravity.CENTER_HORIZONTAL;
        hLp.bottomMargin = aiDp(host, 8);
        sheet.addView(handle, hLp);

        LinearLayout hdr = new LinearLayout(host);
        hdr.setOrientation(LinearLayout.HORIZONTAL);
        hdr.setGravity(Gravity.CENTER_VERTICAL);
        TextView hdrTitle = aiText(host, "✦ AI 修改图片", 15, true);
        hdrTitle.setTextColor(Color.WHITE);
        hdr.addView(hdrTitle, new LinearLayout.LayoutParams(0, -2, 1f));
        Button expandBtn = new Button(host);
        expandBtn.setText("↗ 对话");
        expandBtn.setTextSize(12);
        expandBtn.setTextColor(Color.rgb(141, 186, 255));
        expandBtn.setBackground(aiRound(host, Color.rgb(44, 44, 48), 10));
        expandBtn.setAllCaps(false);
        expandBtn.setPadding(aiDp(host, 10), 0, aiDp(host, 10), 0);
        hdr.addView(expandBtn, new LinearLayout.LayoutParams(-2, aiDp(host, 32)));
        sheet.addView(hdr);

        final TextView routeInfo = aiText(host, "GPT Image · 探测本机路由中… · P" + pageIndex, 11, false);
        routeInfo.setTextColor(Color.rgb(170, 175, 185));
        routeInfo.setPadding(0, aiDp(host, 4), 0, aiDp(host, 8));
        sheet.addView(routeInfo);

        // Preset chips container (scrollable horizontal wrap row)
        HorizontalScrollView chipScroll = new HorizontalScrollView(host);
        chipScroll.setHorizontalScrollBarEnabled(false);
        final LinearLayout chipRow = new LinearLayout(host);
        chipRow.setOrientation(LinearLayout.HORIZONTAL);
        chipScroll.addView(chipRow);
        sheet.addView(chipScroll, new LinearLayout.LayoutParams(-1, -2));

        final EditText promptInput = new EditText(host);
        promptInput.setHint("输入修改要求，或点选上方预设…");
        promptInput.setHintTextColor(Color.rgb(135, 138, 148));
        promptInput.setTextColor(Color.WHITE);
        promptInput.setTextSize(14);
        promptInput.setMinLines(3);
        promptInput.setMaxLines(5);
        promptInput.setGravity(Gravity.TOP | Gravity.START);
        promptInput.setBackground(aiRound(host, Color.rgb(44, 44, 48), 12));
        promptInput.setPadding(aiDp(host, 12), aiDp(host, 10), aiDp(host, 12), aiDp(host, 10));
        LinearLayout.LayoutParams inpLp = new LinearLayout.LayoutParams(-1, -2);
        inpLp.topMargin = aiDp(host, 10);
        sheet.addView(promptInput, inpLp);

        LinearLayout foot = new LinearLayout(host);
        foot.setOrientation(LinearLayout.HORIZONTAL);
        foot.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout.LayoutParams footLp = new LinearLayout.LayoutParams(-1, -2);
        footLp.topMargin = aiDp(host, 10);

        final boolean[] instantSendFlag = {false};
        final Button instantToggle = new Button(host);
        instantToggle.setText("默认单张 · 点击填入");
        instantToggle.setTextSize(11);
        instantToggle.setTextColor(Color.rgb(175, 180, 190));
        instantToggle.setBackground(aiRound(host, Color.rgb(38, 38, 42), 10));
        instantToggle.setAllCaps(false);
        instantToggle.setPadding(aiDp(host, 10), 0, aiDp(host, 10), 0);
        foot.addView(instantToggle, new LinearLayout.LayoutParams(0, aiDp(host, 34), 1f));

        final Button sendBtn = new Button(host);
        sendBtn.setText("发送 ↑");
        sendBtn.setTextSize(13);
        sendBtn.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        sendBtn.setTextColor(Color.WHITE);
        sendBtn.setBackground(aiRound(host, Color.rgb(49, 123, 229), 12));
        sendBtn.setAllCaps(false);
        LinearLayout.LayoutParams sLp = new LinearLayout.LayoutParams(aiDp(host, 92), aiDp(host, 36));
        sLp.leftMargin = aiDp(host, 10);
        foot.addView(sendBtn, sLp);
        sheet.addView(foot, footLp);

        outer.addView(sheetScroll, new LinearLayout.LayoutParams(-1, -2));
        if (Build.VERSION.SDK_INT >= 20) {
            outer.setOnApplyWindowInsetsListener((v, insets) -> {
                int imeBottom = 0;
                int navBottom = ScreenInsets.getNavigationBarHeight(host);
                if (Build.VERSION.SDK_INT >= 30) {
                    android.graphics.Insets imeInsets = insets.getInsets(android.view.WindowInsets.Type.ime());
                    android.graphics.Insets navInsets = insets.getInsets(android.view.WindowInsets.Type.navigationBars());
                    imeBottom = imeInsets.bottom;
                    navBottom = Math.max(navBottom, navInsets.bottom);
                } else {
                    imeBottom = insets.getSystemWindowInsetBottom();
                }
                boolean imeOpen = imeBottom > navBottom + aiDp(host, 40);
                outer.setPadding(0, 0, 0, Math.max(0, imeBottom));
                previewZone.setLayoutParams(new LinearLayout.LayoutParams(-1, 0, 1.0f));
                if (imeOpen) {
                    previewZone.setPadding(aiDp(host, 20), Math.max(aiDp(host, 12), ScreenInsets.getStatusBarHeight(host) + aiDp(host, 6)), aiDp(host, 20), aiDp(host, 8));
                } else {
                    previewZone.setPadding(previewSidePad, previewTopPad, previewSidePad, previewBottomPad);
                }
                sheet.setPadding(aiDp(host, 16), aiDp(host, 10), aiDp(host, 16), imeOpen ? aiDp(host, 10) : safeNavBottom);
                if (imeOpen) {
                    sheetScroll.post(() -> sheetScroll.fullScroll(View.FOCUS_DOWN));
                }
                return insets;
            });
        }
        sheetDlg.setContentView(outer);

        final java.util.Set<String> selectedPrompts = new java.util.LinkedHashSet<>();
        final java.util.Set<String> allPresetPrompts = new java.util.HashSet<>();
        final Runnable[] renderChips = new Runnable[1];
        final org.json.JSONArray[] presetList = {new org.json.JSONArray()};

        Runnable triggerSend = () -> {
            String txt = promptInput.getText().toString().trim();
            if (txt.isEmpty()) {
                Toast.makeText(host, "请先输入修改要求或点击预设", Toast.LENGTH_SHORT).show();
                return;
            }
            sheetDlg.dismiss();
            openSharedAiEditChat(host, client, deviceName, workId, workTitle, pageIndex, activeImageToken, txt, confirmCallback);
        };

        renderChips[0] = () -> {
            chipRow.removeAllViews();
            allPresetPrompts.clear();
            for (int i = 0; i < presetList[0].length(); i++) {
                org.json.JSONObject item = presetList[0].optJSONObject(i);
                if (item != null) {
                    String pt = item.optString("prompt");
                    if (!pt.isEmpty()) allPresetPrompts.add(pt);
                }
            }
            for (int i = 0; i < presetList[0].length(); i++) {
                org.json.JSONObject item = presetList[0].optJSONObject(i);
                if (item == null) continue;
                String pid = item.optString("id");
                String label = item.optString("label");
                String pText = item.optString("prompt");
                boolean isCustom = item.optBoolean("custom", false);
                Button chip = new Button(host);
                chip.setText(label);
                chip.setTextSize(12);
                chip.setAllCaps(false);
                boolean active = selectedPrompts.contains(pText);
                chip.setTextColor(active ? Color.rgb(184, 213, 255) : Color.rgb(235, 235, 240));
                chip.setBackground(aiRound(host, active ? Color.rgb(37, 74, 117) : Color.rgb(48, 48, 52), 10));
                chip.setPadding(aiDp(host, 12), aiDp(host, 4), aiDp(host, 12), aiDp(host, 4));
                LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(-2, aiDp(host, 34));
                clp.rightMargin = aiDp(host, 6);
                chip.setOnClickListener(v -> {
                    String remaining = promptInput.getText().toString();
                    for (String presetPrompt : allPresetPrompts) {
                        if (presetPrompt != null && !presetPrompt.isEmpty()) {
                            remaining = remaining.replace(presetPrompt, "");
                        }
                    }
                    java.util.List<String> manualLines = new java.util.ArrayList<>();
                    for (String line : remaining.split("\\r?\\n")) {
                        if (!line.trim().isEmpty()) {
                            manualLines.add(line);
                        }
                    }
                    if (selectedPrompts.contains(pText)) selectedPrompts.remove(pText);
                    else selectedPrompts.add(pText);
                    java.util.List<String> combined = new java.util.ArrayList<>(selectedPrompts);
                    combined.addAll(manualLines);
                    promptInput.setText(android.text.TextUtils.join("\n", combined));
                    promptInput.setSelection(promptInput.getText().length());
                    renderChips[0].run();
                    if (instantSendFlag[0] && !selectedPrompts.isEmpty()) {
                        triggerSend.run();
                    }
                });
                if (isCustom) {
                    chip.setOnLongClickListener(v -> {
                        new AlertDialog.Builder(host, ThemePalette.dialogThemeRes(host))
                                .setTitle("删除自定义预设「" + label + "」？")
                                .setNegativeButton("取消", null)
                                .setPositiveButton("删除", (d, w) -> {
                                    try {
                                        org.json.JSONObject pay = new org.json.JSONObject();
                                        pay.put("deleteId", pid);
                                        client.saveAiEditPresets(pay, new OnlineGalleryClient.Callback<org.json.JSONObject>() {
                                            @Override public void onSuccess(org.json.JSONObject r) {
                                                presetList[0] = r.optJSONArray("presets") != null ? r.optJSONArray("presets") : new org.json.JSONArray();
                                                renderChips[0].run();
                                            }
                                            @Override public void onError(Exception e) { Toast.makeText(host, "删除失败: " + e.getMessage(), Toast.LENGTH_SHORT).show(); }
                                        });
                                    } catch (Exception ignored) {}
                                }).show();
                        return true;
                    });
                }
                chipRow.addView(chip, clp);
            }
            Button addChip = new Button(host);
            addChip.setText("+ 自定义");
            addChip.setTextSize(12);
            addChip.setAllCaps(false);
            addChip.setTextColor(Color.rgb(141, 186, 255));
            addChip.setBackground(aiRound(host, Color.rgb(38, 42, 52), 10));
            addChip.setPadding(aiDp(host, 12), aiDp(host, 4), aiDp(host, 12), aiDp(host, 4));
            addChip.setOnClickListener(v -> {
                LinearLayout box = new LinearLayout(host);
                box.setOrientation(LinearLayout.VERTICAL);
                box.setPadding(aiDp(host, 20), aiDp(host, 10), aiDp(host, 20), aiDp(host, 4));
                EditText nameEd = new EditText(new android.view.ContextThemeWrapper(host, ThemePalette.dialogThemeRes(host)));
                nameEd.setTextColor(ThemePalette.getTextPrimary(host));
                nameEd.setHintTextColor(ThemePalette.getTextMuted(host));
                nameEd.setHint("预设名称（如：去路人）");
                EditText promptEd = new EditText(new android.view.ContextThemeWrapper(host, ThemePalette.dialogThemeRes(host)));
                promptEd.setTextColor(ThemePalette.getTextPrimary(host));
                promptEd.setHintTextColor(ThemePalette.getTextMuted(host));
                promptEd.setHint("完整修改指令");
                box.addView(nameEd);
                box.addView(promptEd);
                AlertDialog addDlg = new AlertDialog.Builder(host, ThemePalette.dialogThemeRes(host))
                        .setTitle("新增 AI 改图预设（同步电脑）")
                        .setView(box)
                        .setNegativeButton("取消", null)
                        .setPositiveButton("保存", (d, w) -> {
                            String lb = nameEd.getText().toString().trim();
                            String pr = promptEd.getText().toString().trim();
                            if (lb.isEmpty() || pr.isEmpty()) return;
                            try {
                                org.json.JSONObject pay = new org.json.JSONObject();
                                pay.put("label", lb);
                                pay.put("prompt", pr);
                                client.saveAiEditPresets(pay, new OnlineGalleryClient.Callback<org.json.JSONObject>() {
                                    @Override public void onSuccess(org.json.JSONObject r) {
                                        presetList[0] = r.optJSONArray("presets") != null ? r.optJSONArray("presets") : new org.json.JSONArray();
                                        renderChips[0].run();
                                    }
                                    @Override public void onError(Exception e) { Toast.makeText(host, "保存失败: " + e.getMessage(), Toast.LENGTH_SHORT).show(); }
                                });
                            } catch (Exception ignored) {}
                        }).create();
                addDlg.setCanceledOnTouchOutside(false);
                addDlg.show();
            });
            chipRow.addView(addChip, new LinearLayout.LayoutParams(-2, aiDp(host, 34)));
        };

        instantToggle.setOnClickListener(v -> {
            instantSendFlag[0] = !instantSendFlag[0];
            instantToggle.setText(instantSendFlag[0] ? "默认单张 · 单键直发 ✓" : "默认单张 · 点击填入");
            try {
                org.json.JSONObject pay = new org.json.JSONObject();
                pay.put("instantSend", instantSendFlag[0]);
                client.saveAiEditPresets(pay, new OnlineGalleryClient.Callback<org.json.JSONObject>() {
                    @Override public void onSuccess(org.json.JSONObject r) {}
                    @Override public void onError(Exception e) {}
                });
            } catch (Exception ignored) {}
        });

        sendBtn.setOnClickListener(v -> triggerSend.run());
        expandBtn.setOnClickListener(v -> {
            sheetDlg.dismiss();
            openSharedAiEditChat(host, client, deviceName, workId, workTitle, pageIndex, activeImageToken,
                    promptInput.getText().toString().trim(), confirmCallback);
        });
        previewZone.setOnClickListener(v -> sheetDlg.dismiss());

        final Runnable[] loadPresetsHolder = new Runnable[1];
        loadPresetsHolder[0] = () -> {
            routeInfo.setText("GPT Image · 探测本机路由中… · P" + pageIndex);
            routeInfo.setTextColor(Color.rgb(170, 175, 185));
            routeInfo.setOnClickListener(null);
            client.fetchAiEditPresets(new OnlineGalleryClient.Callback<org.json.JSONObject>() {
                @Override public void onSuccess(org.json.JSONObject r) {
                    if (!sheetDlg.isShowing() || r == null) return;
                    presetList[0] = r.optJSONArray("presets") != null ? r.optJSONArray("presets") : new org.json.JSONArray();
                    instantSendFlag[0] = r.optBoolean("instantSend", false);
                    instantToggle.setText(instantSendFlag[0] ? "默认单张 · 单键直发 ✓" : "默认单张 · 点击填入");
                    org.json.JSONObject gw = r.optJSONObject("gateway");
                    String gwStatus = gw != null && gw.optBoolean("online")
                            ? ("GPT Image · " + gw.optString("route") + " · P" + pageIndex)
                            : ("本机网关离线 · P" + pageIndex);
                    routeInfo.setText(gwStatus);
                    routeInfo.setTextColor(Color.rgb(170, 175, 185));
                    routeInfo.setOnClickListener(null);
                    renderChips[0].run();
                }
                @Override public void onError(Exception e) {
                    if (sheetDlg.isShowing()) {
                        routeInfo.setText("无法连接电脑改图服务（点此重试）· " + e.getMessage());
                        routeInfo.setTextColor(Color.rgb(255, 175, 130));
                        routeInfo.setOnClickListener(v -> loadPresetsHolder[0].run());
                    }
                }
            });
        };
        loadPresetsHolder[0].run();

        if (sheetDlg.getWindow() != null) {
            sheetDlg.getWindow().setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
            sheetDlg.getWindow().setLayout(-1, -1);
            sheetDlg.getWindow().setSoftInputMode(android.view.WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
        }
        sheetDlg.show();
    }

    private static Bitmap makeSoftBlurredThumb(Bitmap src) {
        if (src == null || src.isRecycled()) return null;
        try {
            int sw = Math.max(1, src.getWidth());
            int sh = Math.max(1, src.getHeight());
            int maxDim = Math.max(sw, sh);
            int tw = Math.max(12, Math.round(18f * sw / maxDim));
            int th = Math.max(12, Math.round(18f * sh / maxDim));
            Bitmap tiny = Bitmap.createScaledBitmap(src, tw, th, true);
            int bw = Math.max(48, Math.round(112f * sw / maxDim));
            int bh = Math.max(48, Math.round(112f * sh / maxDim));
            Bitmap blurred = Bitmap.createScaledBitmap(tiny, bw, bh, true);
            if (tiny != src && tiny != blurred && !tiny.isRecycled()) tiny.recycle();
            return blurred;
        } catch (Throwable ignored) {
            return null;
        }
    }

    private static String aiEditStageText(double elapsedSec) {
        if (elapsedSec < 4.0) return "正在理解修改要求…";
        if (elapsedSec < 14.0) return "AI 正在重绘画面…";
        if (elapsedSec < 26.0) return "正在雕琢光影细节…";
        return "即将完成，正在精修…";
    }

    static void openSharedAiEditChat(
            Activity host,
            OnlineGalleryClient client,
            String deviceName,
            String workId,
            String workTitle,
            int pageIndex,
            String activeImageToken,
            String initialPrompt,
            AiEditConfirmCallback confirmCallback) {
        final Dialog chatDlg = new Dialog(host, android.R.style.Theme_Black_NoTitleBar_Fullscreen);
        LinearLayout root = new LinearLayout(host);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.rgb(12, 12, 14));
        int chatSafeTop = Math.max(aiDp(host, 28), ScreenInsets.getStatusBarHeight(host) + aiDp(host, 8));
        int chatSafeBottom = Math.max(aiDp(host, 16), ScreenInsets.getNavigationBarHeight(host) + aiDp(host, 12));
        root.setPadding(aiDp(host, 12), chatSafeTop, aiDp(host, 12), chatSafeBottom);

        // Header bar: ‹ back | Title · Pn · Revision | 对比
        LinearLayout top = new LinearLayout(host);
        top.setOrientation(LinearLayout.HORIZONTAL);
        top.setGravity(Gravity.CENTER_VERTICAL);
        Button backBtn = new Button(host);
        backBtn.setText("‹");
        backBtn.setTextSize(20);
        backBtn.setTextColor(Color.WHITE);
        backBtn.setPadding(0, 0, 0, 0);
        backBtn.setIncludeFontPadding(false);
        backBtn.setGravity(Gravity.CENTER);
        backBtn.setBackground(aiRound(host, Color.rgb(36, 36, 40), 10));
        top.addView(backBtn, new LinearLayout.LayoutParams(aiDp(host, 40), aiDp(host, 36)));

        LinearLayout titleCol = new LinearLayout(host);
        titleCol.setOrientation(LinearLayout.VERTICAL);
        titleCol.setPadding(aiDp(host, 10), 0, aiDp(host, 10), 0);
        TextView hdrMain = aiText(host, "AI 图片编辑", 15, true);
        hdrMain.setTextColor(Color.WHITE);
        final TextView hdrSub = aiText(host, workTitle + " · P" + pageIndex + " · 加载会话中…", 11, false);
        hdrSub.setTextColor(Color.rgb(165, 170, 180));
        hdrSub.setSingleLine(true);
        hdrSub.setEllipsize(TextUtils.TruncateAt.END);
        titleCol.addView(hdrMain);
        titleCol.addView(hdrSub);
        top.addView(titleCol, new LinearLayout.LayoutParams(0, -2, 1f));

        final String[] currentActiveToken = {activeImageToken};
        final String[] activeFileName = {""};
        final String[] sessionIdHolder = {""};
        final String[] selectedCandId = {null};
        final org.json.JSONObject[] currentSessionObj = {null};

        Button compareBtn = new Button(host);
        compareBtn.setText("对比");
        compareBtn.setTextSize(12);
        compareBtn.setTextColor(Color.WHITE);
        compareBtn.setBackground(aiRound(host, Color.rgb(38, 38, 42), 10));
        compareBtn.setAllCaps(false);
        top.addView(compareBtn, new LinearLayout.LayoutParams(aiDp(host, 58), aiDp(host, 34)));
        root.addView(top);

        ScrollView scroll = new ScrollView(host);
        final LinearLayout thread = new LinearLayout(host);
        thread.setOrientation(LinearLayout.VERTICAL);
        thread.setPadding(0, aiDp(host, 10), 0, aiDp(host, 10));
        scroll.addView(thread);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));

        // Footer
        LinearLayout footer = new LinearLayout(host);
        footer.setOrientation(LinearLayout.VERTICAL);
        footer.setBackground(aiRound(host, Color.rgb(22, 22, 26), 14));
        footer.setPadding(aiDp(host, 10), aiDp(host, 10), aiDp(host, 10), aiDp(host, 10));

        final EditText followInput = new EditText(host);
        followInput.setHint("继续输入修改要求…");
        followInput.setHintTextColor(Color.rgb(135, 138, 148));
        followInput.setTextColor(Color.WHITE);
        followInput.setTextSize(14);
        followInput.setMinLines(2);
        followInput.setMaxLines(4);
        followInput.setBackground(aiRound(host, Color.rgb(40, 40, 44), 10));
        followInput.setPadding(aiDp(host, 10), aiDp(host, 8), aiDp(host, 10), aiDp(host, 8));
        footer.addView(followInput);

        LinearLayout sendRow = new LinearLayout(host);
        sendRow.setOrientation(LinearLayout.HORIZONTAL);
        sendRow.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout.LayoutParams srLp = new LinearLayout.LayoutParams(-1, -2);
        srLp.topMargin = aiDp(host, 8);
        final TextView taskStatusTv = aiText(host, "单图 · 独立对话", 11, false);
        taskStatusTv.setTextColor(Color.rgb(227, 188, 121));
        sendRow.addView(taskStatusTv, new LinearLayout.LayoutParams(0, -2, 1f));

        final Button sendBtn = new Button(host);
        sendBtn.setText("发送 ↑");
        sendBtn.setTextSize(13);
        sendBtn.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        sendBtn.setTextColor(Color.WHITE);
        sendBtn.setBackground(aiRound(host, Color.rgb(49, 123, 229), 10));
        sendBtn.setAllCaps(false);
        sendRow.addView(sendBtn, new LinearLayout.LayoutParams(aiDp(host, 86), aiDp(host, 36)));
        footer.addView(sendRow, srLp);

        final Button confirmBtn = new Button(host);
        confirmBtn.setText(workId.startsWith("__local_ai__:") ? "确认替换 · 保存本地新版" : "确认替换 · 同步电脑与手机");
        confirmBtn.setTextSize(13);
        confirmBtn.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        confirmBtn.setTextColor(Color.WHITE);
        confirmBtn.setAllCaps(false);
        confirmBtn.setEnabled(false);
        confirmBtn.setAlpha(0.45f);
        confirmBtn.setBackground(aiRound(host, Color.rgb(49, 123, 229), 10));
        LinearLayout.LayoutParams cfLp = new LinearLayout.LayoutParams(-1, aiDp(host, 42));
        cfLp.topMargin = aiDp(host, 8);
        footer.addView(confirmBtn, cfLp);
        root.addView(footer);

        if (Build.VERSION.SDK_INT >= 20) {
            root.setOnApplyWindowInsetsListener((v, insets) -> {
                int bottomInset = 0;
                if (Build.VERSION.SDK_INT >= 30) {
                    android.graphics.Insets ime = insets.getInsets(android.view.WindowInsets.Type.ime());
                    android.graphics.Insets nav = insets.getInsets(android.view.WindowInsets.Type.navigationBars());
                    bottomInset = Math.max(ime.bottom, nav.bottom);
                } else {
                    bottomInset = insets.getSystemWindowInsetBottom();
                }
                root.setPadding(aiDp(host, 12), chatSafeTop, aiDp(host, 12), Math.max(chatSafeBottom, bottomInset + aiDp(host, 8)));
                scroll.post(() -> scroll.fullScroll(View.FOCUS_DOWN));
                return insets;
            });
        }

        chatDlg.setContentView(root);
        if (chatDlg.getWindow() != null) {
            chatDlg.getWindow().setBackgroundDrawable(new ColorDrawable(Color.rgb(12, 12, 14)));
            chatDlg.getWindow().setLayout(-1, -1);
            chatDlg.getWindow().setSoftInputMode(android.view.WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
        }

        final android.os.Handler pollHandler = new android.os.Handler(android.os.Looper.getMainLooper());
        final boolean[] polling = {false};
        final String[] pendingPromptText = {""};
        final double[] activeElapsedSec = {0.0};
        final TextView[] genStageTvRef = {null};
        final TextView[] genTimeTvRef = {null};
        final View[] genBarTrackRef = {null};
        final View[] genBarFillRef = {null};
        final java.util.List<android.animation.Animator> activeGenAnims = new java.util.ArrayList<>();
        final Runnable cancelGenAnims = () -> {
            for (android.animation.Animator a : activeGenAnims) {
                try { a.cancel(); } catch (Throwable ignored) {}
            }
            activeGenAnims.clear();
        };
        final Runnable updateGenProgressUi = () -> {
            double sec = Math.max(0.0, activeElapsedSec[0]);
            if (genStageTvRef[0] != null) {
                genStageTvRef[0].setText(aiEditStageText(sec));
            }
            if (genTimeTvRef[0] != null) {
                genTimeTvRef[0].setText("生成中 · 已用时 " + String.format("%.1fs", sec));
            }
            final double ratio = Math.min(0.92, 0.12 + 0.80 * (1.0 - Math.exp(-sec / 18.0)));
            final View track = genBarTrackRef[0];
            final View fill = genBarFillRef[0];
            if (track != null && fill != null) {
                Runnable applyW = () -> {
                    int tw = track.getWidth();
                    if (tw > 0) {
                        ViewGroup.LayoutParams lp = fill.getLayoutParams();
                        int targetW = Math.max(aiDp(host, 12), (int) Math.round(tw * ratio));
                        if (lp.width != targetW) {
                            lp.width = targetW;
                            fill.setLayoutParams(lp);
                        }
                    }
                };
                if (track.getWidth() > 0) applyW.run();
                else track.post(applyW);
            }
        };
        final Runnable[] renderSession = new Runnable[1];

        Runnable showComparePair = () -> {
            if (selectedCandId[0] == null || sessionIdHolder[0].isEmpty()) {
                Toast.makeText(host, "请先生成或选中一张候选图", Toast.LENGTH_SHORT).show();
                return;
            }
            final Dialog cmpD = new Dialog(host, android.R.style.Theme_Black_NoTitleBar_Fullscreen);
            LinearLayout cl = new LinearLayout(host);
            cl.setOrientation(LinearLayout.VERTICAL);
            cl.setBackgroundColor(Color.BLACK);
            int cmpTopPad = Math.max(aiDp(host, 12), ScreenInsets.getStatusBarHeight(host) + aiDp(host, 8));
            int cmpBotPad = Math.max(aiDp(host, 14), ScreenInsets.getNavigationBarHeight(host) + aiDp(host, 10));
            cl.setPadding(aiDp(host, 12), cmpTopPad, aiDp(host, 12), cmpBotPad);

            // Top bar: title | 上下同框/左右并排 toggle | × close (aligns with OnlineCompareDialog)
            LinearLayout cmpTop = new LinearLayout(host);
            cmpTop.setOrientation(LinearLayout.HORIZONTAL);
            cmpTop.setGravity(Gravity.CENTER_VERTICAL);
            TextView cap = aiText(host, "正式 vs 候选", 12, true);
            cap.setTextColor(Color.WHITE);
            cap.setGravity(Gravity.CENTER);
            cap.setBackground(aiRound(host, Color.rgb(48, 48, 54), 10));
            cap.setPadding(aiDp(host, 12), aiDp(host, 6), aiDp(host, 12), aiDp(host, 6));
            cmpTop.addView(cap, new LinearLayout.LayoutParams(-2, aiDp(host, 34)));

            View spacer = new View(host);
            cmpTop.addView(spacer, new LinearLayout.LayoutParams(0, 1, 1f));

            final boolean[] isHorizontal = {false};
            final Button layoutToggleBtn = new Button(host);
            layoutToggleBtn.setText("上下同框");
            layoutToggleBtn.setTextSize(12);
            layoutToggleBtn.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
            layoutToggleBtn.setTextColor(Color.WHITE);
            layoutToggleBtn.setAllCaps(false);
            layoutToggleBtn.setBackground(aiRound(host, Color.rgb(52, 56, 66), 10));
            layoutToggleBtn.setPadding(aiDp(host, 12), 0, aiDp(host, 12), 0);
            LinearLayout.LayoutParams tLp = new LinearLayout.LayoutParams(-2, aiDp(host, 34));
            tLp.rightMargin = aiDp(host, 8);
            cmpTop.addView(layoutToggleBtn, tLp);

            Button cmpCloseBtn = new Button(host);
            cmpCloseBtn.setText("×");
            cmpCloseBtn.setTextSize(17);
            cmpCloseBtn.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
            cmpCloseBtn.setTextColor(Color.WHITE);
            cmpCloseBtn.setPadding(0, 0, 0, 0);
            cmpCloseBtn.setIncludeFontPadding(false);
            cmpCloseBtn.setBackground(aiRound(host, Color.rgb(56, 56, 62), 17));
            cmpTop.addView(cmpCloseBtn, new LinearLayout.LayoutParams(aiDp(host, 34), aiDp(host, 34)));

            LinearLayout.LayoutParams ctLp = new LinearLayout.LayoutParams(-1, -2);
            ctLp.bottomMargin = aiDp(host, 10);
            cl.addView(cmpTop, ctLp);

            final LinearLayout pairBox = new LinearLayout(host);
            pairBox.setOrientation(LinearLayout.VERTICAL);

            final FrameLayout formalPane = new FrameLayout(host);
            formalPane.setBackground(aiRound(host, Color.rgb(16, 16, 20), 10));
            ImageView topIm = new ImageView(host);
            topIm.setScaleType(ImageView.ScaleType.FIT_CENTER);
            formalPane.addView(topIm, new FrameLayout.LayoutParams(-1, -1));
            TextView formalBadge = aiText(host, "正式原图", 11, true);
            formalBadge.setTextColor(Color.WHITE);
            formalBadge.setBackground(aiRound(host, Color.argb(185, 24, 24, 28), 6));
            formalBadge.setPadding(aiDp(host, 8), aiDp(host, 4), aiDp(host, 8), aiDp(host, 4));
            FrameLayout.LayoutParams fbLp = new FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM | Gravity.START);
            fbLp.setMargins(aiDp(host, 8), aiDp(host, 8), aiDp(host, 8), aiDp(host, 8));
            formalPane.addView(formalBadge, fbLp);

            final FrameLayout candPane = new FrameLayout(host);
            candPane.setBackground(aiRound(host, Color.rgb(16, 16, 20), 10));
            ImageView botIm = new ImageView(host);
            botIm.setScaleType(ImageView.ScaleType.FIT_CENTER);
            candPane.addView(botIm, new FrameLayout.LayoutParams(-1, -1));
            TextView candBadge = aiText(host, "候选图", 11, true);
            candBadge.setTextColor(Color.WHITE);
            candBadge.setBackground(aiRound(host, Color.argb(220, 15, 133, 87), 6));
            candBadge.setPadding(aiDp(host, 8), aiDp(host, 4), aiDp(host, 8), aiDp(host, 4));
            FrameLayout.LayoutParams cbLp = new FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM | Gravity.START);
            cbLp.setMargins(aiDp(host, 8), aiDp(host, 8), aiDp(host, 8), aiDp(host, 8));
            candPane.addView(candBadge, cbLp);

            Runnable applyPairOrientation = () -> {
                boolean h = isHorizontal[0];
                pairBox.setOrientation(h ? LinearLayout.HORIZONTAL : LinearLayout.VERTICAL);
                layoutToggleBtn.setText(h ? "左右并排" : "上下同框");
                LinearLayout.LayoutParams p1 = h
                        ? new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.MATCH_PARENT, 1f)
                        : new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f);
                if (h) p1.rightMargin = aiDp(host, 8); else p1.bottomMargin = aiDp(host, 8);
                LinearLayout.LayoutParams p2 = h
                        ? new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.MATCH_PARENT, 1f)
                        : new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f);
                formalPane.setLayoutParams(p1);
                candPane.setLayoutParams(p2);
            };
            pairBox.addView(formalPane);
            pairBox.addView(candPane);
            applyPairOrientation.run();
            cl.addView(pairBox, new LinearLayout.LayoutParams(-1, 0, 1f));

            layoutToggleBtn.setOnClickListener(v -> {
                isHorizontal[0] = !isHorizontal[0];
                applyPairOrientation.run();
            });
            cmpCloseBtn.setOnClickListener(v -> cmpD.dismiss());

            client.loadFullImage(workId, currentActiveToken[0], new OnlineGalleryClient.ProgressCallback<Bitmap>() {
                @Override public void onProgress(int p) {}
                @Override public void onSuccess(Bitmap b) { if (cmpD.isShowing() && b != null) topIm.setImageBitmap(b); }
                @Override public void onError(Exception e) {}
            });
            client.loadAiEditCandidateBitmap(sessionIdHolder[0], selectedCandId[0], new OnlineGalleryClient.Callback<Bitmap>() {
                @Override public void onSuccess(Bitmap b) { if (cmpD.isShowing() && b != null) botIm.setImageBitmap(b); }
                @Override public void onError(Exception e) {}
            });
            cmpD.setContentView(cl);
            if (cmpD.getWindow() != null) {
                cmpD.getWindow().setBackgroundDrawable(new ColorDrawable(Color.BLACK));
                cmpD.getWindow().setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT);
            }
            cmpD.show();
        };
        compareBtn.setOnClickListener(v -> showComparePair.run());

        renderSession[0] = () -> {
            cancelGenAnims.run();
            genStageTvRef[0] = null;
            genTimeTvRef[0] = null;
            genBarTrackRef[0] = null;
            genBarFillRef[0] = null;
            thread.removeAllViews();
            org.json.JSONObject s = currentSessionObj[0];
            if (s == null) return;
            sessionIdHolder[0] = s.optString("sessionId", "");
            activeFileName[0] = s.optString("activeFile", "");
            hdrSub.setText(workTitle + " · P" + pageIndex + " · " + s.optString("revisionLabel", "正式原版"));
            org.json.JSONArray msgs = s.optJSONArray("messages");
            if (msgs == null || msgs.length() == 0) {
                LinearLayout baseCard = new LinearLayout(host);
                baseCard.setOrientation(LinearLayout.VERTICAL);
                baseCard.setBackground(aiRound(host, Color.rgb(26, 28, 34), 12));
                baseCard.setPadding(aiDp(host, 12), aiDp(host, 10), aiDp(host, 12), aiDp(host, 10));
                String baseLabel = activeFileName[0].isEmpty()
                        ? ("当前正式原图 · P" + pageIndex)
                        : ("当前正式原图 · P" + pageIndex + " · " + activeFileName[0]);
                TextView baseTitle = aiText(host, baseLabel, 12, true);
                baseTitle.setTextColor(Color.rgb(220, 230, 245));
                baseCard.addView(baseTitle);

                final ImageView baseThumb = new ImageView(host);
                baseThumb.setScaleType(ImageView.ScaleType.FIT_CENTER);
                baseThumb.setBackground(aiRound(host, Color.rgb(16, 16, 20), 8));
                LinearLayout.LayoutParams bLp = new LinearLayout.LayoutParams(-1, aiDp(host, 200));
                bLp.topMargin = aiDp(host, 8);
                bLp.bottomMargin = aiDp(host, 8);
                baseCard.addView(baseThumb, bLp);

                String tokenToLoad = !currentActiveToken[0].isEmpty() ? currentActiveToken[0] : activeFileName[0];
                Bitmap cachedFull = THUMBNAIL_CACHE.get("online:full:" + workId + ":" + tokenToLoad);
                Bitmap cachedPrev = cachedFull != null ? cachedFull : THUMBNAIL_CACHE.get("online:" + workId + ":" + tokenToLoad);
                if (cachedPrev != null && !cachedPrev.isRecycled()) {
                    baseThumb.setImageBitmap(cachedPrev);
                } else if (!tokenToLoad.isEmpty()) {
                    client.loadThumbnail(workId, tokenToLoad, new OnlineGalleryClient.Callback<Bitmap>() {
                        @Override public void onSuccess(Bitmap b) {
                            if (chatDlg.isShowing() && b != null && !b.isRecycled()) baseThumb.setImageBitmap(b);
                        }
                        @Override public void onError(Exception e) {}
                    });
                }

                TextView empty = aiText(host, "这是当前生效的正式图片。输入修改要求后发送，未确认替换前不会改动正式版本。", 11, false);
                empty.setTextColor(Color.rgb(160, 166, 178));
                baseCard.addView(empty);
                LinearLayout.LayoutParams cardLp = new LinearLayout.LayoutParams(-1, -2);
                cardLp.bottomMargin = aiDp(host, 8);
                thread.addView(baseCard, cardLp);
            } else {
                for (int i = 0; i < msgs.length(); i++) {
                    org.json.JSONObject m = msgs.optJSONObject(i);
                    if (m == null) continue;
                    String role = m.optString("role");
                    if ("user".equals(role)) {
                        TextView bubble = aiText(host, m.optString("text"), 13, false);
                        bubble.setTextColor(Color.WHITE);
                        bubble.setBackground(aiRound(host, Color.rgb(48, 48, 52), 12));
                        bubble.setPadding(aiDp(host, 12), aiDp(host, 8), aiDp(host, 12), aiDp(host, 8));
                        LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(-2, -2);
                        blp.gravity = Gravity.END;
                        blp.bottomMargin = aiDp(host, 8);
                        thread.addView(bubble, blp);
                    } else if ("assistant".equals(role)) {
                        String cid = m.optString("candidateId");
                        boolean isSel = cid.equals(selectedCandId[0]);
                        LinearLayout card = new LinearLayout(host);
                        card.setOrientation(LinearLayout.VERTICAL);
                        card.setBackground(aiRound(host, isSel ? Color.rgb(34, 52, 78) : Color.rgb(32, 32, 36), 12));
                        card.setPadding(aiDp(host, 10), aiDp(host, 8), aiDp(host, 10), aiDp(host, 8));
                        TextView info = aiText(host, m.optString("text") + (isSel ? "（已选中）" : ""), 12, true);
                        info.setTextColor(Color.rgb(220, 230, 245));
                        card.addView(info);

                        final ImageView thumb = new ImageView(host);
                        thumb.setScaleType(ImageView.ScaleType.FIT_CENTER);
                        LinearLayout.LayoutParams ilp = new LinearLayout.LayoutParams(-1, aiDp(host, 200));
                        ilp.topMargin = aiDp(host, 6);
                        card.addView(thumb, ilp);
                        client.loadAiEditCandidateBitmap(sessionIdHolder[0], cid, new OnlineGalleryClient.Callback<Bitmap>() {
                            @Override public void onSuccess(Bitmap b) { if (chatDlg.isShowing() && b != null) thumb.setImageBitmap(b); }
                            @Override public void onError(Exception e) {}
                        });

                        LinearLayout act = new LinearLayout(host);
                        act.setOrientation(LinearLayout.HORIZONTAL);
                        LinearLayout.LayoutParams alp = new LinearLayout.LayoutParams(-1, -2);
                        alp.topMargin = aiDp(host, 6);
                        Button pickBtn = new Button(host);
                        pickBtn.setText(isSel ? "✓ 已选继续改" : "选中继续改");
                        pickBtn.setTextSize(11);
                        pickBtn.setTextColor(Color.WHITE);
                        pickBtn.setBackground(aiRound(host, Color.rgb(55, 65, 82), 8));
                        pickBtn.setAllCaps(false);
                        pickBtn.setOnClickListener(v -> {
                            selectedCandId[0] = cid;
                            renderSession[0].run();
                            followInput.requestFocus();
                        });
                        Button cmpCBtn = new Button(host);
                        cmpCBtn.setText("与正式版对比");
                        cmpCBtn.setTextSize(11);
                        cmpCBtn.setTextColor(Color.WHITE);
                        cmpCBtn.setBackground(aiRound(host, Color.rgb(52, 52, 58), 8));
                        cmpCBtn.setAllCaps(false);
                        cmpCBtn.setOnClickListener(v -> {
                            selectedCandId[0] = cid;
                            showComparePair.run();
                        });
                        act.addView(pickBtn, new LinearLayout.LayoutParams(0, aiDp(host, 32), 1f));
                        LinearLayout.LayoutParams cp2 = new LinearLayout.LayoutParams(0, aiDp(host, 32), 1f);
                        cp2.leftMargin = aiDp(host, 6);
                        act.addView(cmpCBtn, cp2);
                        card.addView(act, alp);
                        LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(-1, -2);
                        clp.bottomMargin = aiDp(host, 8);
                        thread.addView(card, clp);
                    } else {
                        TextView sysTv = aiText(host, m.optString("text"), 11, false);
                        sysTv.setTextColor(Color.rgb(175, 195, 175));
                        LinearLayout.LayoutParams slp = new LinearLayout.LayoutParams(-1, -2);
                        slp.bottomMargin = aiDp(host, 6);
                        thread.addView(sysTv, slp);
                    }
                }
            }
            if (polling[0]) {
                String lastUserText = "";
                if (msgs != null && msgs.length() > 0) {
                    org.json.JSONObject lastM = msgs.optJSONObject(msgs.length() - 1);
                    if (lastM != null && "user".equals(lastM.optString("role"))) {
                        lastUserText = lastM.optString("text");
                    }
                }
                if (!pendingPromptText[0].isEmpty() && !pendingPromptText[0].equals(lastUserText)) {
                    TextView optBubble = aiText(host, pendingPromptText[0], 13, false);
                    optBubble.setTextColor(Color.WHITE);
                    optBubble.setBackground(aiRound(host, Color.rgb(48, 48, 52), 12));
                    optBubble.setPadding(aiDp(host, 12), aiDp(host, 8), aiDp(host, 12), aiDp(host, 8));
                    LinearLayout.LayoutParams oblp = new LinearLayout.LayoutParams(-2, -2);
                    oblp.gravity = Gravity.END;
                    oblp.bottomMargin = aiDp(host, 8);
                    thread.addView(optBubble, oblp);
                }

                LinearLayout genCard = new LinearLayout(host);
                genCard.setOrientation(LinearLayout.HORIZONTAL);
                genCard.setGravity(Gravity.CENTER_VERTICAL);
                genCard.setBackground(aiRound(host, Color.rgb(26, 31, 42), 12));
                genCard.setPadding(aiDp(host, 10), aiDp(host, 10), aiDp(host, 10), aiDp(host, 10));

                FrameLayout previewBox = new FrameLayout(host);
                previewBox.setBackground(aiRound(host, Color.rgb(18, 22, 30), 10));
                previewBox.setClipToOutline(true);

                final ImageView blurIv = new ImageView(host);
                blurIv.setScaleType(ImageView.ScaleType.CENTER_CROP);
                previewBox.addView(blurIv, new FrameLayout.LayoutParams(-1, -1));

                String baseCand = selectedCandId[0];
                if (baseCand != null && !baseCand.isEmpty() && !sessionIdHolder[0].isEmpty()) {
                    client.loadAiEditCandidateBitmap(sessionIdHolder[0], baseCand, new OnlineGalleryClient.Callback<Bitmap>() {
                        @Override public void onSuccess(Bitmap b) {
                            Bitmap blurred = makeSoftBlurredThumb(b);
                            if (chatDlg.isShowing() && blurred != null) blurIv.setImageBitmap(blurred);
                        }
                        @Override public void onError(Exception e) {}
                    });
                } else {
                    String tokenToLoad = !currentActiveToken[0].isEmpty() ? currentActiveToken[0] : activeFileName[0];
                    Bitmap cachedFull = THUMBNAIL_CACHE.get("online:full:" + workId + ":" + tokenToLoad);
                    Bitmap cachedPrev = cachedFull != null ? cachedFull : THUMBNAIL_CACHE.get("online:" + workId + ":" + tokenToLoad);
                    Bitmap blurred = makeSoftBlurredThumb(cachedPrev);
                    if (blurred != null) {
                        blurIv.setImageBitmap(blurred);
                    } else if (!tokenToLoad.isEmpty()) {
                        client.loadThumbnail(workId, tokenToLoad, new OnlineGalleryClient.Callback<Bitmap>() {
                            @Override public void onSuccess(Bitmap b) {
                                Bitmap bl = makeSoftBlurredThumb(b);
                                if (chatDlg.isShowing() && bl != null) blurIv.setImageBitmap(bl);
                            }
                            @Override public void onError(Exception e) {}
                        });
                    }
                }

                View scrim = new View(host);
                scrim.setBackgroundColor(Color.argb(72, 10, 14, 22));
                previewBox.addView(scrim, new FrameLayout.LayoutParams(-1, -1));

                View shimmer = new View(host);
                shimmer.setBackground(new GradientDrawable(
                        GradientDrawable.Orientation.LEFT_RIGHT,
                        new int[]{0x00FFFFFF, 0x48FFFFFF, 0x00FFFFFF}));
                previewBox.addView(shimmer, new FrameLayout.LayoutParams(aiDp(host, 38), -1));
                android.animation.ObjectAnimator shimmerAnim = android.animation.ObjectAnimator.ofFloat(
                        shimmer, "translationX", -aiDp(host, 68), aiDp(host, 96));
                shimmerAnim.setDuration(1400);
                shimmerAnim.setRepeatCount(ValueAnimator.INFINITE);
                shimmerAnim.setRepeatMode(ValueAnimator.RESTART);
                shimmerAnim.setInterpolator(new android.view.animation.LinearInterpolator());
                activeGenAnims.add(shimmerAnim);
                shimmerAnim.start();

                android.widget.ProgressBar spinner = new android.widget.ProgressBar(host);
                spinner.setIndeterminate(true);
                spinner.setIndeterminateTintList(ColorStateList.valueOf(Color.WHITE));
                previewBox.addView(spinner, new FrameLayout.LayoutParams(aiDp(host, 24), aiDp(host, 24), Gravity.CENTER));
                genCard.addView(previewBox, new LinearLayout.LayoutParams(aiDp(host, 68), aiDp(host, 88)));

                LinearLayout infoCol = new LinearLayout(host);
                infoCol.setOrientation(LinearLayout.VERTICAL);
                LinearLayout.LayoutParams icLp = new LinearLayout.LayoutParams(0, -2, 1f);
                icLp.leftMargin = aiDp(host, 12);

                TextView stageTv = aiText(host, aiEditStageText(activeElapsedSec[0]), 13, true);
                stageTv.setTextColor(Color.WHITE);
                genStageTvRef[0] = stageTv;
                infoCol.addView(stageTv);

                TextView timeTv = aiText(host, "生成中 · 已用时 " + String.format("%.1fs", Math.max(0.0, activeElapsedSec[0])), 11, false);
                timeTv.setTextColor(Color.rgb(156, 168, 188));
                LinearLayout.LayoutParams ttLp = new LinearLayout.LayoutParams(-1, -2);
                ttLp.topMargin = aiDp(host, 3);
                infoCol.addView(timeTv, ttLp);
                genTimeTvRef[0] = timeTv;

                TextView hintTv = aiText(host, "完成后自动展示高清预览，未确认前原图不变", 11, false);
                hintTv.setTextColor(Color.rgb(122, 134, 152));
                LinearLayout.LayoutParams htLp = new LinearLayout.LayoutParams(-1, -2);
                htLp.topMargin = aiDp(host, 2);
                infoCol.addView(hintTv, htLp);

                FrameLayout barTrack = new FrameLayout(host);
                barTrack.setBackground(aiRound(host, Color.rgb(42, 52, 70), 2));
                View barFill = new View(host);
                barFill.setBackground(aiRound(host, Color.rgb(59, 130, 246), 2));
                barTrack.addView(barFill, new FrameLayout.LayoutParams(aiDp(host, 16), -1));
                LinearLayout.LayoutParams btLp = new LinearLayout.LayoutParams(-1, aiDp(host, 4));
                btLp.topMargin = aiDp(host, 8);
                infoCol.addView(barTrack, btLp);
                genBarTrackRef[0] = barTrack;
                genBarFillRef[0] = barFill;

                genCard.addView(infoCol, icLp);
                LinearLayout.LayoutParams gcLp = new LinearLayout.LayoutParams(-1, -2);
                gcLp.bottomMargin = aiDp(host, 8);
                thread.addView(genCard, gcLp);
                updateGenProgressUi.run();
            }
            boolean canConfirm = selectedCandId[0] != null && !selectedCandId[0].isEmpty() && !polling[0];
            confirmBtn.setEnabled(canConfirm);
            confirmBtn.setAlpha(canConfirm ? 1f : 0.45f);
            scroll.post(() -> scroll.fullScroll(View.FOCUS_DOWN));
        };

        Runnable[] startPoll = new Runnable[1];
        final String[] activeTaskId = {""};
        startPoll[0] = () -> {
            if (!chatDlg.isShowing() || activeTaskId[0].isEmpty()) return;
            client.pollAiEditTask(activeTaskId[0], new OnlineGalleryClient.Callback<org.json.JSONObject>() {
                @Override public void onSuccess(org.json.JSONObject t) {
                    if (!chatDlg.isShowing() || t == null) return;
                    String st = t.optString("status");
                    double sec = t.optDouble("elapsedSec", 0.0);
                    if ("queued".equals(st) || "running".equals(st)) {
                        activeElapsedSec[0] = sec;
                        updateGenProgressUi.run();
                        taskStatusTv.setText("Magpie 免费生成中… 已用时 " + String.format("%.1fs", sec));
                        pollHandler.postDelayed(startPoll[0], 1200);
                    } else {
                        polling[0] = false;
                        pendingPromptText[0] = "";
                        sendBtn.setEnabled(true);
                        if ("done".equals(st)) {
                            if (!t.isNull("candidateId")) {
                                selectedCandId[0] = t.optString("candidateId", selectedCandId[0]);
                            }
                            taskStatusTv.setText("已生成候选图（" + String.format("%.1fs", sec) + "），未确认前正式图不变");
                        } else {
                            taskStatusTv.setText("生成失败：" + (t.isNull("error") ? "未知错误" : t.optString("error")));
                        }
                        client.fetchAiEditSession(workId, pageIndex, new OnlineGalleryClient.Callback<org.json.JSONObject>() {
                            @Override public void onSuccess(org.json.JSONObject s) {
                                currentSessionObj[0] = s;
                                if (selectedCandId[0] == null && s != null && !s.isNull("selectedCandidateId")) {
                                    selectedCandId[0] = s.optString("selectedCandidateId", null);
                                }
                                renderSession[0].run();
                            }
                            @Override public void onError(Exception e) {}
                        });
                    }
                }
                @Override public void onError(Exception e) {
                    if (chatDlg.isShowing()) {
                        polling[0] = false;
                        pendingPromptText[0] = "";
                        sendBtn.setEnabled(true);
                        boolean hasCand = selectedCandId[0] != null && !selectedCandId[0].isEmpty();
                        confirmBtn.setEnabled(hasCand);
                        confirmBtn.setAlpha(hasCand ? 1f : 0.45f);
                        taskStatusTv.setText("轮询出错：" + e.getMessage());
                        renderSession[0].run();
                    }
                }
            });
        };

        Runnable dispatchPrompt = () -> {
            String ptxt = followInput.getText().toString().trim();
            if (ptxt.isEmpty()) {
                Toast.makeText(host, "请输入修改要求", Toast.LENGTH_SHORT).show();
                return;
            }
            followInput.setText("");
            pendingPromptText[0] = ptxt;
            activeElapsedSec[0] = 0.0;
            polling[0] = true;
            sendBtn.setEnabled(false);
            confirmBtn.setEnabled(false);
            confirmBtn.setAlpha(0.45f);
            taskStatusTv.setText("正在提交修改任务…");
            renderSession[0].run();
            client.startAiEditGenerate(workId, pageIndex, ptxt, selectedCandId[0], deviceName, new OnlineGalleryClient.Callback<org.json.JSONObject>() {
                @Override public void onSuccess(org.json.JSONObject t) {
                    if (!chatDlg.isShowing() || t == null) return;
                    activeTaskId[0] = t.optString("taskId", "");
                    taskStatusTv.setText("Magpie 免费生成中…");
                    pollHandler.postDelayed(startPoll[0], 900);
                }
                @Override public void onError(Exception e) {
                    polling[0] = false;
                    pendingPromptText[0] = "";
                    sendBtn.setEnabled(true);
                    boolean hasCand = selectedCandId[0] != null && !selectedCandId[0].isEmpty();
                    confirmBtn.setEnabled(hasCand);
                    confirmBtn.setAlpha(hasCand ? 1f : 0.45f);
                    String friendlyMsg = OnlineGalleryClient.formatAiEditErrorMessage(e);
                    taskStatusTv.setText(friendlyMsg);
                    renderSession[0].run();
                    Toast.makeText(host, friendlyMsg, Toast.LENGTH_LONG).show();
                }
            });
        };
        sendBtn.setOnClickListener(v -> dispatchPrompt.run());

        confirmBtn.setOnClickListener(v -> {
            if (selectedCandId[0] == null || selectedCandId[0].isEmpty()) return;
            final boolean isLocalStaging = workId.startsWith("__local_ai__:");
            new AlertDialog.Builder(host, ThemePalette.dialogThemeRes(host))
                    .setTitle(isLocalStaging ? "确认保存 AI 改图" : "确认替换正式图片")
                    .setMessage(isLocalStaging
                            ? "确认使用当前候选图作为修改后的新版图片并保存回本地吗？"
                            : "确认使用当前候选图替换第 " + pageIndex + " 页吗？\n\n电脑端将保留历史备份并按「（修改版N）」递增命名，不改变其余页与文案。")
                    .setNegativeButton("取消", null)
                    .setPositiveButton("确认替换", (d, w) -> {
                        confirmBtn.setEnabled(false);
                        taskStatusTv.setText(isLocalStaging ? "正在拉回高清成品…" : "正在同步替换电脑正式版…");
                        final String pickedCandId = selectedCandId[0];
                        final String curSessId = sessionIdHolder[0];
                        client.confirmAiEditReplace(workId, pageIndex, pickedCandId, activeFileName[0], deviceName, new OnlineGalleryClient.Callback<org.json.JSONObject>() {
                            @Override public void onSuccess(org.json.JSONObject res) {
                                if (res == null || !res.optBoolean("ok", false)) {
                                    Toast.makeText(host, "替换失败: " + (res != null ? res.optString("error") : ""), Toast.LENGTH_SHORT).show();
                                    confirmBtn.setEnabled(true);
                                    return;
                                }
                                String newToken = res.optString("newImageToken", "");
                                String newFileOnly = res.optString("newFile", "");
                                String oldToken = currentActiveToken[0];
                                String oldFile = activeFileName[0];
                                currentActiveToken[0] = newToken;
                                THUMBNAIL_CACHE.remove("online:" + workId + ":" + oldToken);
                                THUMBNAIL_CACHE.remove("online:full:" + workId + ":" + oldToken);
                                THUMBNAIL_CACHE.remove("online:" + workId + ":" + oldFile);
                                THUMBNAIL_CACHE.remove("online:full:" + workId + ":" + oldFile);
                                THUMBNAIL_CACHE.evictAll();
                                client.invalidateImageDiskCache(workId, oldToken);
                                client.invalidateImageDiskCache(workId, oldFile);
                                if (!newToken.isEmpty()) client.invalidateImageDiskCache(workId, newToken);
                                if (!newFileOnly.isEmpty()) client.invalidateImageDiskCache(workId, newFileOnly);
                                if (isLocalStaging && confirmCallback != null) {
                                    client.loadAiEditCandidateBitmap(curSessId, pickedCandId, new OnlineGalleryClient.Callback<Bitmap>() {
                                        @Override public void onSuccess(Bitmap editedBmp) {
                                            confirmCallback.onConfirmed(newToken, editedBmp);
                                            chatDlg.dismiss();
                                        }
                                        @Override public void onError(Exception e) {
                                            Toast.makeText(host, "拉回成品失败: " + e.getMessage(), Toast.LENGTH_SHORT).show();
                                            confirmBtn.setEnabled(true);
                                        }
                                    });
                                    return;
                                }
                                Toast.makeText(host, "已确认替换：" + res.optString("newFile") + "（" + res.optString("revisionLabel") + "）", Toast.LENGTH_SHORT).show();
                                if (confirmCallback != null) confirmCallback.onConfirmed(newToken, null);
                                chatDlg.dismiss();
                            }
                            @Override public void onError(Exception e) {
                                String msg = OnlineGalleryClient.formatAiEditErrorMessage(e);
                                taskStatusTv.setText(msg);
                                Toast.makeText(host, "确认替换失败: " + msg, Toast.LENGTH_SHORT).show();
                                confirmBtn.setEnabled(true);
                            }
                        });
                    }).show();
        });

        backBtn.setOnClickListener(v -> chatDlg.dismiss());
        chatDlg.setOnDismissListener(d -> {
            cancelGenAnims.run();
            pollHandler.removeCallbacksAndMessages(null);
        });
        chatDlg.show();

        client.fetchAiEditSession(workId, pageIndex, new OnlineGalleryClient.Callback<org.json.JSONObject>() {
            @Override public void onSuccess(org.json.JSONObject s) {
                if (!chatDlg.isShowing() || s == null) return;
                currentSessionObj[0] = s;
                String sel = s.isNull("selectedCandidateId") ? "" : s.optString("selectedCandidateId", "");
                selectedCandId[0] = sel.isEmpty() ? null : sel;
                String runningTask = s.isNull("activeTaskId") ? "" : s.optString("activeTaskId", "");
                if (!runningTask.isEmpty()) {
                    activeTaskId[0] = runningTask;
                    activeElapsedSec[0] = 0.0;
                    polling[0] = true;
                    sendBtn.setEnabled(false);
                    renderSession[0].run();
                    pollHandler.postDelayed(startPoll[0], 600);
                } else {
                    renderSession[0].run();
                    if (initialPrompt != null && !initialPrompt.isEmpty()) {
                        followInput.setText(initialPrompt);
                        dispatchPrompt.run();
                    }
                }
            }
            @Override public void onError(Exception e) {
                if (chatDlg.isShowing()) hdrSub.setText("会话加载失败：" + e.getMessage());
            }
        });
    }

    private void prefetchOnlineImages(String workId, List<String> images, int centerIndex) {
        if (images == null || images.size() <= 1) return;
        final int prefetchVersion = ++onlinePrefetchVersion;

        THUMBNAIL_EXECUTOR.execute(() -> {
            try {
                android.os.Process.setThreadPriority(android.os.Process.THREAD_PRIORITY_BACKGROUND);
            } catch (Throwable ignored) {}

            if (prefetchVersion != onlinePrefetchVersion) return;

            // 计算相邻前后顺序（centerIndex+1, centerIndex-1, centerIndex+2, centerIndex-2...）
            List<Integer> orderedIndices = new ArrayList<>();
            int step = 1;
            while (orderedIndices.size() < images.size() - 1) {
                int next = centerIndex + step;
                if (next < images.size() && next >= 0 && !orderedIndices.contains(next) && next != centerIndex) {
                    orderedIndices.add(next);
                }
                int prev = centerIndex - step;
                if (prev >= 0 && prev < images.size() && !orderedIndices.contains(prev) && prev != centerIndex) {
                    orderedIndices.add(prev);
                }
                step++;
                if (step > images.size()) break;
            }

            // 1. 优先并发拉取剩余图片的缩略图，0秒充盈缩略图缓存
            for (int idx : orderedIndices) {
                if (prefetchVersion != onlinePrefetchVersion) return;
                String imgName = images.get(idx);
                String thumbKey = "online:" + workId + ":" + imgName;
                if (THUMBNAIL_CACHE.get(thumbKey) == null) {
                    onlineClient.loadThumbnail(workId, imgName, new OnlineGalleryClient.Callback<Bitmap>() {
                        @Override
                        public void onSuccess(Bitmap result) {
                            if (result != null && !result.isRecycled()) {
                                THUMBNAIL_CACHE.put(thumbKey, result);
                            }
                        }

                        @Override
                        public void onError(Exception error) {}
                    });
                }
            }

            // 2. 按相邻前后优先顺序逐张预加载 100% 高清原图进 THUMBNAIL_CACHE
            prefetchFullImagesSequentially(workId, images, orderedIndices, 0, prefetchVersion);
        });
    }

    private void prefetchFullImagesSequentially(String workId, List<String> images, List<Integer> indices, int pointer, int prefetchVersion) {
        if (pointer >= indices.size()) return;
        if (prefetchVersion != onlinePrefetchVersion) return;

        int idx = indices.get(pointer);
        String imgName = images.get(idx);
        String fullKey = "online:full:" + workId + ":" + imgName;

        if (THUMBNAIL_CACHE.get(fullKey) != null) {
            prefetchFullImagesSequentially(workId, images, indices, pointer + 1, prefetchVersion);
            return;
        }

        onlineClient.loadFullImage(workId, imgName, new OnlineGalleryClient.Callback<Bitmap>() {
            @Override
            public void onSuccess(Bitmap result) {
                if (result != null && !result.isRecycled()) {
                    THUMBNAIL_CACHE.put(fullKey, result);
                }
                if (prefetchVersion == onlinePrefetchVersion) {
                    THUMBNAIL_EXECUTOR.execute(() ->
                            prefetchFullImagesSequentially(workId, images, indices, pointer + 1, prefetchVersion)
                    );
                }
            }

            @Override
            public void onError(Exception error) {
                if (prefetchVersion == onlinePrefetchVersion) {
                    THUMBNAIL_EXECUTOR.execute(() ->
                            prefetchFullImagesSequentially(workId, images, indices, pointer + 1, prefetchVersion)
                    );
                }
            }
        });
    }

    private final java.util.Map<String, Long> recentLocalUseAtMs = new java.util.concurrent.ConcurrentHashMap<>();
    private final java.util.Set<String> retriedPendingUseIds = java.util.Collections.newSetFromMap(new java.util.concurrent.ConcurrentHashMap<>());

    private java.util.Set<String> getPendingUseSyncIds() {
        SharedPreferences sp = getSharedPreferences("online_pending_use_sync", Context.MODE_PRIVATE);
        return new java.util.HashSet<>(sp.getAll().keySet());
    }

    private String getPendingUseSyncVersion(String workId) {
        if (workId == null || workId.isEmpty()) return "";
        SharedPreferences sp = getSharedPreferences("online_pending_use_sync", Context.MODE_PRIVATE);
        return sp.getString(workId, "");
    }

    private void markPendingUseSync(String workId, String versionTag) {
        if (workId == null || workId.isEmpty()) return;
        SharedPreferences sp = getSharedPreferences("online_pending_use_sync", Context.MODE_PRIVATE);
        sp.edit().putString(workId, versionTag == null ? "" : versionTag.trim()).apply();
    }

    private void clearPendingUseSync(String workId) {
        if (workId == null || workId.isEmpty()) return;
        retriedPendingUseIds.remove(workId);
        SharedPreferences sp = getSharedPreferences("online_pending_use_sync", Context.MODE_PRIVATE);
        SharedPreferences.Editor editor = sp.edit().remove(workId);
        if (workId.contains("__link_")) {
            String baseId = workId.split("__link_")[0];
            retriedPendingUseIds.remove(baseId);
            editor.remove(baseId);
        }
        editor.apply();
    }

    private void retryPendingUseSync(String workId) {
        if (workId == null || workId.isEmpty() || onlineClient == null) return;
        if (!retriedPendingUseIds.add(workId)) return;
        String versionTag = getPendingUseSyncVersion(workId);
        if (versionTag.isEmpty()) versionTag = "小红书";
        final String finalTag = versionTag;
        final String dispatchTag = getDeviceName() + "(" + finalTag + ")";
        onlineClient.recordUse(workId, getDeviceName(), finalTag, 0L, finalTag, new OnlineGalleryClient.Callback<OnlineGalleryClient.UseResult>() {
            @Override
            public void onSuccess(OnlineGalleryClient.UseResult result) {
                if (result != null && result.ok) {
                    clearPendingUseSync(workId);
                    updateOnlineWorkUseCount(workId, result.useCount, result.remainingUses, dispatchTag,
                            result.firstSharedAtMs, result.expireAtMs, result.originDevice);
                }
            }

            @Override
            public void onError(Exception error) {
                retriedPendingUseIds.remove(workId);
            }
        });
    }

    private java.util.Set<String> getLocalDispatchedVersions(String workId) {
        if (workId == null || workId.isEmpty()) return Collections.emptySet();
        SharedPreferences sp = getSharedPreferences("online_dispatched_versions", Context.MODE_PRIVATE);
        return sp.getStringSet(workId, Collections.emptySet());
    }

    private void recordLocalDispatchedVersion(String workId, String versionTag) {
        if (workId == null || workId.isEmpty() || versionTag == null || versionTag.trim().isEmpty()) return;
        recentLocalUseAtMs.put(workId, System.currentTimeMillis());
        SharedPreferences sp = getSharedPreferences("online_dispatched_versions", Context.MODE_PRIVATE);
        java.util.Set<String> set = new java.util.HashSet<>(sp.getStringSet(workId, Collections.emptySet()));
        set.add(versionTag.trim());
        sp.edit().putStringSet(workId, set).apply();
    }

    private void clearLocalDispatchedVersions(String workId) {
        if (workId == null || workId.isEmpty()) return;
        recentLocalUseAtMs.remove(workId);
        SharedPreferences sp = getSharedPreferences("online_dispatched_versions", Context.MODE_PRIVATE);
        SharedPreferences.Editor editor = sp.edit().remove(workId);
        if (workId.contains("__link_")) {
            String baseId = workId.split("__link_")[0];
            recentLocalUseAtMs.remove(baseId);
            editor.remove(baseId);
        }
        editor.apply();
    }

    private void optimisticMarkWorkUsedAndTop(String workId, String dispatchTag, String versionTag, String destination) {
        // 1. 累计该分类的使用热度（让分类 Tab 智能靠前）
        incrementOnlineCategoryUsageCount(destination);

        // DSH-137: 本地持久化记录已使用的文案版本标签，确保任何刷新对勾 ✓ 永不丢失
        recordLocalDispatchedVersion(workId, versionTag);

        // 2. 本地生命周期打标（只记录使用状态，不启动自动隐藏倒计时）
        for (OnlineWorkEntry w : onlineWorks) {
            if (w.id.equals(workId)) {
                OnlineWorkLifecycle.markUsed(this, w, System.currentTimeMillis());
                break;
            }
        }

        // 3. 内存原子更新数据：useCount += 1，记录 dispatchTag，并将该作品移至最顶端（index 0 置顶）
        OnlineWorkEntry updatedEntry = null;
        int foundIndex = -1;
        for (int i = 0; i < onlineWorks.size(); i++) {
            OnlineWorkEntry old = onlineWorks.get(i);
            if (old.id.equals(workId)) {
                foundIndex = i;
                List<String> newDispatched = new ArrayList<>(old.dispatchedTo);
                if (dispatchTag != null && !newDispatched.contains(dispatchTag)) {
                    newDispatched.add(dispatchTag);
                }
                List<String> newVers = new ArrayList<>(old.dispatchedVersions);
                if (versionTag != null && !newVers.contains(versionTag)) {
                    newVers.add(versionTag);
                }
                int newCount = old.useCount + 1;
                int remaining = Math.max(0, old.remainingUses - 1);
                long nowMs = System.currentTimeMillis();
                long firstShared = old.firstSharedAtMs > 0 ? old.firstSharedAtMs : nowMs;
                long exp = 0L;
                updatedEntry = new OnlineWorkEntry(
                        old.id, old.title, old.destination, old.stage,
                        newCount, old.maxUses, true, remaining,
                        newCount >= 2 ? "已发送" : "已发1次",
                        old.images, old.imageCount, old.copyText, old.hasCopyText,
                        newDispatched, nowMs, old.garbage, old.garbageRemark,
                        old.path, firstShared, exp, nowMs, getDeviceName(), newVers,
                        old.season, old.flowType, old.tags, old.sourceImages, old.sourceNames,
                        old.hasSourceCompare, old.maxSimilarity, old.similarityTag,
                        old.pipelineBadge, old.formattedDate, old.imageCountText
                );
                updatedEntry.videoFilename = old.videoFilename;
                updatedEntry.livePhotos = old.livePhotos;
                updatedEntry.workLabels = old.workLabels;
                break;
            }
        }

        if (updatedEntry != null) {
            // DSH-130-A: 0ms 内存置顶并按最新使用时间重排
            if (foundIndex >= 0) {
                onlineWorks.remove(foundIndex);
            }
            onlineWorks.add(0, updatedEntry);
            sortOnlineWorks(onlineWorks, currentSortKey);

            // 4. 0ms 立即就地重绘列表（按钮变绿带 ✓、卡片置顶高亮）
            applyOnlineCategoryFilter(selectedOnlineCategory);

            // 5. 平滑滚动到列表最顶部（post 在 applyOnlineCategoryFilter 恢复 scrollY 之后执行，防止被拉回原位置）
            if (contentScroll != null) {
                contentScroll.post(() -> {
                    if (contentScroll != null) {
                        contentScroll.smoothScrollTo(0, 0);
                    }
                });
            }

            // 6. 顶部分类 Tab 计数联动更新
            updateOnlineCategoryCounts(lastCategoriesResult, onlineWorks);
        }
    }

    private void handleOnlineWorkUse(OnlineWorkEntry work, String platformCode, String label, String copyText) {
        // 深度防御：即便被绕过，也绝不复制空壳作品的合成文案
        if (isCopySubstanceMissing(copyText)) {
            toast("⚠️ 该作品文案缺失（空壳作品），已阻止分发");
            return;
        }
        copyToClipboard(label, copyText);

        final String versionTag = (label != null && !label.trim().isEmpty()) ? label.trim() : platformCode;
        final String dispatchTag = getDeviceName() + "(" + versionTag + ")";

        // ==================== DSH-130: 0ms 乐观 UI 更新与就地置顶 ====================
        optimisticMarkWorkUsedAndTop(work.id, dispatchTag, versionTag, work.destination);

        // ==================== DSH-143: 0 秒立即向服务端同步使用记录（彻底切断对后续下载或分支的依赖） ====================
        onlineClient.recordUse(work.id, getDeviceName(), versionTag, 0L, versionTag, new OnlineGalleryClient.Callback<OnlineGalleryClient.UseResult>() {
            @Override
            public void onSuccess(OnlineGalleryClient.UseResult result) {
                if (result != null && result.ok) {
                    clearPendingUseSync(work.id);
                    updateOnlineWorkUseCount(work.id, result.useCount, result.remainingUses, dispatchTag,
                            result.firstSharedAtMs, result.expireAtMs, result.originDevice);
                }
            }

            @Override
            public void onError(Exception error) {
                markPendingUseSync(work.id, versionTag);
                if (OnlineGalleryClient.isApprovalRequired(error) || OnlineGalleryClient.isReadOnlyDenied(error)) {
                    toast("未获电脑「可读可写」授权，已暂存本机置顶；电脑批准后自动同步");
                } else {
                    toast("同步电脑使用记录失败，已暂存本机置顶: " + (error != null && error.getMessage() != null ? error.getMessage() : "请检查电脑连接或设备审批"));
                }
            }
        });

        if (!work.videoFilename.isEmpty()) {
            boolean embedCover = getSharedPreferences(PREFS, MODE_PRIVATE)
                    .getBoolean(PREF_VIDEO_SHARE_EMBED_COVER, true);
            String firstCover = (work.images != null && !work.images.isEmpty()) ? work.images.get(0) : null;
            if (embedCover && firstCover != null && !firstCover.isEmpty()) {
                openOrShareOnlineVideo(work, copyText, true, firstCover);
            } else {
                if (firstCover != null && !firstCover.isEmpty()) {
                    onlineClient.downloadSingleImageFile(work.id, firstCover, false, false, null, new OnlineGalleryClient.Callback<java.io.File>() {
                        @Override public void onSuccess(java.io.File file) {
                            UnifiedPreviewChrome.saveImageFileToGallery(MainActivity.this, file, file.getName(), false);
                        }
                        @Override public void onError(Exception e) {}
                    });
                }
                openOrShareOnlineVideo(work, copyText, true, null);
            }
            return;
        }
        if (work.images == null || work.images.isEmpty()) {
            toast("已复制 " + label + "（无图片作品）");
            return;
        }

        final boolean processImages = ImageProcessing.enabled(this) && !work.hasLivePhotos();
        final boolean autoLive = OnlineService.isAutoLiveOnShareEnabled(this) && !processImages;
        final String liveMode = OnlineService.getAutoLiveMotionMode(this);

        // ==================== DSH-136: 本地命中 0 弹窗秒呼系统分享 ====================
        if (onlineClient.areAllWorkImagesCachedLocally(work.id, work.images, work.livePhotos, autoLive, liveMode)) {
            List<java.io.File> cachedFiles = onlineClient.getCachedLocalWorkImages(work.id, work.images, work.livePhotos, autoLive, liveMode);
            launchOnlineShare(work, cachedFiles, copyText, platformCode);
            return;
        }

        // 创建并显示动态下载进度弹窗（仅在未缓存需要真实下载时弹出）
        AlertDialog.Builder builder = new AlertDialog.Builder(this, ThemePalette.dialogThemeRes(this));
        builder.setCancelable(false);

        LinearLayout dlLayout = new LinearLayout(this);
        dlLayout.setOrientation(LinearLayout.VERTICAL);
        dlLayout.setPadding(dp(20), dp(20), dp(20), dp(18));

        boolean isLiveWork = work.hasLivePhotos();
        String titleStr = isLiveWork
                ? "正在从电脑同步实况原图到手机…"
                : (autoLive ? "正在手机本地 1440P 生成实况图…" : "正在从电脑同步原图到手机…");
        String statusStr = isLiveWork
                ? "准备连接电脑拉取 " + work.images.size() + " 张实况原图…"
                : (autoLive ? "正准备 " + work.images.size() + " 张实况图（本地硬件渲染）…" : "准备连接电脑拉取 " + work.images.size() + " 张原图…");
        TextView dlTitle = text(titleStr, 15, true);
        dlTitle.setTextColor(ThemePalette.getTextPrimary(this));
        dlLayout.addView(dlTitle);

        TextView dlStatus = text(statusStr, 12, false);
        dlStatus.setTextColor(ThemePalette.getTextSecondary(this));
        dlLayout.addView(dlStatus, margins(0, dp(6), 0, dp(12)));

        ProgressBar pb = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        pb.setIndeterminate(false);
        pb.setMax(work.images.size());
        pb.setProgress(0);
        dlLayout.addView(pb, new LinearLayout.LayoutParams(-1, dp(8)));

        TextView dlCounter = text("0 / " + work.images.size() + " 张", 12, true);
        dlCounter.setTextColor(ThemePalette.getBrandLightText(this));
        dlCounter.setGravity(Gravity.END);
        dlLayout.addView(dlCounter, margins(0, dp(6), 0, 0));

        final boolean[] downloadCancelled = {false};
        builder.setView(dlLayout);
        builder.setNegativeButton("取消", (d, w) -> {
            downloadCancelled[0] = true;
            d.dismiss();
        });
        AlertDialog dlDialog = builder.create();
        dlDialog.setOnCancelListener(d -> downloadCancelled[0] = true);
        dlDialog.show();

        onlineClient.downloadWorkImages(work.id, work.images, work.livePhotos, autoLive, liveMode, new OnlineGalleryClient.DownloadProgressCallback() {
            @Override
            public void onProgress(int downloaded, int total, String currentFileName) {
                if (downloadCancelled[0]) return;
                if (dlDialog.isShowing()) {
                    pb.setMax(total);
                    pb.setProgress(downloaded);
                    dlCounter.setText(downloaded + " / " + total + " 张");
                    if (currentFileName != null && !currentFileName.isEmpty()) {
                        dlStatus.setText("正在下载: " + currentFileName);
                    }
                }
            }

            @Override
            public void onSuccess(List<java.io.File> files) {
                if (dlDialog.isShowing()) {
                    try { dlDialog.dismiss(); } catch (Exception ignored) {}
                }
                if (downloadCancelled[0]) return;
                toast("✅ 原图已全部同步到手机，正在唤起分享…");
                launchOnlineShare(work, files, copyText, platformCode);
            }

            @Override
            public void onError(Exception error) {
                if (dlDialog.isShowing()) {
                    try { dlDialog.dismiss(); } catch (Exception ignored) {}
                }
                if (downloadCancelled[0]) return;
                toast("下载图片失败: " + (error != null ? error.getMessage() : "网络超时") + "，文案已在剪贴板");
            }
        });
    }

    private boolean openOnlineVideoIfPresent(String workId) {
        for (OnlineWorkEntry work : onlineWorks) {
            if (work.id.equals(workId) && !work.videoFilename.isEmpty()) {
                openOrShareOnlineVideo(work, null, false, null);
                return true;
            }
        }
        return false;
    }

    private void openOrShareOnlineVideo(OnlineWorkEntry work, String copyText, boolean share, String coverFilename) {
        boolean hasValidCover = !OnlineGalleryClient.normalizeCoverFilename(coverFilename).isEmpty();
        toast((share && hasValidCover)
                ? "正在合成封面并从电脑加载视频…"
                : "正在从电脑加载视频…");
        onlineClient.downloadWorkVideo(work.id, work.videoFilename, coverFilename, new OnlineGalleryClient.Callback<java.io.File>() {
            @Override public void onSuccess(java.io.File file) {
                Uri uri = new Uri.Builder().scheme("content").authority(getPackageName() + ".files")
                        .appendPath("online").appendPath(work.id).appendPath(file.getName()).build();
                Intent action = new Intent(share ? Intent.ACTION_SEND : Intent.ACTION_VIEW);
                if (share) {
                    action.setType("video/mp4");
                    action.putExtra(Intent.EXTRA_STREAM, uri);
                    action.putExtra(Intent.EXTRA_TEXT, copyText);
                } else {
                    action.setDataAndType(uri, "video/mp4");
                }
                action.setClipData(ClipData.newUri(getContentResolver(), "作品视频", uri));
                action.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                try {
                    startActivity(Intent.createChooser(action, share ? "分享作品视频" : "打开作品视频"));
                } catch (Exception error) {
                    toast("手机没有可处理此视频的应用");
                }
            }

            @Override public void onError(Exception error) {
                toast("视频读取失败：" + error.getMessage());
            }
        });
    }

    private void launchOnlineShare(OnlineWorkEntry work, List<java.io.File> files, String copyText, String platformCode) {
        if (files == null || files.isEmpty()) return;
        if (ImageProcessing.enabled(this) && !work.hasLivePhotos()) {
            toast("正在手机上加工图片…");
            submitToWorker(() -> {
                try {
                    ArrayList<java.io.File> prepared = new ArrayList<>();
                    boolean live = OnlineService.isAutoLiveOnShareEnabled(this);
                    String mode = OnlineService.getAutoLiveMotionMode(this);
                    for (java.io.File input : files) {
                        java.io.File image = ImageProcessing.prepare(this, input);
                        if (live) {
                            java.io.File cache = new java.io.File(getCacheDir(), "online_work_processed_live");
                            java.io.File destination = new java.io.File(cache, mode + "_" + image.getName() + ".live.jpg");
                            image = LiveLocalConverter.convertFileToFile(this, image, destination, mode,
                                    OnlineService.getAutoLiveRatio(this), OnlineService.getAutoLiveDuration(this),
                                    OnlineService.isAutoLiveSkipExisting(this));
                        }
                        prepared.add(image);
                    }
                    runOnUiThread(() -> presentOnlineShare(work, prepared, copyText, true));
                } catch (Exception error) {
                    runOnUiThread(() -> toast("图片准备失败：" + error.getMessage()));
                }
            });
            return;
        }
        presentOnlineShare(work, files, copyText, false);
    }

    private void presentOnlineShare(OnlineWorkEntry work, List<java.io.File> files, String copyText, boolean processed) {
        ArrayList<Uri> uris = new ArrayList<>();
        try {
            // 将从电脑同步的原图，通过 GalleryShareBridge 发布到系统媒体库
            // 既彻底解决微信分身/小红书无法读取私有文件的问题，又自动享有 1 小时 TTL 自动清理生命周期治理！
            for (java.io.File f : files) {
                try {
                    Uri pubUri = GalleryShareBridge.publish(this, f, f.getName());
                    if (pubUri != null) {
                        uris.add(pubUri);
                    }
                } catch (Exception e) {
                    if (processed) throw e;
                    Uri privUri = Uri.parse("content://" + getPackageName() + ".files/online/" + work.id + "/" + f.getName());
                    uris.add(privUri);
                }
            }
            if (uris.isEmpty()) return;
            GalleryShareBridge.remember(this, uris, System.currentTimeMillis());

            Intent send = new Intent(uris.size() == 1 ? Intent.ACTION_SEND : Intent.ACTION_SEND_MULTIPLE);
            send.setType("image/*");
            send.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            if (copyText != null && !copyText.trim().isEmpty()) {
                send.putExtra(Intent.EXTRA_TEXT, copyText);
            }
            if (uris.size() == 1) {
                send.putExtra(Intent.EXTRA_STREAM, uris.get(0));
            } else {
                send.putParcelableArrayListExtra(Intent.EXTRA_STREAM, uris);
            }
            ClipData clipData = ClipData.newUri(getContentResolver(), "作品图片", uris.get(0));
            for (int i = 1; i < uris.size(); i++) {
                clipData.addItem(new ClipData.Item(uris.get(i)));
            }
            send.setClipData(clipData);

            // 针对各种 Android 系统（华为鸿蒙/小米澎湃/vivo等），提前为所有可分享应用授予 URI 权限
            for (ResolveInfo target : getPackageManager().queryIntentActivities(send, 0)) {
                if (target.activityInfo == null || target.activityInfo.packageName == null) continue;
                for (Uri uri : uris) {
                    try {
                        grantUriPermission(target.activityInfo.packageName, uri, Intent.FLAG_GRANT_READ_URI_PERMISSION);
                    } catch (SecurityException ignored) {
                    }
                }
            }

            // 绝对铁律：100% 呼出系统原生分享面板（Intent.createChooser），严禁直接唤起特定App（如抖音）
            // 赋予用户在系统原生分享面板自由选择小红书、抖音、微信或系统相册的完全自主权
            Intent chooser = Intent.createChooser(send, "分享作品图片");
            chooser.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            chooser.setClipData(clipData);
            startActivity(chooser);
        } catch (Exception e) {
            if (processed) GalleryShareBridge.deletePublished(this, uris);
            toast("打开分享失败: " + e.getMessage());
        }
    }

    private boolean isAppInstalled(String packageName) {
        try {
            getPackageManager().getPackageInfo(packageName, 0);
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    private void updateOnlineWorkUseCount(String workId, int newCount, int remainingUses, String dispatchTag) {
        updateOnlineWorkUseCount(workId, newCount, remainingUses, dispatchTag, 0L, 0L, "");
    }

    private void updateOnlineWorkUseCount(String workId, int newCount, int remainingUses, String dispatchTag,
                                          long firstSharedAtMs, long expireAtMs, String originDevice) {
        for (int i = 0; i < onlineWorks.size(); i++) {
            OnlineWorkEntry old = onlineWorks.get(i);
            if (old.id.equals(workId)) {
                List<String> newDispatched = new ArrayList<>(old.dispatchedTo);
                if (dispatchTag != null && !newDispatched.contains(dispatchTag)) {
                    newDispatched.add(dispatchTag);
                }
                long nowMs = System.currentTimeMillis();
                long finalFirstShared = (firstSharedAtMs > 0) ? firstSharedAtMs : (old.firstSharedAtMs > 0 ? old.firstSharedAtMs : nowMs);
                long finalExpire = 0L;
                String finalOrigin = (originDevice != null && !originDevice.isEmpty()) ? originDevice : old.originDevice;
                OnlineWorkEntry updated = new OnlineWorkEntry(
                        old.id, old.title, old.destination, old.stage,
                        newCount, old.maxUses, true, remainingUses,
                        newCount >= 2 ? "已发送" : "已发1次",
                        old.images, old.imageCount, old.copyText, old.hasCopyText,
                        newDispatched, nowMs, old.garbage, old.garbageRemark,
                        old.path, finalFirstShared, finalExpire, nowMs, finalOrigin, old.dispatchedVersions,
                        old.season, old.flowType, old.tags, old.sourceImages, old.sourceNames,
                        old.hasSourceCompare, old.maxSimilarity, old.similarityTag,
                        old.pipelineBadge, old.formattedDate, old.imageCountText
                );
                onlineWorks.remove(i);
                updated.videoFilename = old.videoFilename;
                updated.livePhotos = old.livePhotos;
                updated.workLabels = old.workLabels;
                onlineWorks.add(0, updated);
                break;
            }
        }
        applyOnlineCategoryFilter(selectedOnlineCategory);
    }

    private void syncOnlineWorkImageReplaced(String workId, List<String> updatedImages) {
        if (updatedImages == null) return;
        for (int i = 0; i < onlineWorks.size(); i++) {
            OnlineWorkEntry old = onlineWorks.get(i);
            if (old.id.equals(workId)) {
                List<String> newImgs = new ArrayList<>(updatedImages);
                OnlineWorkEntry updated = new OnlineWorkEntry(
                        old.id, old.title, old.destination, old.stage,
                        old.useCount, old.maxUses, old.used, old.remainingUses,
                        old.statusLabel, newImgs, newImgs.size(), old.copyText, old.hasCopyText,
                        old.dispatchedTo, old.updatedAt, old.garbage, old.garbageRemark,
                        old.path, old.firstSharedAtMs, old.expireAtMs, old.lastUsedAtMs, old.originDevice, old.dispatchedVersions,
                        old.season, old.flowType, old.tags, old.sourceImages, old.sourceNames,
                        old.hasSourceCompare, old.maxSimilarity, old.similarityTag,
                        old.pipelineBadge, old.formattedDate, old.imageCountText
                );
                updated.videoFilename = old.videoFilename;
                updated.livePhotos = old.livePhotos;
                updated.workLabels = old.workLabels;
                onlineWorks.set(i, updated);
                break;
            }
        }
        applyOnlineCategoryFilter(selectedOnlineCategory);
    }

    private void syncOnlineWorkImageDeleted(String workId, List<String> remainingImages) {
        for (int i = 0; i < onlineWorks.size(); i++) {
            OnlineWorkEntry old = onlineWorks.get(i);
            if (old.id.equals(workId)) {
                List<String> newImgs = new ArrayList<>(remainingImages);
                List<String> newSourceImages = new ArrayList<>();
                List<String> newSourceNames = new ArrayList<>();
                boolean hasRemainingSource = false;
                for (String image : newImgs) {
                    int oldIndex = old.images.indexOf(image);
                    String sourceImage = oldIndex >= 0 && oldIndex < old.sourceImages.size()
                            ? old.sourceImages.get(oldIndex) : "";
                    String sourceName = oldIndex >= 0 && oldIndex < old.sourceNames.size()
                            ? old.sourceNames.get(oldIndex) : "";
                    newSourceImages.add(sourceImage);
                    newSourceNames.add(sourceName);
                    hasRemainingSource |= !sourceImage.isEmpty();
                }
                OnlineWorkEntry updated = new OnlineWorkEntry(
                        old.id, old.title, old.destination, old.stage,
                        old.useCount, old.maxUses, old.used, old.remainingUses,
                        old.statusLabel, newImgs, newImgs.size(), old.copyText, old.hasCopyText,
                        old.dispatchedTo, old.updatedAt, old.garbage, old.garbageRemark,
                        old.path, old.firstSharedAtMs, old.expireAtMs, old.lastUsedAtMs, old.originDevice, old.dispatchedVersions,
                        old.season, old.flowType, old.tags, newSourceImages, newSourceNames,
                        hasRemainingSource, old.maxSimilarity, old.similarityTag,
                        old.pipelineBadge, old.formattedDate, newImgs.size() + "图"
                );
                updated.videoFilename = old.videoFilename;
                updated.livePhotos = old.livePhotos;
                updated.workLabels = old.workLabels;
                onlineWorks.set(i, updated);
                break;
            }
        }
        applyOnlineCategoryFilter(selectedOnlineCategory);
    }


    private String formatCompactDispatchedRecords(List<String> records) {
        if (records == null || records.isEmpty()) return "";
        List<String> compactList = new ArrayList<>();
        for (String r : records) {
            if (r == null) continue;
            String trimmed = r.trim();
            if (trimmed.isEmpty()) continue;
            String dev = trimmed;
            int parenIdx = dev.indexOf('(');
            if (parenIdx >= 0) {
                dev = dev.substring(0, parenIdx).trim();
            }
            if (dev.length() > 10) {
                dev = dev.substring(0, 10);
            }
            String ver = PlatformCopyParser.extractVersionFromRecord(trimmed);
            String timeStr = "";
            int atIdx = trimmed.indexOf('@');
            if (atIdx >= 0) {
                String afterAt = trimmed.substring(atIdx + 1).trim();
                String[] parts = afterAt.split("\\s+");
                if (parts.length >= 2 && parts[1].length() >= 5) {
                    timeStr = parts[1].substring(0, 5);
                }
            }
            String item = dev;
            if (!ver.isEmpty()) {
                item += "·" + ver;
            }
            if (!timeStr.isEmpty()) {
                item += " " + timeStr;
            }
            if (!compactList.contains(item)) {
                compactList.add(item);
            }
        }
        if (compactList.isEmpty()) return "";
        if (compactList.size() <= 2) {
            return String.join(" | ", compactList);
        }
        return compactList.get(0) + " | " + compactList.get(1) + " 等" + compactList.size() + "条";
    }

    private interface CopyShareConsumer {
        void accept(String currentCopy);
    }

    private void showCopyPreviewDialog(String workTitle, String versionLabel, String copyText, Runnable onShareAction) {
        showCopyPreviewDialog(null, workTitle, versionLabel, copyText, onShareAction != null ? (c) -> onShareAction.run() : null);
    }

    private void showCopyPreviewDialog(String workId, String workTitle, String versionLabel, String copyText, CopyShareConsumer onShareAction) {
        if (isFinishing() || (Build.VERSION.SDK_INT >= 17 && isDestroyed())) return;
        AlertDialog.Builder builder = new AlertDialog.Builder(this, ThemePalette.dialogThemeRes(this));

        LinearLayout container = new LinearLayout(this);
        container.setOrientation(LinearLayout.VERTICAL);
        container.setPadding(dp(20), dp(18), dp(20), dp(14));

        TextView titleView = text(workTitle, 16, true);
        titleView.setMaxLines(2);
        container.addView(titleView);

        int initialCount = copyText != null ? copyText.length() : 0;
        final String tipSuffix = (workId != null && !workId.isEmpty()) ? " · ✏️ 可直接编辑" : "";
        TextView subView = text("【" + versionLabel + "】 共 " + initialCount + " 字" + tipSuffix, 12, false);
        subView.setTextColor(ThemePalette.getBrandLightText(this));
        LinearLayout.LayoutParams subParams = new LinearLayout.LayoutParams(-1, -2);
        subParams.setMargins(0, dp(4), 0, dp(12));
        container.addView(subView, subParams);

        ScrollView scroll = new ScrollView(this);
        scroll.setBackground(roundWithStroke(ThemePalette.getBgPrimary(this), 10, ThemePalette.getCardStroke(this)));
        scroll.setPadding(dp(12), dp(10), dp(12), dp(10));

        EditText editContent = new EditText(this);
        editContent.setText(copyText != null && !copyText.trim().isEmpty() ? copyText : "");
        editContent.setTextSize(13.5f);
        editContent.setTextColor(ThemePalette.getTextPrimary(this));
        editContent.setLineSpacing(dp(3), 1.15f);
        editContent.setBackground(null);
        editContent.setGravity(Gravity.TOP | Gravity.START);
        editContent.setInputType(android.text.InputType.TYPE_CLASS_TEXT | android.text.InputType.TYPE_TEXT_FLAG_MULTI_LINE);

        editContent.addTextChangedListener(new TextWatcher() {
            @Override
            public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            @Override
            public void onTextChanged(CharSequence s, int start, int before, int count) {
                int len = s != null ? s.length() : 0;
                subView.setText("【" + versionLabel + "】 共 " + len + " 字" + tipSuffix);
            }
            @Override
            public void afterTextChanged(Editable s) {}
        });

        scroll.addView(editContent, new FrameLayout.LayoutParams(-1, -2));

        int maxHeight = (int) (getResources().getDisplayMetrics().heightPixels * 0.42f);
        container.addView(scroll, new LinearLayout.LayoutParams(-1, maxHeight));

        // DSH-138: 手机端在线修改文案并物理写回电脑真源
        if (workId != null && !workId.isEmpty()) {
            Button btnSaveToPc = new Button(this);
            btnSaveToPc.setText("💾 保存修改到电脑真源");
            styleNeumorphicButton(btnSaveToPc, STYLE_PRIMARY_GREEN);
            LinearLayout.LayoutParams saveParams = new LinearLayout.LayoutParams(-1, dp(40));
            saveParams.setMargins(0, dp(10), 0, 0);
            btnSaveToPc.setOnClickListener(v -> {
                String latestText = editContent.getText().toString();
                if (latestText.trim().length() < 30) {
                    toast("⚠️ 文案内容过少（至少30字），为防误删破坏已拦截保存");
                    return;
                }
                btnSaveToPc.setEnabled(false);
                btnSaveToPc.setText("⏳ 正在保存至电脑...");
                onlineClient.updateCopy(workId, latestText, getDeviceName(), versionLabel,
                        new OnlineGalleryClient.Callback<OnlineGalleryClient.ActionResult>() {
                            @Override
                            public void onSuccess(OnlineGalleryClient.ActionResult result) {
                                btnSaveToPc.setEnabled(true);
                                btnSaveToPc.setText("💾 保存修改到电脑真源");
                                if (result.ok) {
                                    toast("✅ " + result.message);
                                    refreshOnlineWorks(false);
                                } else {
                                    toast("❌ " + result.message);
                                }
                            }

                            @Override
                            public void onError(Exception error) {
                                btnSaveToPc.setEnabled(true);
                                btnSaveToPc.setText("💾 保存修改到电脑真源");
                                toast("❌ 保存失败: " + (error != null ? error.getMessage() : "网络超时"));
                            }
                        });
            });
            container.addView(btnSaveToPc, saveParams);
        }

        builder.setView(container);
        builder.setNegativeButton("关闭", null);
        builder.setNeutralButton("复制全文", (dialog, which) -> {
            String currentText = editContent.getText().toString();
            copyToClipboard(versionLabel, currentText);
            toast("已复制 " + versionLabel + " 全文 (" + currentText.length() + "字)");
        });
        builder.setPositiveButton("前往使用", (dialog, which) -> {
            String currentText = editContent.getText().toString();
            copyToClipboard(versionLabel, currentText);
            toast("已复制并准备使用");
            if (onShareAction != null) {
                onShareAction.accept(currentText);
            }
        });

        AlertDialog dialog = builder.create();
        dialog.setCanceledOnTouchOutside(false);
        dialog.show();
    }

    public static String normalizeCopyTextForClipboard(String text) {
        return PlatformCopyParser.normalizeCopyTextForClipboard(text);
    }

    private void copyToClipboard(String label, String text) {
        ClipboardManager clipboard = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
        String cleaned = normalizeCopyTextForClipboard(text);
        if (clipboard != null && cleaned != null) {
            ClipData clip = ClipData.newPlainText(label, cleaned);
            clipboard.setPrimaryClip(clip);
        }
        if (cleaned != null && !cleaned.isEmpty() && OnlineService.isClipboardSyncEnabled(this)) {
            onlineClient.syncClipboard(cleaned);
        }
    }

    /**
     * 「复制路径」：复制该作品文件夹的绝对路径。
     * 本地模式复制手机上的文件夹；在线模式复制电脑成品库里的文件夹 —— 每个作品独一无二。
     */
    private void copyWorkFolderPath(String path, String originLabel) {
        String trimmed = path == null ? "" : path.trim();
        if (trimmed.isEmpty()) {
            toast("⚠️ 该作品没有可复制的文件夹路径");
            return;
        }
        copyToClipboard("作品文件夹路径", trimmed);
        toast("📋 已复制" + originLabel + "文件夹路径");
    }

    /** 统一的「复制路径」按钮（放在「删除」按钮之后）。 */
    private Button copyPathButton(String path, String originLabel) {
        return copyPathButton(path, originLabel, null);
    }

    /** 统一的「复制路径」按钮；在线作品传入 onlineWorkId 时支持长按 1.5 秒直接打开电脑文件夹。 */
    private Button copyPathButton(String path, String originLabel, String onlineWorkId) {
        Button copy = new Button(this);
        copy.setText("复制路径");
        styleNeumorphicButton(copy, STYLE_MUTED_GRAY);
        boolean canOpenPc = onlineWorkId != null && !onlineWorkId.trim().isEmpty();
        copy.setContentDescription(canOpenPc
                ? ("点击复制" + originLabel + "文件夹路径，长按1.5秒在电脑打开文件夹")
                : ("复制" + originLabel + "文件夹路径"));
        copy.setOnClickListener(v -> copyWorkFolderPath(path, originLabel));
        if (canOpenPc) {
            final int touchSlop = android.view.ViewConfiguration.get(this).getScaledTouchSlop();
            final float[] downPos = new float[2];
            final boolean[] holding = {false};
            final boolean[] triggered = {false};
            final CharSequence[] origText = {"复制路径"};
            final Runnable[] hintTask = new Runnable[1];
            final Runnable[] openTask = new Runnable[1];
            final Runnable cleanup = () -> {
                if (hintTask[0] != null) uiHandler.removeCallbacks(hintTask[0]);
                if (openTask[0] != null) uiHandler.removeCallbacks(openTask[0]);
                copy.setAlpha(1f);
                if (origText[0] != null && !origText[0].toString().equals(copy.getText().toString())) {
                    copy.setText(origText[0]);
                }
            };
            copy.addOnAttachStateChangeListener(new View.OnAttachStateChangeListener() {
                @Override public void onViewAttachedToWindow(View v) {}
                @Override public void onViewDetachedFromWindow(View v) {
                    holding[0] = false;
                    cleanup.run();
                }
            });
            copy.setOnTouchListener((v, event) -> {
                switch (event.getActionMasked()) {
                    case MotionEvent.ACTION_DOWN:
                        holding[0] = true;
                        triggered[0] = false;
                        downPos[0] = event.getX();
                        downPos[1] = event.getY();
                        CharSequence cur = copy.getText();
                        origText[0] = (cur != null && cur.length() > 0) ? cur : "复制路径";
                        copy.setAlpha(0.75f);
                        if (hintTask[0] != null) uiHandler.removeCallbacks(hintTask[0]);
                        if (openTask[0] != null) uiHandler.removeCallbacks(openTask[0]);
                        hintTask[0] = () -> {
                            if (holding[0] && !triggered[0]) {
                                copy.setText("按住打开电脑…");
                            }
                        };
                        openTask[0] = () -> {
                            if (!holding[0]) return;
                            triggered[0] = true;
                            holding[0] = false;
                            cleanup.run();
                            v.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS);
                            openOnlineWorkFolderOnPc(onlineWorkId, path);
                        };
                        uiHandler.postDelayed(hintTask[0], 450L);
                        uiHandler.postDelayed(openTask[0], OPEN_PC_FOLDER_HOLD_MS);
                        return false;
                    case MotionEvent.ACTION_MOVE:
                        if (holding[0]) {
                            float dx = Math.abs(event.getX() - downPos[0]);
                            float dy = Math.abs(event.getY() - downPos[1]);
                            if (dx > touchSlop || dy > touchSlop) {
                                holding[0] = false;
                                cleanup.run();
                            }
                        }
                        return false;
                    case MotionEvent.ACTION_UP:
                        holding[0] = false;
                        cleanup.run();
                        if (triggered[0]) {
                            v.setPressed(false);
                            return true;
                        }
                        return false;
                    case MotionEvent.ACTION_CANCEL:
                        holding[0] = false;
                        cleanup.run();
                        return false;
                    default:
                        return false;
                }
            });
        }
        return copy;
    }

    private void openOnlineWorkFolderOnPc(String workId, String path) {
        onlineClient.openWorkFolder(workId, path, getDeviceName(), new OnlineGalleryClient.Callback<OnlineGalleryClient.ActionResult>() {
            @Override
            public void onSuccess(OnlineGalleryClient.ActionResult result) {
                if (result != null && result.ok) {
                    toast("📂 已在电脑打开文件夹");
                } else {
                    String msg = result != null && !result.message.isEmpty() ? result.message : "打开电脑文件夹失败";
                    toast("⚠️ " + msg);
                }
            }

            @Override
            public void onError(Exception error) {
                if (OnlineGalleryClient.isApprovalRequired(error)) {
                    toast("请先在电脑相册批准这台手机");
                } else {
                    String msg = error != null && error.getMessage() != null ? error.getMessage() : "请检查电脑连接";
                    toast("⚠️ 打开电脑文件夹失败: " + msg);
                }
            }
        });
    }

    private String getDeviceName() {
        SharedPreferences prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        String customName = prefs.getString("deviceName", "").trim();
        if (!customName.isEmpty()) {
            return customName;
        }
        String manufacturer = Build.MANUFACTURER;
        String model = Build.MODEL;
        if (model != null && manufacturer != null && model.toLowerCase(Locale.ROOT).startsWith(manufacturer.toLowerCase(Locale.ROOT))) {
            return capitalize(model);
        } else {
            return capitalize(manufacturer) + " " + (model != null ? model : "Device");
        }
    }

    private static String capitalize(String s) {
        if (s == null || s.isEmpty()) return "";
        char first = s.charAt(0);
        if (Character.isUpperCase(first)) return s;
        return Character.toUpperCase(first) + s.substring(1);
    }

    private void showEditPcIpDialog() {
        EditText input = new EditText(new android.view.ContextThemeWrapper(this, ThemePalette.dialogThemeRes(this)));
        input.setTextColor(ThemePalette.getTextPrimary(this));
        input.setHintTextColor(ThemePalette.getTextMuted(this));
        input.setHint("例如: 192.168.1.27 或 192.168.1.27:45999");
        String current = onlineClient.resolveBaseUrl().replace("http://", "").replace(":" + OnlineGalleryClient.DEFAULT_PC_PORT, "");
        input.setText(current);
        FrameLayout holder = new FrameLayout(this);
        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.WRAP_CONTENT);
        lp.setMargins(dp(20), dp(8), dp(20), 0);
        holder.addView(input, lp);
        AlertDialog protectedInputDialog = new AlertDialog.Builder(this, ThemePalette.dialogThemeRes(this))
                .setTitle("设置电脑在线相册地址")
                .setMessage("请输入运行 online_gallery_service.py 的电脑局域网 IP；\n"
                        + "电脑那边用了别的端口就写成「IP:端口」，例如 192.168.1.27:45999。\n"
                        + "不写端口按 " + OnlineGalleryClient.DEFAULT_PC_PORT + " 连接。")
                .setView(holder)
                .setNegativeButton("取消", null)
                .setPositiveButton("保存并连接", (dialog, which) -> {
                    String raw = input.getText().toString().trim();
                    if (!raw.isEmpty()) {
                        String url = normalizePcAddress(raw);
                        // 走「手工指定」通道：明确表达意图，不会被自动信标悄悄改掉
                        onlineClient.setManualBaseUrl(url);
                        clearOnlineUiForHostChange();
                        pendingApprovalPromptOnSwitch = true;
                        DiagnosticLog.write(this, "online_manual_address", url);
                        toast("已设置电脑地址: " + url);
                        refreshOnlineWorks(true);
                    }
                })
                .create();
            // 带输入框的弹窗：禁止点击背景关闭 —— 误触一次就把打好的字全丢了（BUG_LEDGER DSH-084）。
            protectedInputDialog.setCanceledOnTouchOutside(false);
            protectedInputDialog.show();
    }

    /**
     * 把用户填的「IP」或「IP:端口」规范化成 http://host:port。
     *
     * 以前这里写死 DEFAULT_PC_PORT：电脑端一旦用了别的端口（默认端口被占就要换），
     * 安卓就再也连不上，而 iPhone 那边的入口是填完整 URL 的、能连 —— 两端不对等。
     * 现在跟 iPhone 一样接受完整形态，顺手也容忍用户直接粘一段带 http:// 的地址。
     */
    private static String normalizePcAddress(String raw) {
        String value = raw == null ? "" : raw.trim();
        if (value.startsWith("http://") || value.startsWith("https://")) {
            while (value.endsWith("/")) value = value.substring(0, value.length() - 1);
            return value;
        }
        value = value.replace("http://", "").replace("https://", "");
        while (value.endsWith("/")) value = value.substring(0, value.length() - 1);
        if (value.indexOf(':') < 0) {
            return "http://" + value + ":" + OnlineGalleryClient.DEFAULT_PC_PORT;
        }
        return "http://" + value;
    }

    private static final class FileEntry {
        final String id;
        final String name;
        final String mime;
        final boolean directory;
        final long size;

        FileEntry(String id, String name, String mime, long size) {
            this.id = id;
            this.name = name == null ? "未命名" : name;
            this.mime = mime;
            this.directory = DocumentsContract.Document.MIME_TYPE_DIR.equals(mime);
            this.size = size;
        }
    }
}
