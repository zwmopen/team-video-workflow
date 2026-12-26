import UIKit
import ImageIO
import AVKit
import Photos

enum LocalDispatchedStore {
    private static var recentSavedAtMs: [String: Double] = [:]

    static func get(workId: String) -> Set<String> {
        let key = "dispatched_vers_\(workId)"
        let arr = UserDefaults.standard.stringArray(forKey: key) ?? []
        return Set(arr)
    }

    static func save(workId: String, version: String) {
        recentSavedAtMs[workId] = Date().timeIntervalSince1970 * 1000
        var set = get(workId: workId)
        set.insert(version)
        let clean = version.replacingOccurrences(of: "｜", with: "|")
        if clean.contains("|") {
            for part in clean.split(separator: "|") {
                let trimmed = String(part).trimmingCharacters(in: .whitespacesAndNewlines)
                if !trimmed.isEmpty { set.insert(trimmed) }
            }
        }
        let key = "dispatched_vers_\(workId)"
        UserDefaults.standard.set(Array(set), forKey: key)
    }

    static func isRecentlySaved(workId: String, nowMs: Double = Date().timeIntervalSince1970 * 1000) -> Bool {
        guard let ts = recentSavedAtMs[workId] else { return false }
        return (nowMs - ts) < 300000 // 5 分钟保鲜期，防止切换到其他 App 发帖返回后本地状态被误清
    }

    static func clear(workId: String) {
        recentSavedAtMs.removeValue(forKey: workId)
        UserDefaults.standard.removeObject(forKey: "dispatched_vers_\(workId)")
        if workId.contains("__link_") {
            let baseId = workId.components(separatedBy: "__link_").first ?? workId
            recentSavedAtMs.removeValue(forKey: baseId)
            UserDefaults.standard.removeObject(forKey: "dispatched_vers_\(baseId)")
        }
    }
}

final class LibraryViewController: UIViewController, UICollectionViewDataSource, UICollectionViewDelegateFlowLayout, UISearchBarDelegate {
    private let library: WorkLibrary
    private let emptyStack = UIStackView()
    private let emptyHeading = UILabel()
    private let emptyDetail = UILabel()
    private let emptyActionButton = UIButton(type: .system)
    private var collectionView: UICollectionView!
    private var toastView: UILabel?
    private var initialFolderPromptShown = false
    private var selectedCategory = WorkCategory.all
    private var filterContainerView = UIView()
    private var filterScrollView: UIScrollView!
    private var filterStackView: UIStackView!
    private var filterButtons: [String: UIButton] = [:]
    private let onlineStatusLabel = UILabel()
    private let liveStatusButton = UIButton(type: .system)
    private let liveQuickMenu = LiveQuickMenu()
    private let searchRowContainer = UIView()
    private var filterTopConstraint: NSLayoutConstraint!
    private var filterHeightConstraint: NSLayoutConstraint!
    private var searchTopConstraint: NSLayoutConstraint!
    private var searchHeightConstraint: NSLayoutConstraint!
    private var collectionTopConstraint: NSLayoutConstraint!
    private var isWorkHeaderCollapsed = false
    private var isAnimatingWorkHeader = false
    private var lastScrollYForHeader: CGFloat = 0

    // MARK: - 来源 3 模式（电脑在线 / 手机本地库 / 手机相册）
    private enum SourceTab: String {
        case online
        case localWork
        case phoneGallery
    }
    private var activeSourceTab: SourceTab = .localWork
    private var isOnlineMode: Bool { activeSourceTab == .online }
    private var onlineWorks: [OnlineWorkEntry] = []
    private var onlineCategories: [OnlineCategoryItem] = []
    private var onlineStages: [OnlineCategoryItem] = []
    private var selectedOnlineCategory: String = "全部"
    private let modeSlidingBar = SlidingGlassBar(dockMode: false)
    private var localFilesButton: UIButton!
    private lazy var phoneGalleryVC = PhoneGalleryViewController()
    /// 顶部状态条的短暂过程文案。成功同步后清空，统一回到“已同步…共 N 套”。
    private var onlineStatusOverride: String?
    private var pendingApprovalPromptOnSwitch = false
    /// Only the most recently started online refresh may update this screen.
    private var onlineLoadGeneration = 0
    private let prefOnlineModeKey = "pref_is_online_mode"
    private let prefSourceTabKey = "pref_source_tab_v2"
    /// 自动发现失败后按 15/30/60/120 秒退避；成功同步列表后恢复初始间隔。
    private var autoDiscovering = false
    private var lastAutoDiscoverAt: Date = .distantPast
    private var autoDiscoverRetryDelay: TimeInterval = 15
    private let autoDiscoverMaxRetryDelay: TimeInterval = 120

    /// DSH-091 C2：顶部作品搜索框 —— 对齐 Android / 工作台的搜索入口。
    private let workSearchBar = UISearchBar()
    private var searchQuery = ""

    // MARK: - DSH-112 在线相册排序（对齐 Android SORT_MENU，服务端本来就有 ?sort= 参数）
    // 部署目标是 iOS 12，用不了 iOS 14 的 UIMenu / showsMenuAsPrimaryAction，
    // 所以用 UIAlertController 的 actionSheet（iOS 8+，全版本安全）。
    private let onlineSortButton = UIButton(type: .system)
    private static let sortDefaultsKey = "online_sort_key"
    private static let defaultSortKey = "time_desc"
    /// 6 种排序 = 时间 / 名称 / 大小，各两个方向（与 Android SORT_MENU 逐项对齐）
    private let sortMenu: [(key: String, label: String)] = [
        ("time_desc", "时间最新在前（倒序）"),
        ("time_asc",  "时间最早在前（正序）"),
        ("name_asc",  "作品名称（A 到 Z 正序）"),
        ("name_desc", "作品名称（Z 到 A 倒序）"),
        ("size_desc", "作品张数（多图优先）"),
        ("size_asc",  "作品张数（少图优先）"),
    ]
    private lazy var currentSortKey: String = {
        let saved = UserDefaults.standard.string(forKey: LibraryViewController.sortDefaultsKey)
        return (saved?.isEmpty == false) ? saved! : LibraryViewController.defaultSortKey
    }()

    // MARK: - 通用多维筛选 + 分一级目录独立记忆（对齐 Android OnlineFilterState.java）
    private let onlineFilterButton = UIButton(type: .system)
    private var onlineFilterMemory = OnlineFilterMemoryStore.loadFromDefaults()
    private var lastFilterOptions: OnlineFilterOptionsResult?
    private let activeFilterChipsContainer = UIView()
    private let activeFilterChipsScroll = UIScrollView()
    private let activeFilterChipsStack = UIStackView()
    private var activeFilterChipsTopConstraint: NSLayoutConstraint!
    private var activeFilterChipsHeightConstraint: NSLayoutConstraint!
    private static let filterSeasonsDefaultsKey = "online_filter_seasons"
    private static let filterFlowTypesDefaultsKey = "online_filter_flow_types"
    static let allSeasonOptions = ["春季", "夏季", "秋季", "冬季", "四季通用"]
    static let allFlowTypeOptions = ["精准流量团建", "泛流量游戏攻略"]
    private lazy var selectedSeasons: Set<String> = {
        let arr = UserDefaults.standard.stringArray(forKey: LibraryViewController.filterSeasonsDefaultsKey) ?? []
        return Set(arr)
    }()
    private lazy var selectedFlowTypes: Set<String> = {
        let arr = UserDefaults.standard.stringArray(forKey: LibraryViewController.filterFlowTypesDefaultsKey) ?? []
        return Set(arr)
    }()

    private func currentOnlineFilterState() -> OnlineCategoryFilterState {
        return onlineFilterMemory.state(for: selectedOnlineCategory)
    }

    private func migrateLegacyOnlineFiltersIfNeeded() {
        guard UserDefaults.standard.data(forKey: OnlineFilterMemoryStore.defaultsKey) == nil else { return }
        guard !selectedSeasons.isEmpty || !selectedFlowTypes.isEmpty else { return }
        var slot = onlineFilterMemory.state(for: "全部")
        slot.seasons = selectedSeasons
        slot.flowTypes = selectedFlowTypes
        onlineFilterMemory.setState(slot, for: "全部")
        onlineFilterMemory.saveToDefaults()
    }

    private func saveCurrentOnlineFilterState(_ state: OnlineCategoryFilterState) {
        onlineFilterMemory.setState(state, for: selectedOnlineCategory)
        if state.autoMemory {
            onlineFilterMemory.saveToDefaults()
        } else {
            let persisted = OnlineFilterMemoryStore.loadFromDefaults()
            var clean = OnlineCategoryFilterState()
            clean.autoMemory = false
            clean.sortMode = state.sortMode
            persisted.setState(clean, for: selectedOnlineCategory)
            persisted.saveToDefaults()
        }
    }

    // MARK: - 视图模式切换与电脑端实时联动（图标 grid / 列表 list / 对比 compare）
    enum GalleryViewMode: String {
        case grid = "grid"
        case list = "list"
        case compare = "compare"

        var shortLabel: String {
            switch self {
            case .grid: return "图标▾"
            case .list: return "列表▾"
            case .compare: return "对比▾"
            }
        }

        var menuTitle: String {
            switch self {
            case .grid: return "🔲 图标视图（双列网格大图）"
            case .list: return "📑 列表视图（单列紧凑清单）"
            case .compare: return "🆚 对比视图（素材 vs 成品并排）"
            }
        }
    }
    private let onlineViewModeButton = UIButton(type: .system)
    private static let viewModeDefaultsKey = "online_view_mode"
    private lazy var currentViewMode: GalleryViewMode = {
        let raw = UserDefaults.standard.string(forKey: LibraryViewController.viewModeDefaultsKey) ?? "grid"
        return GalleryViewMode(rawValue: raw) ?? .grid
    }()

    /// DSH-092 C6：在线作品列表分页上限（对齐 Android `onlinePageLimit`，首屏 30 条）。
    /// 成品库 400+ 套时，一次性渲染会让 `sizeForItemAt` 把 400 份文案全解析一遍 ——
    /// 既卡首屏，也和 Android「加载更多」的观感不一致。
    private var onlinePageLimit = 30
    /// 每次「加载更多」追加的条数（与 Android 同为 30）
    private static let onlinePageStep = 30

    private static func inferLocalWorkSeason(_ text: String) -> String {
        if ["秋", "中秋", "国庆", "红枫", "银杏", "蟹", "晒秋", "柿子", "桂花"].contains(where: { text.contains($0) }) { return "秋季" }
        if ["冬", "滑雪", "温泉", "私汤", "泡汤", "年会", "跨年", "围炉"].contains(where: { text.contains($0) }) { return "冬季" }
        if ["夏", "避暑", "玩水", "漂流", "溯溪", "水枪", "桨板", "皮划艇"].contains(where: { text.contains($0) }) { return "夏季" }
        if ["春", "踏青", "赏花", "樱花", "采茶", "春游"].contains(where: { text.contains($0) }) { return "春季" }
        return "四季通用"
    }

    private static func inferLocalWorkFlowType(_ text: String) -> String {
        if ["游戏", "桌游", "破冰", "冷场", "惩罚"].contains(where: { text.contains($0) }) { return "泛流量游戏攻略" }
        return "精准流量团建"
    }

    private var filteredWorks: [WorkItem] {
        var base = library.works
        if selectedCategory != WorkCategory.all {
            base = base.filter { $0.folderName == selectedCategory }
        }
        if !selectedSeasons.isEmpty {
            base = base.filter { selectedSeasons.contains(Self.inferLocalWorkSeason("\($0.name) \($0.folderName)")) }
        }
        if !selectedFlowTypes.isEmpty {
            base = base.filter { selectedFlowTypes.contains(Self.inferLocalWorkFlowType("\($0.name) \($0.folderName)")) }
        }
        guard !searchQuery.isEmpty else { return base }
        return base.filter { work in
            work.name.localizedCaseInsensitiveContains(searchQuery)
                || work.folderName.localizedCaseInsensitiveContains(searchQuery)
        }
    }

    private func matchesOnlineCategory(work: OnlineWorkEntry, catKey: String) -> Bool {
        if catKey == "全部" || catKey.isEmpty {
            return true
        }
        if catKey == "待首发" {
            return work.useCount == 0
        } else if catKey == "已发1次" || catKey == "已发1" {
            return work.useCount == 1
        } else if catKey == "已发2次" || catKey == "已发2" || catKey == "已用满" {
            return work.useCount >= 2
        }

        let cleanCat = catKey
            .replacingOccurrences(of: "🌕", with: "")
            .replacingOccurrences(of: "🇨🇳", with: "")
            .replacingOccurrences(of: "🎮", with: "")
            .replacingOccurrences(of: "🏷️", with: "")
            .trimmingCharacters(in: .whitespacesAndNewlines)

        if cleanCat == "游戏" || cleanCat == "团建游戏" || catKey.contains("游戏") {
            return work.destination.contains("游戏") || work.categoryRaw.contains("游戏")
        } else {
            return catKey == work.destination
                || catKey == work.categoryRaw
                || (!cleanCat.isEmpty && (cleanCat == work.destination || cleanCat == work.categoryRaw))
        }
    }

    private var filteredOnlineWorks: [OnlineWorkEntry] {
        var base = OnlineWorkLifecycle.filterActiveOnlineWorks(works: onlineWorks)
        if selectedOnlineCategory != "全部" {
            base = base.filter { matchesOnlineCategory(work: $0, catKey: selectedOnlineCategory) }
        }
        let filterState = currentOnlineFilterState()
        if filterState.activeCount > 0 {
            base = base.filter { filterState.matches(work: $0) }
        }
        guard !searchQuery.isEmpty else { return base }
        return base.filter { entry in
            entry.title.localizedCaseInsensitiveContains(searchQuery)
                || entry.destination.localizedCaseInsensitiveContains(searchQuery)
                || entry.categoryRaw.localizedCaseInsensitiveContains(searchQuery)
                || entry.subCategory.localizedCaseInsensitiveContains(searchQuery)
                || entry.thirdCategory.localizedCaseInsensitiveContains(searchQuery)
                || entry.month.localizedCaseInsensitiveContains(searchQuery)
                || entry.season.localizedCaseInsensitiveContains(searchQuery)
                || entry.flowType.localizedCaseInsensitiveContains(searchQuery)
                || entry.tags.contains(where: { $0.localizedCaseInsensitiveContains(searchQuery) })
                || entry.facets.values.contains(where: { vals in vals.contains(where: { $0.localizedCaseInsensitiveContains(searchQuery) }) })
        }
    }

    /// 实际喂给 collectionView 的在线数据 = 过滤结果的前 `onlinePageLimit` 条。
    private var displayedOnlineWorks: [OnlineWorkEntry] {
        Array(filteredOnlineWorks.prefix(onlinePageLimit))
    }

    /// 还有没有更多可加载（决定要不要渲染「加载更多」页脚）
    private var hasMoreOnline: Bool { filteredOnlineWorks.count > onlinePageLimit }

    init(library: WorkLibrary) {
        self.library = library
        super.init(nibName: nil, bundle: nil)
    }

    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    override func viewDidLoad() {
        super.viewDidLoad()
        if let rawTab = UserDefaults.standard.string(forKey: prefSourceTabKey),
           let savedTab = SourceTab(rawValue: rawTab) {
            activeSourceTab = savedTab
        } else {
            activeSourceTab = UserDefaults.standard.bool(forKey: prefOnlineModeKey) ? .online : .localWork
        }
        NotificationCenter.default.addObserver(self, selector: #selector(handleAppWillEnterForeground),
                                               name: UIApplication.willEnterForegroundNotification, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(handleGalleryRouteChange),
                                               name: OnlineGalleryClient.routeChanged, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(handleThemeStyleDidChange),
                                               name: NSNotification.Name("AppThemeStyleDidChange"), object: nil)
        view.backgroundColor = AppColors.background
        configureNavigation()
        configureFilterBar()
        configureCollection()
        configureEmptyView()
        configurePhoneGalleryChild()
        library.onChange = { [weak self] in
            guard let self = self, self.activeSourceTab == .localWork else { return }
            self.render()
        }

        // 监听电脑端或其他设备发起的视图切换（图标/列表/对比实时联动）
        OnlineGalleryClient.shared.onRemoteViewStateChanged = { [weak self] state in
            guard let self = self,
                  let remoteMode = GalleryViewMode(rawValue: state.viewMode),
                  remoteMode != self.currentViewMode else { return }
            self.applyViewMode(remoteMode, syncToServer: false, remoteSource: state.updatedBy)
        }

        migrateLegacyOnlineFiltersIfNeeded()
        if activeSourceTab == .phoneGallery {
            applyPhoneGallerySurface(true)
            phoneGalleryVC.onShown()
        } else if isOnlineMode {
            var slot = currentOnlineFilterState()
            if !slot.autoMemory {
                slot.clearFilters()
                onlineFilterMemory.setState(slot, for: selectedOnlineCategory)
            }
            if !slot.sortMode.isEmpty {
                currentSortKey = slot.sortMode
                updateSortButtonStyle()
            }
            updateFilterButtonStyle()
            updateActiveFilterChipsBar()
            applyPhoneGallerySurface(false)
            // 【体感加速】先读本地快照进内存（几十毫秒级），再后台拉最新；
            // 最新列表请求统一由 viewWillAppear 发起，避免首屏重复请求。
            primeOnlineDataFromSnapshot()
            LanDiscovery.shared.probeBeacon { _ in }
        } else {
            applyPhoneGallerySurface(false)
            render()
        }
    }

    @objc private func openTransfer() {
        navigationController?.pushViewController(TransferViewController(), animated: true)
    }

    // MARK: - DSH-111 在线相册自动刷新与跨端视图联动
    private var autoRefreshTimer: Timer?
    private var lastUserTouchAt: Date = .distantPast
    private var lastServerFingerprint: String?

    private func startOnlineAutoRefresh() {
        stopOnlineAutoRefresh()
        lastServerFingerprint = nil   // 第一轮只记指纹（viewWillAppear 刚刷过列表）
        // 与 Android 的自动探测间隔一致。这里只是后台检查，不应每几秒打扰用户。
        autoRefreshTimer = Timer.scheduledTimer(withTimeInterval: 30, repeats: true) { [weak self] _ in
            guard let self = self else { return }
            // 无论是否正在滑动，都可以轻量同步视图状态与指纹（作品列表仅在非交互时重刷）
            self.pollForOnlineChanges()
        }
    }

    private func stopOnlineAutoRefresh() {
        autoRefreshTimer?.invalidate()
        autoRefreshTimer = nil
    }

    /// 现在适不适合自动刷新：在线首屏 + 在前台 + 没在搜索 + 没在滑动 + 没刚动过
    private func canAutoRefreshNow() -> Bool {
        guard isOnlineMode else { return false }
        guard UIApplication.shared.applicationState == .active else { return false }
        if workSearchBar.isFirstResponder { return false }
        if collectionView.isDragging || collectionView.isDecelerating {
            noteUserTouch()
            return false
        }
        if Date().timeIntervalSince(lastUserTouchAt) < 8 { return false }
        return true
    }

    private func noteUserTouch() {
        lastUserTouchAt = Date()
    }

    /// 问一句「变了吗」（同时捎带拉取跨端 viewState 同步），不变就什么都不做
    private func pollForOnlineChanges() {
        guard UIApplication.shared.applicationState == .active else { return }
        OnlineGalleryClient.shared.fetchServerFingerprint { [weak self] result in
            guard let self = self else { return }
            guard case .success(let fingerprint) = result else {
                // 电脑关机、换网段或旧地址失效时，定时指纹探测也负责触发受退避控制的重发现。
                if self.canAutoRefreshNow() { self.tryAutoDiscoverPc() }
                return
            }
            guard self.canAutoRefreshNow() else { return }                 // 请求期间用户开始操作了
            let first = self.lastServerFingerprint == nil
            let same = fingerprint == self.lastServerFingerprint
            self.lastServerFingerprint = fingerprint
            if first {
                // First poll may trail the background scan; reload once if the list revision is old.
                if OnlineGalleryClient.shared.hasServerScanAdvancedSinceLastWorksFetch() {
                    self.loadOnlineData(silent: true)
                }
                return
            }
            if same { return }
            self.loadOnlineData(silent: true)
        }
    }

    override func viewWillAppear(_ animated: Bool) {
        super.viewWillAppear(animated)
        updateLiveStatusButton()
        if activeSourceTab == .phoneGallery {
            phoneGalleryVC.onShown()
        } else if isOnlineMode {
            startOnlineAutoRefresh()   // DSH-111：前台期间周期探测，有新作品自动出现
            loadOnlineData(silent: true)
            let beforeUrl = OnlineGalleryClient.shared.resolveBaseUrl()
            LanDiscovery.shared.probeBeacon { [weak self] found in
                guard let self = self, self.isOnlineMode else { return }
                if let found = found, (found != beforeUrl || self.onlineStatusOverride == "○ 电脑离线") {
                    self.loadOnlineData(silent: true)
                }
            }
        } else {
            render()
        }
    }

    override func viewWillDisappear(_ animated: Bool) {
        liveQuickMenu.dismiss()
        super.viewWillDisappear(animated)
        stopOnlineAutoRefresh()        // DSH-111：离开页面立刻停表，不在后台空转耗电
    }

    override func viewDidAppear(_ animated: Bool) {
        super.viewDidAppear(animated)
        if activeSourceTab == .localWork {
            showInitialFolderPromptIfNeeded()
        }
    }
    @objc private func handleAppWillEnterForeground() {
        if activeSourceTab == .phoneGallery {
            phoneGalleryVC.onShown()
        } else if isOnlineMode {
            let beforeUrl = OnlineGalleryClient.shared.resolveBaseUrl()
            LanDiscovery.shared.probeBeacon { [weak self] found in
                guard let self = self, self.isOnlineMode else { return }
                if let found = found, (found != beforeUrl || self.onlineStatusOverride == "○ 电脑离线") {
                    self.loadOnlineData(silent: true)
                }
            }
            loadOnlineData(silent: true)
        }
    }

    @objc private func handleGalleryRouteChange() {
        guard isOnlineMode, viewIfLoaded?.window != nil, UIApplication.shared.applicationState == .active else { return }
        autoDiscoverRetryDelay = 15
        let beforeUrl = OnlineGalleryClient.shared.resolveBaseUrl()
        LanDiscovery.shared.probeBeacon { [weak self] found in
            guard let self = self, self.isOnlineMode else { return }
            if let found = found, (found != beforeUrl || self.onlineStatusOverride == "○ 电脑离线") {
                self.loadOnlineData(silent: true)
            }
        }
        loadOnlineData(silent: true)
    }

    deinit {
        NotificationCenter.default.removeObserver(self)
    }

    private func configurePhoneGalleryChild() {
        addChild(phoneGalleryVC)
        phoneGalleryVC.view.translatesAutoresizingMaskIntoConstraints = false
        phoneGalleryVC.view.isHidden = true
        view.addSubview(phoneGalleryVC.view)
        NSLayoutConstraint.activate([
            phoneGalleryVC.view.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor),
            phoneGalleryVC.view.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            phoneGalleryVC.view.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            phoneGalleryVC.view.bottomAnchor.constraint(equalTo: view.bottomAnchor)
        ])
        phoneGalleryVC.didMove(toParent: self)
    }

    private func makePillIconButton(_ symbol: AlbumToolbarSymbol, label: String, action: Selector) -> UIButton {
        let btn = UIButton(type: .system)
        btn.translatesAutoresizingMaskIntoConstraints = false
        btn.layer.cornerRadius = 15
        btn.imageView?.contentMode = .scaleAspectFit
        btn.accessibilityLabel = label
        btn.addTarget(self, action: action, for: .touchUpInside)
        NSLayoutConstraint.activate([
            btn.widthAnchor.constraint(equalToConstant: 30),
            btn.heightAnchor.constraint(equalToConstant: 30)
        ])
        return btn
    }

    private func configureNavigation() {
        navigationItem.backBarButtonItem = UIBarButtonItem(title: "返回", style: .plain, target: nil, action: nil)
        navigationItem.titleView = nil

        // 顶部左侧 3 模式直切滑块胶囊（FlClash 玻璃滑块，支持点击与连续滑动）：💻 电脑在线 | 📱 手机本地库 | 🖼️ 手机相册
        modeSlidingBar.translatesAutoresizingMaskIntoConstraints = false
        modeSlidingBar.setSegments([
            SlidingGlassBar.Segment(title: "", accessibilityLabel: "电脑在线作品（长按配服务器）",
                                    image: AlbumToolbarIcon.image(.computer, color: .black)),
            SlidingGlassBar.Segment(title: "", accessibilityLabel: "手机本地作品库",
                                    image: AlbumToolbarIcon.image(.phone, color: .black)),
            SlidingGlassBar.Segment(title: "", accessibilityLabel: "手机相册（本地图片与实况工坊）",
                                    image: AlbumToolbarIcon.image(.gallery, color: .black))
        ], selected: activeSourceTab == .online ? 0 : (activeSourceTab == .phoneGallery ? 2 : 1))
        modeSlidingBar.onSelect = { [weak self] idx, fromScrub in
            guard let self = self else { return }
            let target: SourceTab = idx == 0 ? .online : (idx == 2 ? .phoneGallery : .localWork)
            if fromScrub && target == self.activeSourceTab { return }
            self.switchSourceTab(target)
        }
        modeSlidingBar.onLongPress = { [weak self] idx in
            guard idx == 0 else { return false }
            self?.configureServerUrl()
            return true
        }
        NSLayoutConstraint.activate([
            modeSlidingBar.widthAnchor.constraint(equalToConstant: 118),
            modeSlidingBar.heightAnchor.constraint(equalToConstant: 34)
        ])
        updateModeButtonStyle()

        let rightRow = UIStackView(arrangedSubviews: [
            toolbarButton(.plane, label: "发送", action: #selector(openTransfer)),
            toolbarButton(.trash, label: "回收站", action: #selector(openTrash)),
            toolbarButton(.settings, label: "设置", action: #selector(openSettings))
        ])
        rightRow.axis = .horizontal
        rightRow.alignment = .center
        let capsule = UIView()
        capsule.backgroundColor = AppColors.secondaryBackground
        capsule.layer.cornerRadius = 22
        rightRow.translatesAutoresizingMaskIntoConstraints = false
        capsule.addSubview(rightRow)
        NSLayoutConstraint.activate([
            capsule.widthAnchor.constraint(equalToConstant: 132),
            capsule.heightAnchor.constraint(equalToConstant: 44),
            rightRow.leadingAnchor.constraint(equalTo: capsule.leadingAnchor),
            rightRow.trailingAnchor.constraint(equalTo: capsule.trailingAnchor),
            rightRow.centerYAnchor.constraint(equalTo: capsule.centerYAnchor)
        ])

        navigationItem.leftBarButtonItem = UIBarButtonItem(customView: modeSlidingBar)
        navigationItem.rightBarButtonItem = UIBarButtonItem(customView: capsule)
        modeSlidingBar.accessibilityCustomActions = [
            UIAccessibilityCustomAction(name: "刷新当前相册", target: self,
                                        selector: #selector(refreshFromAccessibility))
        ]
    }

    private func toolbarButton(_ symbol: AlbumToolbarSymbol, label: String, action: Selector) -> UIButton {
        let button = UIButton(type: .system)
        button.translatesAutoresizingMaskIntoConstraints = false
        button.tintColor = AppColors.secondaryText
        button.setImage(AlbumToolbarIcon.image(symbol, color: AppColors.secondaryText), for: .normal)
        button.imageView?.contentMode = .scaleAspectFit
        button.accessibilityLabel = label
        button.addTarget(self, action: action, for: .touchUpInside)
        NSLayoutConstraint.activate([
            button.widthAnchor.constraint(equalToConstant: 44),
            button.heightAnchor.constraint(equalToConstant: 44)
        ])
        return button
    }

    override func traitCollectionDidChange(_ previousTraitCollection: UITraitCollection?) {
        super.traitCollectionDidChange(previousTraitCollection)
        updateModeButtonStyle()
        phoneGalleryVC.refreshAppearance()
        collectionView.visibleCells.forEach { ($0 as? WorkCell)?.refreshDynamicBorders() }
    }

    @objc private func handleThemeStyleDidChange() {
        updateModeButtonStyle()
        phoneGalleryVC.refreshAppearance()
        collectionView.visibleCells.forEach { ($0 as? WorkCell)?.refreshDynamicBorders() }
    }

    private func updateModeButtonStyle() {
        let isDark: Bool
        if #available(iOS 12.0, *) {
            isDark = traitCollection.userInterfaceStyle == .dark
        } else {
            isDark = false
        }
        let idx = activeSourceTab == .online ? 0 : (activeSourceTab == .phoneGallery ? 2 : 1)
        let accent: UIColor
        switch activeSourceTab {
        case .online: accent = AppColors.onlineBlueText
        case .phoneGallery: accent = AppColors.statusWarningText
        case .localWork: accent = AppColors.brandLightText
        }
        modeSlidingBar.setSelectedIndex(idx, animated: true)
        modeSlidingBar.applyAppearance(darkMode: isDark, glassStyle: AppThemePreferences.isFlClashGlass, accentColor: accent)
    }

    @objc private func selectOnlineModeTapped() {
        switchSourceTab(.online)
    }

    @objc private func selectLocalWorkModeTapped() {
        switchSourceTab(.localWork)
    }

    @objc private func selectPhoneGalleryModeTapped() {
        switchSourceTab(.phoneGallery)
    }

    @objc private func toggleMode() {
        switchSourceTab(isOnlineMode ? .localWork : .online)
    }

    private func applyPhoneGallerySurface(_ galleryActive: Bool) {
        phoneGalleryVC.view.isHidden = !galleryActive
        onlineStatusLabel.isHidden = galleryActive
        localFilesButton.isHidden = activeSourceTab != .localWork
        liveStatusButton.isHidden = galleryActive
        filterContainerView.isHidden = galleryActive
        filterScrollView.isHidden = galleryActive
        searchRowContainer.isHidden = galleryActive
        workSearchBar.isHidden = galleryActive
        onlineViewModeButton.isHidden = galleryActive
        onlineFilterButton.isHidden = galleryActive
        onlineSortButton.isHidden = galleryActive
        if galleryActive {
            activeFilterChipsContainer.isHidden = true
            activeFilterChipsHeightConstraint?.constant = 0
            activeFilterChipsTopConstraint?.constant = 0
            setWorkHeaderCollapsed(false, animated: false)
            collectionView.isHidden = true
            emptyStack.isHidden = true
            view.bringSubviewToFront(phoneGalleryVC.view)
        } else {
            updateActiveFilterChipsBar()
            updateLiveStatusButton()
        }
    }

    private func switchSourceTab(_ tab: SourceTab) {
        if tab == activeSourceTab {
            if tab == .online {
                showToast("正在刷新电脑在线作品…")
                loadOnlineData(silent: false)
            } else if tab == .phoneGallery {
                phoneGalleryVC.refreshGallery()
            }
            return
        }
        activeSourceTab = tab
        UserDefaults.standard.set(tab.rawValue, forKey: prefSourceTabKey)
        UserDefaults.standard.set(isOnlineMode, forKey: prefOnlineModeKey)
        updateModeButtonStyle()
        setWorkHeaderCollapsed(false, animated: false)

        switch tab {
        case .online:
            var slot = currentOnlineFilterState()
            if !slot.autoMemory {
                slot.clearFilters()
                onlineFilterMemory.setState(slot, for: selectedOnlineCategory)
            }
            if !slot.sortMode.isEmpty {
                currentSortKey = slot.sortMode
            }
            updateSortButtonStyle()
            updateFilterButtonStyle()
            applyPhoneGallerySurface(false)
            primeOnlineDataFromSnapshot()
            onlineStatusOverride = "◌ 正在连接电脑"
            updateOnlineStatusHint()
            renderOnlineUI()
            showToast("已切换到：💻 电脑在线相册")
            loadOnlineData()
            startOnlineAutoRefresh()
        case .localWork:
            stopOnlineAutoRefresh()
            applyPhoneGallerySurface(false)
            onlineLoadGeneration += 1
            collectionView.refreshControl?.endRefreshing()
            onlineStatusOverride = nil
            showToast("已切换到：📱 手机本地作品库")
            render()
        case .phoneGallery:
            stopOnlineAutoRefresh()
            onlineLoadGeneration += 1
            collectionView.refreshControl?.endRefreshing()
            onlineStatusOverride = nil
            applyPhoneGallerySurface(true)
            phoneGalleryVC.onShown()
            showToast("已切换到：🖼️ 手机相册（本地图片与实况工坊）")
        }
    }

    /// 顶栏「刷新」按钮 —— 按当前 3 模式分流。
    @objc private func refreshFromAccessibility() -> Bool {
        refreshCurrent()
        return true
    }

    @objc private func refreshCurrent() {
        switch activeSourceTab {
        case .phoneGallery:
            showToast("正在刷新本机相册")
            phoneGalleryVC.refreshGallery()
        case .online:
            showToast("正在刷新电脑作品…")
            loadOnlineData(silent: false)
        case .localWork:
            showToast("正在刷新作品")
            library.refresh(showConfirmation: true)
        }
    }

    @objc private func configureServerUrl() {
        let vc = ServerAddressSettingsViewController()
        vc.onSavedAndRefresh = { [weak self] in
            guard let self = self else { return }
            self.onlineWorks = []
            self.onlineCategories = []
            self.onlineStages = []
            self.onlineStatusOverride = nil
            self.pendingApprovalPromptOnSwitch = true
            if self.isOnlineMode {
                self.renderOnlineUI()
                self.loadOnlineData(silent: false)
            } else {
                self.switchSourceTab(.online)
            }
        }
        let nav = UINavigationController(rootViewController: vc)
        nav.modalPresentationStyle = .formSheet
        present(nav, animated: true)
    }

    private func toolbarItem(_ symbol: AlbumToolbarSymbol, label: String, action: Selector) -> UIBarButtonItem {
        let button = UIButton(type: .system)
        button.frame = CGRect(x: 0, y: 0, width: 38, height: 38)
        // DSH-097：与 toolbarButton 同设计 —— 38pt 半圆 + 浅绿实色 + 深绿图标。
        button.backgroundColor = AppColors.brandLightBg
        button.layer.cornerRadius = 19
        button.setImage(AlbumToolbarIcon.image(symbol, color: AppColors.brandLightText), for: .normal)
        button.imageView?.contentMode = .scaleAspectFit
        button.accessibilityLabel = label
        button.addTarget(self, action: action, for: .touchUpInside)
        NSLayoutConstraint.activate([
            button.widthAnchor.constraint(equalToConstant: 38),
            button.heightAnchor.constraint(equalToConstant: 38)
        ])
        return UIBarButtonItem(customView: button)
    }

    private func configureFilterBar() {
        onlineStatusLabel.translatesAutoresizingMaskIntoConstraints = false
        onlineStatusLabel.font = .systemFont(ofSize: 12, weight: .semibold)
        onlineStatusLabel.textColor = AppColors.brandLightText
        onlineStatusLabel.backgroundColor = AppColors.brandLightBg
        onlineStatusLabel.layer.cornerRadius = 6
        onlineStatusLabel.clipsToBounds = true
        onlineStatusLabel.textAlignment = .left
        onlineStatusLabel.numberOfLines = 1
        onlineStatusLabel.adjustsFontSizeToFitWidth = true
        onlineStatusLabel.minimumScaleFactor = 0.78
        onlineStatusLabel.isAccessibilityElement = true
        onlineStatusLabel.accessibilityIdentifier = "online-status-label"
        onlineStatusLabel.addGestureRecognizer(UITapGestureRecognizer(target: self, action: #selector(showAlbumAccessHelp)))
        onlineStatusLabel.text = "◌ 正在连接电脑"
        view.addSubview(onlineStatusLabel)
        localFilesButton = UIButton(type: .system)
        localFilesButton.translatesAutoresizingMaskIntoConstraints = false
        localFilesButton.setTitle("文件浏览", for: .normal)
        localFilesButton.setTitleColor(AppColors.secondaryText, for: .normal)
        localFilesButton.titleLabel?.font = .systemFont(ofSize: 12, weight: .medium)
        localFilesButton.addTarget(self, action: #selector(openFiles), for: .touchUpInside)
        localFilesButton.isHidden = activeSourceTab != .localWork
        view.addSubview(localFilesButton)

        liveStatusButton.translatesAutoresizingMaskIntoConstraints = false
        liveStatusButton.titleLabel?.font = .systemFont(ofSize: 11.5, weight: .bold)
        liveStatusButton.layer.cornerRadius = 14
        liveStatusButton.clipsToBounds = true
        liveStatusButton.contentEdgeInsets = UIEdgeInsets(top: 0, left: 8, bottom: 0, right: 8)
        liveStatusButton.setContentHuggingPriority(.required, for: .horizontal)
        liveStatusButton.setContentCompressionResistancePriority(.required, for: .horizontal)
        liveStatusButton.addTarget(self, action: #selector(liveStatusTapped), for: .touchUpInside)
        let liveLP = UILongPressGestureRecognizer(target: self, action: #selector(liveStatusLongPressed(_:)))
        liveLP.minimumPressDuration = 0.35
        liveStatusButton.addGestureRecognizer(liveLP)
        view.addSubview(liveStatusButton)
        updateLiveStatusButton()

        filterContainerView = UIView()
        filterContainerView.translatesAutoresizingMaskIntoConstraints = false
        filterContainerView.clipsToBounds = true
        view.addSubview(filterContainerView)

        filterScrollView = UIScrollView()
        filterScrollView.translatesAutoresizingMaskIntoConstraints = false
        filterScrollView.showsHorizontalScrollIndicator = false
        filterScrollView.alwaysBounceHorizontal = false
        filterContainerView.addSubview(filterScrollView)

        filterStackView = UIStackView()
        filterStackView.translatesAutoresizingMaskIntoConstraints = false
        filterStackView.axis = .horizontal
        filterStackView.spacing = 4
        filterStackView.alignment = .center
        filterStackView.distribution = .fill
        filterStackView.isLayoutMarginsRelativeArrangement = true
        filterStackView.layoutMargins = UIEdgeInsets(top: 3, left: 4, bottom: 3, right: 4)
        filterScrollView.addSubview(filterStackView)

        filterTopConstraint = filterContainerView.topAnchor.constraint(equalTo: onlineStatusLabel.bottomAnchor, constant: 6)
        filterHeightConstraint = filterContainerView.heightAnchor.constraint(equalToConstant: 36)

        NSLayoutConstraint.activate([
            onlineStatusLabel.leadingAnchor.constraint(equalTo: view.leadingAnchor, constant: 16),
            onlineStatusLabel.trailingAnchor.constraint(equalTo: localFilesButton.leadingAnchor, constant: -4),
            localFilesButton.trailingAnchor.constraint(equalTo: liveStatusButton.leadingAnchor, constant: -8),
            localFilesButton.centerYAnchor.constraint(equalTo: onlineStatusLabel.centerYAnchor),
            localFilesButton.widthAnchor.constraint(equalToConstant: 58),
            localFilesButton.heightAnchor.constraint(equalToConstant: 36),
            onlineStatusLabel.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor, constant: 4),
            onlineStatusLabel.heightAnchor.constraint(equalToConstant: 28),

            liveStatusButton.trailingAnchor.constraint(equalTo: view.trailingAnchor, constant: -16),
            liveStatusButton.centerYAnchor.constraint(equalTo: onlineStatusLabel.centerYAnchor),
            liveStatusButton.heightAnchor.constraint(equalToConstant: 28),

            filterContainerView.leadingAnchor.constraint(equalTo: view.leadingAnchor, constant: 16),
            filterContainerView.trailingAnchor.constraint(equalTo: view.trailingAnchor, constant: -16),
            filterTopConstraint,
            filterHeightConstraint,

            filterScrollView.topAnchor.constraint(equalTo: filterContainerView.topAnchor),
            filterScrollView.leadingAnchor.constraint(equalTo: filterContainerView.leadingAnchor),
            filterScrollView.trailingAnchor.constraint(equalTo: filterContainerView.trailingAnchor),
            filterScrollView.heightAnchor.constraint(equalToConstant: 36),

            filterStackView.leadingAnchor.constraint(equalTo: filterScrollView.contentLayoutGuide.leadingAnchor),
            filterStackView.trailingAnchor.constraint(equalTo: filterScrollView.contentLayoutGuide.trailingAnchor),
            filterStackView.topAnchor.constraint(equalTo: filterScrollView.contentLayoutGuide.topAnchor),
            filterStackView.bottomAnchor.constraint(equalTo: filterScrollView.contentLayoutGuide.bottomAnchor),
            filterStackView.heightAnchor.constraint(equalTo: filterScrollView.frameLayoutGuide.heightAnchor)
        ])
    }

    private func updateLiveStatusButton() {
        let on = AutoLivePreferences.isEnabled
        if on {
            liveStatusButton.setTitle("● LIVE 开", for: .normal)
            liveStatusButton.setTitleColor(AppColors.brandLightText, for: .normal)
            liveStatusButton.backgroundColor = AppColors.brandLightBg
        } else {
            liveStatusButton.setTitle("LIVE 关", for: .normal)
            liveStatusButton.setTitleColor(AppColors.secondaryText, for: .normal)
            liveStatusButton.backgroundColor = AppColors.secondaryBackground
        }
    }

    @objc private func liveStatusTapped() {
        let next = !AutoLivePreferences.isEnabled
        AutoLivePreferences.isEnabled = next
        updateLiveStatusButton()
        let modeName = AutoLivePreferences.motionMode.title
        showToast(next ? "已开启分享自动转实况 · \(modeName)" : "已关闭分享自动转实况")
    }

    @objc private func liveStatusLongPressed(_ gesture: UILongPressGestureRecognizer) {
        let modes = AutoLiveMotionMode.allCases
        let labels = modes.map { $0.title } + ["关闭自动实况"]
        let selected = AutoLivePreferences.isEnabled ? (modes.firstIndex(of: AutoLivePreferences.motionMode) ?? 0) : modes.count
        liveQuickMenu.handle(gesture, labels: labels, selected: selected) { [weak self] index in
            guard let self = self else { return }
            if index == modes.count {
                AutoLivePreferences.isEnabled = false
                self.updateLiveStatusButton()
                self.showToast("已关闭分享自动转实况")
                return
            }
            let mode = modes[index]
            AutoLivePreferences.motionMode = mode
            AutoLivePreferences.isEnabled = true
            self.updateLiveStatusButton()
            self.showToast("已启用：\(mode.title)")
        }
    }

    private func updateOnlineStatusHint() {
        onlineStatusLabel.isHidden = false
        onlineStatusLabel.backgroundColor = .clear
        if isOnlineMode {
            let state = onlineStatusOverride ?? "◌ 正在连接电脑"
            let denied = state == "○ 设备未授权" || state == "○ 设备已被禁用"
            onlineStatusLabel.isUserInteractionEnabled = denied
            onlineStatusLabel.accessibilityTraits = denied ? .button : .staticText
            let hasFilter = currentOnlineFilterState().activeCount > 0
                || !searchQuery.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
            if !denied && state.hasPrefix("●") && hasFilter {
                let activeWorks = OnlineWorkLifecycle.filterActiveOnlineWorks(works: onlineWorks)
                let catTotal = selectedOnlineCategory == "全部"
                    ? activeWorks.count
                    : activeWorks.filter { matchesOnlineCategory(work: $0, catKey: selectedOnlineCategory) }.count
                if catTotal > 0 {
                    let hitCount = filteredOnlineWorks.count
                    onlineStatusLabel.text = "● 命中 \(hitCount) / \(catTotal) 套"
                    onlineStatusLabel.textColor = AppColors.brandLightText
                    return
                }
            }
            onlineStatusLabel.text = denied ? "\(state) · 查看" : state
            onlineStatusLabel.textColor = state.hasPrefix("●") ? AppColors.brandLightText : AppColors.secondaryText
        } else {
            onlineStatusLabel.isUserInteractionEnabled = false
            onlineStatusLabel.accessibilityTraits = .staticText
            onlineStatusLabel.text = "手机本地作品 · \(library.works.count) 套"
            onlineStatusLabel.textColor = AppColors.secondaryText
        }
    }

    @objc private func showAlbumAccessHelp() {
        guard isOnlineMode,
              let state = onlineStatusOverride,
              (state == "○ 设备未授权" || state == "○ 设备已被禁用") else { return }
        let isBanned = state == "○ 设备已被禁用"
        let hostName = OnlineGalleryClient.shared.pairedHostName
        let hostLabel = hostName.isEmpty ? OnlineGalleryClient.shared.resolveBaseUrl() : hostName
        let title = isBanned ? "当前设备已被「\(hostLabel)」禁用" : "电脑相册未授权"
        let message: String
        if isBanned {
            message = "这台手机已被「\(hostLabel)」管理员禁用。请在对应电脑相册的「设备权限 → 已配对设备」将它恢复为「只读」或「读写」后，点击「检查授权」。"
        } else {
            message = "尚未获得「\(hostLabel)」的访问权限。\n\n点击「申请权限」后，请在对应电脑的「设备权限」点击允许；已授权过的电脑可随时切回直接读取。"
        }
        let sheet = UIAlertController(title: title, message: message, preferredStyle: .alert)
        sheet.addAction(UIAlertAction(title: "切换电脑", style: .cancel) { [weak self] _ in
            self?.configureServerUrl()
        })
        sheet.addAction(UIAlertAction(title: "检查授权", style: .default) { [weak self] _ in
            self?.loadOnlineData(silent: false)
        })
        if !isBanned {
            sheet.addAction(UIAlertAction(title: "申请权限", style: .default) { [weak self] _ in
                guard let self = self else { return }
                RemoteRelayProfile.requestLANAccess(pcBaseURL: OnlineGalleryClient.shared.resolveBaseUrl()) { [weak self] result in
                    guard let self = self, self.isOnlineMode else { return }
                    switch result {
                    case .success(true): self.loadOnlineData(silent: false)
                    case .success(false): self.showToast("申请已送达「\(hostLabel)」，请在电脑端批准")
                    case .failure: self.showToast("申请未完成，请确认电脑在线并连接同一 Wi-Fi")
                    }
                }
            })
        }
        present(sheet, animated: true)
    }

    private final class CategoryFilterButton: UIButton {
        var folderKey: String = ""
        var displayLabel: String = ""
        var isPinned: Bool = false
    }

    // ==================== DSH-131: 分类 Tab 智能频次排序与长按 📌 钉住 (iOS) ====================
    private static let keyPinnedCategories = "online_pinned_categories"
    private static let keyCategoryUsagePrefix = "online_cat_usage_"

    private func getPinnedOnlineCategories() -> [String] {
        return UserDefaults.standard.stringArray(forKey: Self.keyPinnedCategories) ?? []
    }

    private func savePinnedOnlineCategories(_ list: [String]) {
        UserDefaults.standard.set(list, forKey: Self.keyPinnedCategories)
    }

    private func getOnlineCategoryUsage(key: String) -> Int {
        return UserDefaults.standard.integer(forKey: Self.keyCategoryUsagePrefix + key)
    }

    private func incrementOnlineCategoryUsage(key: String) {
        guard !key.isEmpty, key != "全部" else { return }
        let cur = getOnlineCategoryUsage(key: key)
        UserDefaults.standard.set(cur + 1, forKey: Self.keyCategoryUsagePrefix + key)
    }

    private func togglePinnedOnlineCategory(key: String, display: String) {
        guard !key.isEmpty, key != "全部" else { return }
        var pinned = getPinnedOnlineCategories()
        if pinned.contains(key) {
            pinned.removeAll { $0 == key }
            showToast("已取消【\(display)】固定")
        } else {
            pinned.append(key)
            showToast("📌 已将【\(display)】固定在前排最前")
        }
        savePinnedOnlineCategories(pinned)
        updateOnlineFilterTitles()
        if let btn = filterButtons[key] {
            let rect = btn.convert(btn.bounds, to: filterScrollView)
            filterScrollView.scrollRectToVisible(rect.insetBy(dx: -20, dy: 0), animated: true)
        }
    }

    @objc private func categoryFilterLongPressed(_ gesture: UILongPressGestureRecognizer) {
        guard gesture.state == .began, let button = gesture.view as? CategoryFilterButton else { return }
        if button.folderKey == "RECYCLE_SENT" { return }
        UIImpactFeedbackGenerator(style: .medium).impactOccurred()
        togglePinnedOnlineCategory(key: button.folderKey, display: button.displayLabel)
    }

    private func stepOnlineCategory(_ step: Int) {
        guard isOnlineMode else { return }
        let buttons = filterStackView.arrangedSubviews.compactMap { $0 as? CategoryFilterButton }
        guard let index = buttons.firstIndex(where: { $0.folderKey == selectedOnlineCategory }),
              buttons.indices.contains(index + step) else { return }
        let target = buttons[index + step]
        filterButtonTapped(target)
        if let current = filterButtons[target.folderKey] {
            filterScrollView.layoutIfNeeded()
            filterScrollView.scrollRectToVisible(current.convert(current.bounds, to: filterScrollView), animated: true)
        }
    }

    @objc private func filterButtonTapped(_ sender: CategoryFilterButton) {
        if sender.folderKey == "RECYCLE_SENT" { return }
        if isOnlineMode {
            guard selectedOnlineCategory != sender.folderKey else { return }
            selectedOnlineCategory = sender.folderKey
            incrementOnlineCategoryUsage(key: sender.folderKey)
            resetOnlinePaging()
            var slot = onlineFilterMemory.state(for: selectedOnlineCategory)
            if !slot.autoMemory {
                slot.clearFilters()
                onlineFilterMemory.setState(slot, for: selectedOnlineCategory)
            }
            if !slot.sortMode.isEmpty && slot.sortMode != currentSortKey {
                currentSortKey = slot.sortMode
                sortOnlineWorksLocally(&onlineWorks, sortKey: currentSortKey)
            }
            updateFilterButtonStyle()
            updateSortButtonStyle()
            updateActiveFilterChipsBar()
            let pinnedList = getPinnedOnlineCategories()
            for (key, btn) in filterButtons {
                let isPin = pinnedList.contains(key)
                applyFilterButtonStyle(btn, isSelected: key == selectedOnlineCategory, isPinned: isPin)
            }
            renderOnlineUI()
        } else {
            guard selectedCategory != sender.folderKey else { return }
            selectedCategory = sender.folderKey
            for (key, btn) in filterButtons {
                applyFilterButtonStyle(btn, isSelected: key == selectedCategory, isPinned: false)
            }
            render()
        }
    }

    private func configureCollection() {
        let layout = UICollectionViewFlowLayout()
        layout.minimumInteritemSpacing = 12
        layout.minimumLineSpacing = 12
        layout.sectionInset = UIEdgeInsets(top: 16, left: 16, bottom: 24, right: 16)
        collectionView = UICollectionView(frame: .zero, collectionViewLayout: layout)
        collectionView.translatesAutoresizingMaskIntoConstraints = false
        collectionView.backgroundColor = AppColors.background
        collectionView.dataSource = self
        collectionView.delegate = self
        collectionView.register(WorkCell.self, forCellWithReuseIdentifier: "WorkCell")
        collectionView.register(LoadMoreFooterView.self,
                               forSupplementaryViewOfKind: UICollectionView.elementKindSectionFooter,
                               withReuseIdentifier: "LoadMoreFooter")
        let refresh = UIRefreshControl()
        refresh.addTarget(self, action: #selector(refreshPulled(_:)), for: .valueChanged)
        collectionView.refreshControl = refresh
        searchRowContainer.translatesAutoresizingMaskIntoConstraints = false
        searchRowContainer.clipsToBounds = true
        view.addSubview(searchRowContainer)

        workSearchBar.translatesAutoresizingMaskIntoConstraints = false
        workSearchBar.delegate = self
        workSearchBar.placeholder = "搜索作品名"
        workSearchBar.searchBarStyle = .minimal
        workSearchBar.autocapitalizationType = .none
        searchRowContainer.addSubview(workSearchBar)
        view.addSubview(collectionView)
        // 视图切换按钮（图标 / 列表 / 对比，与电脑端实时联动）
        onlineViewModeButton.translatesAutoresizingMaskIntoConstraints = false
        onlineViewModeButton.titleLabel?.font = UIFont.systemFont(ofSize: 11.5, weight: .semibold)
        onlineViewModeButton.titleLabel?.adjustsFontSizeToFitWidth = true
        onlineViewModeButton.layer.cornerRadius = 8
        onlineViewModeButton.accessibilityLabel = "视图切换（图标/列表/对比）"
        onlineViewModeButton.addTarget(self, action: #selector(viewModeButtonTapped(_:)), for: .touchUpInside)
        let vmLongPress = UILongPressGestureRecognizer(target: self, action: #selector(viewModeButtonLongPressed(_:)))
        vmLongPress.minimumPressDuration = 0.35
        onlineViewModeButton.addGestureRecognizer(vmLongPress)
        searchRowContainer.addSubview(onlineViewModeButton)
        updateViewModeButtonStyle()

        // 多选标签筛选按钮（放在视图按钮与排序按钮之间）
        onlineFilterButton.translatesAutoresizingMaskIntoConstraints = false
        onlineFilterButton.titleLabel?.font = UIFont.systemFont(ofSize: 11.5, weight: .semibold)
        onlineFilterButton.titleLabel?.adjustsFontSizeToFitWidth = true
        onlineFilterButton.layer.cornerRadius = 8
        onlineFilterButton.accessibilityLabel = "多选标签筛选"
        onlineFilterButton.addTarget(self, action: #selector(onlineTagFilterButtonTapped(_:)), for: .touchUpInside)
        searchRowContainer.addSubview(onlineFilterButton)
        updateFilterButtonStyle()

        // DSH-112：排序按钮放在搜索框最右侧（与 Android「搜索框右侧排序按钮」同一位置）
        onlineSortButton.translatesAutoresizingMaskIntoConstraints = false
        onlineSortButton.titleLabel?.font = UIFont.systemFont(ofSize: 11.5, weight: .semibold)
        onlineSortButton.titleLabel?.adjustsFontSizeToFitWidth = true
        onlineSortButton.layer.cornerRadius = 8
        onlineSortButton.accessibilityLabel = "排序方式"
        onlineSortButton.addTarget(self, action: #selector(sortButtonTapped(_:)), for: .touchUpInside)
        searchRowContainer.addSubview(onlineSortButton)
        updateSortButtonStyle()

        searchTopConstraint = searchRowContainer.topAnchor.constraint(equalTo: filterContainerView.bottomAnchor, constant: 2)
        searchHeightConstraint = searchRowContainer.heightAnchor.constraint(equalToConstant: 40)

        activeFilterChipsContainer.translatesAutoresizingMaskIntoConstraints = false
        activeFilterChipsContainer.clipsToBounds = true
        activeFilterChipsContainer.isHidden = true
        view.addSubview(activeFilterChipsContainer)

        activeFilterChipsScroll.translatesAutoresizingMaskIntoConstraints = false
        activeFilterChipsScroll.showsHorizontalScrollIndicator = false
        activeFilterChipsScroll.alwaysBounceHorizontal = false
        activeFilterChipsContainer.addSubview(activeFilterChipsScroll)

        activeFilterChipsStack.translatesAutoresizingMaskIntoConstraints = false
        activeFilterChipsStack.axis = .horizontal
        activeFilterChipsStack.spacing = 6
        activeFilterChipsStack.alignment = .center
        activeFilterChipsScroll.addSubview(activeFilterChipsStack)

        activeFilterChipsTopConstraint = activeFilterChipsContainer.topAnchor.constraint(equalTo: searchRowContainer.bottomAnchor, constant: 0)
        activeFilterChipsHeightConstraint = activeFilterChipsContainer.heightAnchor.constraint(equalToConstant: 0)
        collectionTopConstraint = collectionView.topAnchor.constraint(equalTo: activeFilterChipsContainer.bottomAnchor, constant: 4)

        NSLayoutConstraint.activate([
            searchRowContainer.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            searchRowContainer.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            searchTopConstraint,
            searchHeightConstraint,

            workSearchBar.leadingAnchor.constraint(equalTo: searchRowContainer.leadingAnchor, constant: 6),
            // 搜索栏右侧并排：视图切换(48) | 筛选(48) | 排序(48)
            workSearchBar.trailingAnchor.constraint(equalTo: onlineViewModeButton.leadingAnchor, constant: -2),
            workSearchBar.topAnchor.constraint(equalTo: searchRowContainer.topAnchor),
            workSearchBar.heightAnchor.constraint(equalToConstant: 40),

            onlineViewModeButton.trailingAnchor.constraint(equalTo: onlineFilterButton.leadingAnchor, constant: -4),
            onlineViewModeButton.centerYAnchor.constraint(equalTo: workSearchBar.centerYAnchor),
            onlineViewModeButton.widthAnchor.constraint(equalToConstant: 48),
            onlineViewModeButton.heightAnchor.constraint(equalToConstant: 30),

            onlineFilterButton.trailingAnchor.constraint(equalTo: onlineSortButton.leadingAnchor, constant: -4),
            onlineFilterButton.centerYAnchor.constraint(equalTo: workSearchBar.centerYAnchor),
            onlineFilterButton.widthAnchor.constraint(equalToConstant: 48),
            onlineFilterButton.heightAnchor.constraint(equalToConstant: 30),

            onlineSortButton.trailingAnchor.constraint(equalTo: searchRowContainer.trailingAnchor, constant: -6),
            onlineSortButton.centerYAnchor.constraint(equalTo: workSearchBar.centerYAnchor),
            onlineSortButton.widthAnchor.constraint(equalToConstant: 48),
            onlineSortButton.heightAnchor.constraint(equalToConstant: 30),

            activeFilterChipsContainer.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            activeFilterChipsContainer.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            activeFilterChipsTopConstraint,
            activeFilterChipsHeightConstraint,

            activeFilterChipsScroll.leadingAnchor.constraint(equalTo: activeFilterChipsContainer.leadingAnchor),
            activeFilterChipsScroll.trailingAnchor.constraint(equalTo: activeFilterChipsContainer.trailingAnchor),
            activeFilterChipsScroll.topAnchor.constraint(equalTo: activeFilterChipsContainer.topAnchor),
            activeFilterChipsScroll.bottomAnchor.constraint(equalTo: activeFilterChipsContainer.bottomAnchor),

            activeFilterChipsStack.leadingAnchor.constraint(equalTo: activeFilterChipsScroll.leadingAnchor, constant: 12),
            activeFilterChipsStack.trailingAnchor.constraint(equalTo: activeFilterChipsScroll.trailingAnchor, constant: -12),
            activeFilterChipsStack.topAnchor.constraint(equalTo: activeFilterChipsScroll.topAnchor),
            activeFilterChipsStack.bottomAnchor.constraint(equalTo: activeFilterChipsScroll.bottomAnchor),
            activeFilterChipsStack.heightAnchor.constraint(equalTo: activeFilterChipsScroll.heightAnchor),

            collectionView.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            collectionView.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            collectionTopConstraint,
            collectionView.bottomAnchor.constraint(equalTo: view.bottomAnchor)
        ])
    }

    private func setWorkHeaderCollapsed(_ collapsed: Bool, animated: Bool) {
        var want = collapsed
        if want && (activeSourceTab == .phoneGallery || workSearchBar.isFirstResponder) {
            want = false
        }
        guard isWorkHeaderCollapsed != want else { return }
        isWorkHeaderCollapsed = want
        let hasChips = isOnlineMode && !currentOnlineFilterState().activeChips().isEmpty
        filterTopConstraint.constant = want ? 0 : 6
        filterHeightConstraint.constant = want ? 0 : 36
        searchTopConstraint.constant = want ? 0 : 2
        searchHeightConstraint.constant = want ? 0 : 40
        activeFilterChipsTopConstraint.constant = (want || !hasChips) ? 0 : 2
        activeFilterChipsHeightConstraint.constant = (want || !hasChips) ? 0 : 34
        collectionTopConstraint.constant = want ? 2 : 4

        let applyAlpha = {
            let a: CGFloat = want ? 0 : 1
            self.filterContainerView.alpha = a
            self.searchRowContainer.alpha = a
            self.activeFilterChipsContainer.alpha = hasChips ? a : 0
            self.filterContainerView.isUserInteractionEnabled = !want
            self.searchRowContainer.isUserInteractionEnabled = !want
            self.activeFilterChipsContainer.isUserInteractionEnabled = hasChips && !want
        }
        if animated {
            isAnimatingWorkHeader = true
            UIView.animate(withDuration: 0.20, delay: 0, options: [.curveEaseOut, .allowUserInteraction], animations: {
                applyAlpha()
                self.view.layoutIfNeeded()
            }) { _ in
                self.isAnimatingWorkHeader = false
                self.lastScrollYForHeader = self.collectionView.contentOffset.y
            }
        } else {
            applyAlpha()
            view.layoutIfNeeded()
            isAnimatingWorkHeader = false
            lastScrollYForHeader = collectionView.contentOffset.y
        }
    }

    func scrollViewWillBeginDragging(_ scrollView: UIScrollView) {
        guard scrollView === collectionView else { return }
        lastScrollYForHeader = scrollView.contentOffset.y
    }

    func scrollViewDidScroll(_ scrollView: UIScrollView) {
        guard scrollView === collectionView,
              activeSourceTab != .phoneGallery,
              !isAnimatingWorkHeader,
              !workSearchBar.isFirstResponder else { return }
        let y = scrollView.contentOffset.y
        let maxOffsetY = max(0, scrollView.contentSize.height - scrollView.bounds.height)
        if y <= 10 {
            lastScrollYForHeader = y
            setWorkHeaderCollapsed(false, animated: true)
            return
        }
        if y > maxOffsetY + 4 {
            lastScrollYForHeader = y
            return
        }
        let dy = y - lastScrollYForHeader
        if dy > 14 && y > 48 {
            lastScrollYForHeader = y
            setWorkHeaderCollapsed(true, animated: true)
        } else if dy < -10 {
            lastScrollYForHeader = y
            setWorkHeaderCollapsed(false, animated: true)
        }
    }

    // MARK: - 视图模式切换与电脑端实时联动（图标 grid / 列表 list / 对比 compare）

    private func updateViewModeButtonStyle() {
        onlineViewModeButton.setTitle("视图▾", for: .normal)
        switch currentViewMode {
        case .grid:
            let fg = AppColors.onlineBlueText
            let bg = AppColors.onlineBlueBg
            onlineViewModeButton.backgroundColor = bg
            onlineViewModeButton.setTitleColor(fg, for: .normal)
        case .list:
            let fg = AppColors.listPurpleText
            let bg = AppColors.listPurpleBg
            onlineViewModeButton.backgroundColor = bg
            onlineViewModeButton.setTitleColor(fg, for: .normal)
        case .compare:
            let fg = UIColor.white
            let bg = UIColor(red: 217/255, green: 119/255, blue: 6/255, alpha: 1)
            onlineViewModeButton.backgroundColor = bg
            onlineViewModeButton.setTitleColor(fg, for: .normal)
        }
    }

    @objc private func viewModeButtonTapped(_ sender: UIButton) {
        let sheet = UIAlertController(
            title: "切换视图模式（与电脑端实时联动）",
            message: "选择视图模式后，手机端与电脑端成品库将同步切换；对比视图可逐页同框查看「素材 vs 成品」",
            preferredStyle: .actionSheet
        )
        let allModes: [GalleryViewMode] = [.grid, .list, .compare]
        for mode in allModes {
            let title = (mode == currentViewMode) ? "✓ " + mode.menuTitle : mode.menuTitle
            sheet.addAction(UIAlertAction(title: title, style: .default) { [weak self] _ in
                self?.applyViewMode(mode, syncToServer: true, remoteSource: nil)
            })
        }
        sheet.addAction(UIAlertAction(title: "取消", style: .cancel))
        if let pop = sheet.popoverPresentationController {
            pop.sourceView = onlineViewModeButton
            pop.sourceRect = onlineViewModeButton.bounds
        }
        present(sheet, animated: true)
    }

    @objc private func viewModeButtonLongPressed(_ gesture: UILongPressGestureRecognizer) {
        guard gesture.state == .began else { return }
        UIImpactFeedbackGenerator(style: .medium).impactOccurred()
        let nextMode: GalleryViewMode
        switch currentViewMode {
        case .grid: nextMode = .list
        case .list: nextMode = .compare
        case .compare: nextMode = .grid
        }
        applyViewMode(nextMode, syncToServer: true, remoteSource: nil)
    }

    private func applyViewMode(_ mode: GalleryViewMode, syncToServer: Bool, remoteSource: String?) {
        currentViewMode = mode
        UserDefaults.standard.set(mode.rawValue, forKey: Self.viewModeDefaultsKey)
        updateViewModeButtonStyle()
        collectionView.collectionViewLayout.invalidateLayout()
        collectionView.reloadData()

        if syncToServer {
            OnlineGalleryClient.shared.pushViewState(viewMode: mode.rawValue)
            showToast("已切换：\(mode.shortLabel)视图（已联动电脑端）")
        } else if let src = remoteSource, !src.isEmpty {
            showToast("🔗 已跟随 \(src) 切换为：\(mode.shortLabel)视图")
        } else {
            showToast("🔗 已联动切换为：\(mode.shortLabel)视图")
        }
    }

    // MARK: - 通用多维筛选条 + 独立记忆面板

    private func updateFilterButtonStyle() {
        let activeCount = isOnlineMode ? currentOnlineFilterState().activeCount : (selectedSeasons.count + selectedFlowTypes.count)
        let primaryGreen = AppColors.brandLightText
        let lightGreenBg = AppColors.brandLightBg
        if activeCount > 0 {
            onlineFilterButton.setTitle("筛选(\(activeCount))", for: .normal)
            onlineFilterButton.backgroundColor = AppColors.brandSolidBg
            onlineFilterButton.setTitleColor(.white, for: .normal)
        } else {
            onlineFilterButton.setTitle("筛选▾", for: .normal)
            onlineFilterButton.backgroundColor = lightGreenBg
            onlineFilterButton.setTitleColor(primaryGreen, for: .normal)
        }
    }

    private func updateActiveFilterChipsBar() {
        guard isViewLoaded else { return }
        for sub in activeFilterChipsStack.arrangedSubviews {
            activeFilterChipsStack.removeArrangedSubview(sub)
            sub.removeFromSuperview()
        }
        guard isOnlineMode, activeSourceTab != .phoneGallery else {
            activeFilterChipsContainer.isHidden = true
            activeFilterChipsTopConstraint?.constant = 0
            activeFilterChipsHeightConstraint?.constant = 0
            return
        }
        var facetLabels: [String: String] = [:]
        for d in (lastFilterOptions?.facetDefs ?? []) {
            facetLabels[d.key] = d.label
        }
        let chips = currentOnlineFilterState().activeChips(facetLabels: facetLabels)
        if chips.isEmpty {
            activeFilterChipsContainer.isHidden = true
            activeFilterChipsTopConstraint?.constant = 0
            activeFilterChipsHeightConstraint?.constant = 0
            return
        }
        for chip in chips {
            let btn = UIButton(type: .system)
            btn.setTitle("\(chip.label) ×", for: .normal)
            btn.titleLabel?.font = UIFont.systemFont(ofSize: 12, weight: .semibold)
            btn.setTitleColor(AppColors.brandLightText, for: .normal)
            btn.backgroundColor = AppColors.brandLightBg
            btn.layer.cornerRadius = 12
            btn.contentEdgeInsets = UIEdgeInsets(top: 4, left: 10, bottom: 4, right: 10)
            btn.accessibilityIdentifier = "\(chip.dim)|\(chip.value)"
            btn.addTarget(self, action: #selector(removeActiveFilterChipTapped(_:)), for: .touchUpInside)
            activeFilterChipsStack.addArrangedSubview(btn)
        }
        let clearBtn = UIButton(type: .system)
        clearBtn.setTitle("清空", for: .normal)
        clearBtn.titleLabel?.font = UIFont.systemFont(ofSize: 12, weight: .medium)
        clearBtn.setTitleColor(AppColors.secondaryText, for: .normal)
        clearBtn.backgroundColor = AppColors.neutralChipBg
        clearBtn.layer.cornerRadius = 12
        clearBtn.contentEdgeInsets = UIEdgeInsets(top: 4, left: 10, bottom: 4, right: 10)
        clearBtn.addTarget(self, action: #selector(clearAllOnlineFiltersTapped), for: .touchUpInside)
        activeFilterChipsStack.addArrangedSubview(clearBtn)

        activeFilterChipsContainer.isHidden = false
        let collapsed = isWorkHeaderCollapsed
        activeFilterChipsTopConstraint?.constant = collapsed ? 0 : 2
        activeFilterChipsHeightConstraint?.constant = collapsed ? 0 : 34
        activeFilterChipsContainer.alpha = collapsed ? 0 : 1
        activeFilterChipsContainer.isUserInteractionEnabled = !collapsed
    }

    @objc private func removeActiveFilterChipTapped(_ sender: UIButton) {
        guard let raw = sender.accessibilityIdentifier,
              let sep = raw.firstIndex(of: "|") else { return }
        let dim = String(raw[..<sep])
        let value = String(raw[raw.index(after: sep)...])
        var state = currentOnlineFilterState()
        state.toggle(dim: dim, value: value)
        saveCurrentOnlineFilterState(state)
        updateFilterButtonStyle()
        updateActiveFilterChipsBar()
        resetOnlinePaging()
        renderOnlineUI()
    }

    @objc private func clearAllOnlineFiltersTapped() {
        var state = currentOnlineFilterState()
        state.clearFilters()
        saveCurrentOnlineFilterState(state)
        updateFilterButtonStyle()
        updateActiveFilterChipsBar()
        resetOnlinePaging()
        renderOnlineUI()
        showToast("已清空当前分类的筛选条件")
    }

    private func updateSortButtonStyle() {
        onlineSortButton.setTitle("排序▾", for: .normal)
        let isCustom = (currentSortKey != "time_desc")
        if isCustom {
            let fg = AppColors.brandLightText
            let bg = AppColors.brandLightBg
            onlineSortButton.backgroundColor = bg
            onlineSortButton.setTitleColor(fg, for: .normal)
        } else {
            onlineSortButton.backgroundColor = AppColors.neutralChipBg
            onlineSortButton.setTitleColor(AppColors.neutralChipText, for: .normal)
        }
    }

    @objc private func onlineTagFilterButtonTapped(_ sender: UIButton) {
        if isOnlineMode {
            let activeWorks = OnlineWorkLifecycle.filterActiveOnlineWorks(works: onlineWorks)
            let catWorks: [OnlineWorkEntry]
            if selectedOnlineCategory == "全部" || selectedOnlineCategory.isEmpty {
                catWorks = activeWorks
            } else {
                catWorks = activeWorks.filter { matchesOnlineCategory(work: $0, catKey: selectedOnlineCategory) }
            }
            let sheetVC = OnlineFilterSheetViewController(
                categoryKey: selectedOnlineCategory,
                categoryWorks: catWorks,
                filterOptions: lastFilterOptions,
                initialState: currentOnlineFilterState()
            )
            sheetVC.onApplyState = { [weak self] newState in
                guard let self = self else { return }
                self.saveCurrentOnlineFilterState(newState)
                self.updateFilterButtonStyle()
                self.updateActiveFilterChipsBar()
                self.resetOnlinePaging()
                self.renderOnlineUI()
                if newState.activeCount == 0 {
                    self.showToast("已清空当前分类筛选，显示全部作品")
                } else {
                    self.showToast("筛选已生效：匹配 \(self.filteredOnlineWorks.count) 套作品")
                }
            }
            sheetVC.modalPresentationStyle = .overFullScreen
            sheetVC.modalTransitionStyle = .crossDissolve
            present(sheetVC, animated: true)
            return
        }

        var seasonCounts: [String: Int] = [:]
        var flowCounts: [String: Int] = [:]
        for w in library.works {
            let s = Self.inferLocalWorkSeason("\(w.name) \(w.folderName)")
            let f = Self.inferLocalWorkFlowType("\(w.name) \(w.folderName)")
            seasonCounts[s, default: 0] += 1
            flowCounts[f, default: 0] += 1
        }

        let sheetVC = OnlineFilterSheetViewController(
            seasonOptions: Self.allSeasonOptions,
            flowTypeOptions: Self.allFlowTypeOptions,
            seasonCounts: seasonCounts,
            flowCounts: flowCounts,
            selectedSeasons: selectedSeasons,
            selectedFlowTypes: selectedFlowTypes
        )
        sheetVC.onApply = { [weak self] newSeasons, newFlows in
            guard let self = self else { return }
            self.selectedSeasons = newSeasons
            self.selectedFlowTypes = newFlows
            UserDefaults.standard.set(Array(newSeasons), forKey: Self.filterSeasonsDefaultsKey)
            UserDefaults.standard.set(Array(newFlows), forKey: Self.filterFlowTypesDefaultsKey)
            self.updateFilterButtonStyle()
            self.resetOnlinePaging()
            self.render()
            let totalSelected = newSeasons.count + newFlows.count
            if totalSelected == 0 {
                self.showToast("已重置标签筛选，显示全部作品")
            } else {
                self.showToast("筛选已生效：匹配 \(self.filteredWorks.count) 套作品")
            }
        }
        sheetVC.modalPresentationStyle = .overFullScreen
        sheetVC.modalTransitionStyle = .crossDissolve
        present(sheetVC, animated: true)
    }

    // MARK: - DSH-112 在线相册排序（对齐 Android SORT_MENU）

    private func sortKeyLabel(_ key: String) -> String {
        switch key {
        case "time_desc": return "最新▾"
        case "time_asc":  return "最早▾"
        case "name_asc":  return "名称A▾"
        case "name_desc": return "名称Z▾"
        case "size_desc": return "多图▾"
        case "size_asc":  return "少图▾"
        default: return "最新▾"
        }
    }

    @objc private func sortButtonTapped(_ sender: UIButton) {
        let sheet = UIAlertController(title: "排序方式", message: nil, preferredStyle: .actionSheet)
        for pair in sortMenu {
            // 当前选中的那项打勾 —— 用户口径「选中后有个状态显示就行」
            let title = (pair.key == currentSortKey) ? "✓ " + pair.label : pair.label
            sheet.addAction(UIAlertAction(title: title, style: .default) { [weak self] _ in
                self?.applySortKey(pair.key)
            })
        }
        sheet.addAction(UIAlertAction(title: "取消", style: .cancel))
        // ⚠️ iPad 上 actionSheet 不设 popover 会直接崩溃（UIDevice 通用防护）
        if let pop = sheet.popoverPresentationController {
            pop.sourceView = onlineSortButton
            pop.sourceRect = onlineSortButton.bounds
        }
        present(sheet, animated: true)
    }

    private func sortOnlineWorksLocally(_ list: inout [OnlineWorkEntry], sortKey: String) {
        list.sort { a, b in
            // 2026-10-27 用户定标：手机端被使用过的作品必须置顶，且**最新被使用的那条严格第一**。
            // 旧实现（DSH-178）用 `expireAtMs > now && useCount > 0` 判定「活跃已使用」，但服务端
            // 自 DSH-197 起 expireAtMs 恒为 0 ⇒ 这个条件永远为假，iOS 上已使用作品根本不会置顶；
            // 排序键又用 firstSharedAtMs（首次发送时间），第二次以后再发也排不到最上面。
            // 现在与 Android / 服务端统一：只看 useCount，时间取 lastUsedAtMs。
            let aUsed = (a.useCount > 0)
            let bUsed = (b.useCount > 0)
            if aUsed != bUsed { return aUsed }
            if aUsed {
                let aTime = max(a.lastUsedAtMs, a.firstSharedAtMs)
                let bTime = max(b.lastUsedAtMs, b.firstSharedAtMs)
                if aTime != bTime { return aTime > bTime }
                if a.id != b.id { return a.id < b.id }
                return false
            }
            // 二级规则（DSH-109）：按指定的 sortKey 排序（与 Android / 服务端 SORT_KEYS 统一）
            switch sortKey {
            case "time_desc":
                if a.updatedAt != b.updatedAt { return a.updatedAt > b.updatedAt }
                return a.id < b.id
            case "time_asc":
                if a.updatedAt != b.updatedAt { return a.updatedAt < b.updatedAt }
                return a.id < b.id
            case "name_asc":
                return a.title.localizedCaseInsensitiveCompare(b.title) == .orderedAscending
            case "name_desc":
                return a.title.localizedCaseInsensitiveCompare(b.title) == .orderedDescending
            case "size_desc":
                return a.imageCount > b.imageCount
            case "size_asc":
                return a.imageCount < b.imageCount
            default:
                if a.updatedAt != b.updatedAt { return a.updatedAt > b.updatedAt }
                return a.id < b.id
            }
        }
    }

    private func applySortKey(_ key: String) {
        currentSortKey = key
        UserDefaults.standard.set(key, forKey: LibraryViewController.sortDefaultsKey)
        if isOnlineMode {
            var slot = onlineFilterMemory.state(for: selectedOnlineCategory)
            slot.sortMode = key
            onlineFilterMemory.setState(slot, for: selectedOnlineCategory)
            onlineFilterMemory.saveToDefaults()
        }
        updateSortButtonStyle()
        if isOnlineMode {
            sortOnlineWorksLocally(&onlineWorks, sortKey: key)
            renderOnlineUI()
            loadOnlineData(silent: true)
        } else {
            render()
        }
    }

    private var pendingListWindow: DispatchWorkItem?
    private var lastWindowOffset: CGFloat = 0

    func collectionView(_ collectionView: UICollectionView, willDisplay cell: UICollectionViewCell, forItemAt indexPath: IndexPath) {
        guard isOnlineMode else { return }
        let y = collectionView.contentOffset.y
        let forward = y >= lastWindowOffset
        lastWindowOffset = y
        pendingListWindow?.cancel()
        let work = DispatchWorkItem { [weak self] in
            guard let self = self, self.isOnlineMode, self.collectionView.window != nil else { return }
            let visible = self.collectionView.indexPathsForVisibleItems.map { $0.item }
            guard let first = visible.min(), let last = visible.max() else { return }
            let budget = min(16, max(2, visible.count * 2))
            let entries = self.filteredOnlineWorks
            let start = forward ? last + 1 : max(0, first - budget)
            let end = min(entries.count, forward ? start + budget : first)
            if forward && end > self.onlinePageLimit {
                self.onlinePageLimit += LibraryViewController.onlinePageStep
                self.collectionView.reloadData()
            }
            guard start < end else { return }
            for offset in 0..<(end - start) {
                let entry = entries[forward ? start + offset : end - 1 - offset]
                guard let cover = entry.images.first else { continue }
                OnlineGalleryClient.shared.loadImage(path: cover, workId: entry.id, isThumbnail: true, maxPixel: 200) { _ in }
            }
        }
        pendingListWindow = work
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.08, execute: work)
    }

    // MARK: - DSH-092 C6 在线列表分页（对齐 Android「加载更多作品」）

    func collectionView(_ collectionView: UICollectionView, layout collectionViewLayout: UICollectionViewLayout,
                        referenceSizeForFooterInSection section: Int) -> CGSize {
        guard isOnlineMode, hasMoreOnline else { return .zero }
        return CGSize(width: collectionView.bounds.width, height: 56)
    }

    func collectionView(_ collectionView: UICollectionView,
                        viewForSupplementaryElementOfKind kind: String,
                        at indexPath: IndexPath) -> UICollectionReusableView {
        let view = collectionView.dequeueReusableSupplementaryView(
            ofKind: kind, withReuseIdentifier: "LoadMoreFooter", for: indexPath)
        if kind == UICollectionView.elementKindSectionFooter,
           let footer = view as? LoadMoreFooterView {
            let shown = min(onlinePageLimit, filteredOnlineWorks.count)
            footer.configure(shown: shown, total: filteredOnlineWorks.count)
            footer.onTap = { [weak self] in
                guard let self = self else { return }
                self.onlinePageLimit += LibraryViewController.onlinePageStep
                self.collectionView.reloadData()
            }
        }
        return view
    }

    /// 分类切换 / 搜索词变化 / 重新拉数据 —— 都要回到首屏 30 条，
    /// 否则「翻到第 5 页再切分类」会直接显示第 5 页的 30 条。
    private func resetOnlinePaging() {
        onlinePageLimit = LibraryViewController.onlinePageStep
    }

    private func configureEmptyView() {
        let icon = UILabel()
        icon.text = "▣"
        icon.font = .systemFont(ofSize: 52, weight: .medium)
        icon.textColor = view.tintColor
        emptyHeading.text = library.supportsExternalFolderSelection ? "选择作品总文件夹" : "导入作品素材"
        emptyHeading.font = .boldSystemFont(ofSize: 22)
        emptyHeading.textAlignment = .center
        emptyHeading.numberOfLines = 0
        emptyDetail.numberOfLines = 0
        emptyDetail.textAlignment = .center
        emptyDetail.textColor = AppColors.secondaryText
        emptyActionButton.setTitle(library.supportsExternalFolderSelection ? "选择文件夹" : "导入文件或 ZIP", for: .normal)
        emptyActionButton.titleLabel?.font = .boldSystemFont(ofSize: 17)
        emptyActionButton.backgroundColor = view.tintColor
        emptyActionButton.setTitleColor(.white, for: .normal)
        emptyActionButton.layer.cornerRadius = 12
        emptyActionButton.contentEdgeInsets = UIEdgeInsets(top: 12, left: 24, bottom: 12, right: 24)
        emptyActionButton.addTarget(self, action: #selector(emptyAction), for: .touchUpInside)
        emptyStack.axis = .vertical
        emptyStack.spacing = 16
        emptyStack.alignment = .center
        [icon, emptyHeading, emptyDetail, emptyActionButton].forEach(emptyStack.addArrangedSubview)
        emptyStack.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(emptyStack)
        NSLayoutConstraint.activate([
            emptyStack.centerXAnchor.constraint(equalTo: view.centerXAnchor),
            emptyStack.centerYAnchor.constraint(equalTo: view.centerYAnchor, constant: -30),
            emptyStack.leadingAnchor.constraint(greaterThanOrEqualTo: view.leadingAnchor, constant: 28),
            emptyStack.trailingAnchor.constraint(lessThanOrEqualTo: view.trailingAnchor, constant: -28),
            emptyDetail.widthAnchor.constraint(lessThanOrEqualToConstant: 320)
        ])
    }

    // MARK: - 在线数据加载与渲染

    /// 【体感加速】开机 / 回到前台时，用上次成功的快照先把 UI 填上。
    /// 失败 / 过期 / 解析失败一律静默 —— 后台的 `loadOnlineData()` 仍然会拉一次最新，
    /// 快照只负责「不让用户看到空白的等待」。
    private func primeOnlineDataFromSnapshot() {
        guard let worksData = OnlineListCache.loadWorks() else { return }
        var parsed: [OnlineWorkEntry] = []
        do {
            let json = try JSONSerialization.jsonObject(with: worksData) as? [String: Any] ?? [:]
            if let arr = json["works"] as? [[String: Any]] {
                for w in arr {
                    if let entry = OnlineWorkEntry.from(dict: w) {
                        parsed.append(entry)
                    }
                }
            }
        } catch {
            // 快照损坏：丢掉，下次成功请求会重写。
            NSLog("[ContentView] 在线列表快照解析失败，已丢弃: %@",
                  String(describing: error))
            OnlineListCache.clear()
            return
        }
        if parsed.isEmpty { return }

        // 已经有更新的数据就别用旧快照盖掉（例如 viewWillAppear 里刚刷完）
        if !self.onlineWorks.isEmpty { return }

        var sortedParsed = parsed
        self.sortOnlineWorksLocally(&sortedParsed, sortKey: currentSortKey)
        self.onlineWorks = sortedParsed
        if let catsData = OnlineListCache.loadCategories() {
            if let json = try? JSONSerialization.jsonObject(with: catsData) as? [String: Any],
               let arr = json["categories"] as? [[String: Any]] {
                var cats: [OnlineCategoryItem] = []
                for item in arr {
                    if let n = item["name"] as? String, let c = item["count"] as? Int {
                        cats.append(OnlineCategoryItem(name: n, count: c))
                    }
                }
                if !cats.isEmpty { self.onlineCategories = cats }
            }
        }
        if let filterData = OnlineListCache.loadFilterOptions(),
           let decodedOpts = try? JSONDecoder().decode(OnlineFilterOptionsResult.self, from: filterData) {
            self.lastFilterOptions = decodedOpts
        }
        self.renderOnlineUI()
    }

    /// 与安卓 0.8.41 对齐（2026-09-20 体感加速三件套）：
    /// ① 分类与列表**并行**发出 —— 之前是串行，多一个网络往返；
    /// ② 已有数据时失败**不清屏、不弹错**，只发一条轻量 toast，保留快照；
    /// ③ 完全没有数据（首次冷启动 / 快照丢失）才走「错误 + auto-discover」老路径。
    ///
    /// 【DSH-081 / 0.8.23】判定「有没有数据」的时机被修正为**回包时刻**（见下方注释），
    /// 且无数据时**先 toast + 自愈、自愈失败才弹窗**，消除电脑换网段后的假弹窗。
    /// 【0.8.24 补漏】失败即自愈，**与有没有缓存数据无关** —— 有数据只是改用软提示。
    private func loadOnlineData(silent: Bool = false) {
        onlineLoadGeneration += 1
        let requestGeneration = onlineLoadGeneration
        // 页面已有可用作品时，后台自动刷新不覆盖稳定的“已同步”状态。
        // 首次加载仍显示进度；用户主动下拉/点刷新也仍显示“正在同步”。
        if !silent || onlineWorks.isEmpty {
            onlineStatusOverride = "◌ 正在连接电脑"
            updateOnlineStatusHint()
        }
        OnlineGalleryClient.shared.fetchCategories(refresh: !silent) { [weak self] result in
            guard let self = self,
                  self.isOnlineMode,
                  self.onlineLoadGeneration == requestGeneration else { return }
            if case .success(let categories) = result {
                self.onlineCategories = categories.categories
                self.onlineStages = categories.stages
                self.renderOnlineUI()
            }
        }
        OnlineGalleryClient.shared.fetchFilterOptions { [weak self] result in
            guard let self = self,
                  self.isOnlineMode,
                  self.onlineLoadGeneration == requestGeneration else { return }
            if case .success(let opts) = result {
                self.lastFilterOptions = opts
                self.updateActiveFilterChipsBar()
            }
        }
        OnlineGalleryClient.shared.fetchWorks(sortKey: currentSortKey, refresh: !silent) { [weak self] result in
            guard let self = self,
                  self.isOnlineMode,
                  self.onlineLoadGeneration == requestGeneration else { return }
            self.collectionView.refreshControl?.endRefreshing()
            switch result {
            case .success(let works):
                self.autoDiscoverRetryDelay = 15
                // DSH-135 & DSH-137: 本地状态合并（State Merge）与已使用作品统一置顶
                let now = Date().timeIntervalSince1970 * 1000
                var mergedWorks: [OnlineWorkEntry] = []
                for w in works {
                    var localVers = LocalDispatchedStore.get(workId: w.id)
                    let recentlyClicked = LocalDispatchedStore.isRecentlySaved(workId: w.id, nowMs: now)
                    if w.useCount == 0 && w.dispatchedVersions.isEmpty && w.dispatchedTo.isEmpty && !recentlyClicked {
                        if !localVers.isEmpty {
                            LocalDispatchedStore.clear(workId: w.id)
                            localVers = []
                        }
                        OnlineWorkLifecycle.deletePermanently(id: w.id)
                    }
                    var mergedVers = w.dispatchedVersions
                    var mergedDisp = w.dispatchedTo
                    for lv in localVers {
                        if !mergedVers.contains(lv) { mergedVers.append(lv) }
                        let tag = "iPhone(\(lv))"
                        if !mergedDisp.contains(tag) { mergedDisp.append(tag) }
                    }
                    let rec = OnlineWorkLifecycle.getRecord(id: w.id)
                    let usedCount = max(w.useCount, rec?.useCount ?? 0, mergedVers.count)
                    let expireAt = 0.0
                    var firstShared = w.firstSharedAtMs
                    if firstShared <= 0, let r = rec, r.firstSharedAtMs > 0 {
                        firstShared = r.firstSharedAtMs
                    }
                    let lastUsed = max(w.lastUsedAtMs, rec?.lastUsedAtMs ?? 0, firstShared)
                    let updated = OnlineWorkEntry(
                        id: w.id, title: w.title, destination: w.destination, stage: w.stage,
                        useCount: usedCount, maxUses: w.maxUses, used: w.used || usedCount > 0,
                        remainingUses: max(0, w.maxUses - usedCount),
                        statusLabel: usedCount >= 2 ? "已发送" : (usedCount > 0 ? "已发1次" : w.statusLabel),
                        images: w.images, imageCount: w.imageCount, copyText: w.copyText,
                        hasCopyText: w.hasCopyText, dispatchedTo: mergedDisp,
                        updatedAt: w.updatedAt, garbage: w.garbage, garbageRemark: w.garbageRemark,
                        path: w.path, firstSharedAtMs: firstShared, expireAtMs: expireAt, lastUsedAtMs: lastUsed,
                        originDevice: w.originDevice, dispatchedVersions: mergedVers,
                        season: w.season, flowType: w.flowType, tags: w.tags, workLabels: w.workLabels,
                        sourceImages: w.sourceImages, sourceNames: w.sourceNames,
                        hasSourceCompare: w.hasSourceCompare, maxSimilarity: w.maxSimilarity,
                        similarityTag: w.similarityTag,
                        pipelineBadge: w.pipelineBadge,
                        formattedDate: w.formattedDate,
                        imageCountText: w.imageCountText,
                        videoFilename: w.videoFilename,
                        livePhotos: w.livePhotos,
                        categoryRaw: w.categoryRaw,
                        subCategory: w.subCategory,
                        thirdCategory: w.thirdCategory,
                        month: w.month,
                        facets: w.facets
                    )
                    mergedWorks.append(updated)
                }

                var finalWorks = mergedWorks
                self.sortOnlineWorksLocally(&finalWorks, sortKey: self.currentSortKey)
                self.onlineWorks = finalWorks
                self.onlineStatusOverride = OnlineGalleryClient.shared.isUsingRemoteCatalog
                    ? "● 远程已连接" : "● 局域网已连接"
                self.renderOnlineUI()
            case .failure(let err):
                if OnlineGalleryClient.requiresApproval(err) {
                    let banned = OnlineGalleryClient.isBanned(err)
                    let shouldPopPrompt = self.pendingApprovalPromptOnSwitch
                    self.pendingApprovalPromptOnSwitch = false
                    self.onlineWorks = []
                    self.onlineCategories = []
                    self.onlineStages = []
                    OnlineListCache.clear()
                    self.onlineStatusOverride = banned ? "○ 设备已被禁用" : "○ 设备未授权"
                    if !silent {
                        let msg = banned
                            ? "当前设备已被电脑禁用，请在电脑已配对设备恢复"
                            : "尚未获得该电脑授权，请点击顶部状态条申请权限"
                        self.showToast(msg)
                    }
                    self.renderOnlineUI()
                    if OnlineGalleryClient.shared.pairedHostName.isEmpty {
                        OnlineGalleryClient.shared.fetchServerFingerprint { _ in }
                    }
                    if shouldPopPrompt {
                        self.showAlbumAccessHelp()
                    }
                    return
                }
                // 【DSH-081】「算不算已经有数据」必须在**回包这一刻**采样，不能在发起请求前采样。
                // 冷启动时本地快照 `loadOnlineSnapshot()` 是**异步后到**的：请求发出瞬间
                // onlineWorks 还是空的，快照随后才填上并渲染出列表。旧写法把判定提前到了
                // 请求前，于是出现「列表已经好好显示着 401 套作品，却弹出阻塞式
                // 拉取在线相册失败」——2026-09-21 真机复现（iPhone 12 / iOS 0.8.22）。
                let msg = err.localizedDescription.isEmpty ? "网络超时" : err.localizedDescription
                if !self.onlineWorks.isEmpty {
                    // 有快照 / 旧数据：保留用户已经看到的列表，只做软提示 —— 与安卓「失败不清屏」一致。
                    //
                    // ⚠️ 【0.8.24 补漏，真机实测踩到】**自愈与「数据在不在」无关**：
                    // 数据只决定「用 toast 还是用弹窗」，**绝不能**用它决定「要不要去找新地址」。
                    // 只把 hadData 的采样时机改对、却不在这里补上 tryAutoDiscoverPc()，会导致
                    // 「有快照的用户」在电脑换网段后**永远停在旧地址**（旧版是靠竞态把有数据
                    // 误判成无数据、顺带走了一次自愈才好的）——
                    // 等于把「看得见的弹窗」换成了「看得见的旧列表 + 静默卡死」，反而更糟。
                    // 实测证据：把 customPcServerUrl 写成旧网段 192.168.0.107 后冷启动，
                    // 屏幕无弹窗、列表照旧，30 秒后缓存地址**纹丝不动**。
                    self.showToast("⚠️ 刷新失败：\(msg)（已保留上次内容）")
                    self.onlineStatusOverride = "○ 电脑离线"
                    self.renderOnlineUI()
                    self.tryAutoDiscoverPc()
                } else {
                    // 完全没有数据（首次冷启动或快照损坏）：先走**非阻塞**提示并立刻自愈，
                    // 只有自愈也失败才升级为阻塞弹窗 —— 电脑换网段/IP 这一常见场景从此不再弹错。
                    self.onlineStatusOverride = "○ 电脑离线"
                    self.renderOnlineUI()
                    if silent {
                        // 静默刷新（viewWillAppear / 定时器）：连 toast 都不发，但自愈照跑。
                        self.tryAutoDiscoverPc()
                    } else {
                        self.showToast("⚠️ 正在搜索电脑在线相册…")
                        self.tryAutoDiscoverPc(alertOnFailure: "拉取在线相册失败：\(msg)")
                    }
                }
            }
        }
    }

    /// 连接失败时自动在局域网搜索电脑在线相册服务。
    /// 失败后按 15/30/60/120 秒退避重试，不会永久放弃，也不会短间隔重复扫描。
    ///
    /// 两段式：**先快轨再慢轨**。
    /// ① `probeBeacon`：广播探测电脑信标端口（UDP 45832），电脑收到立刻单播回它**当前**的地址，
    ///    通常 1 秒内命中 —— 电脑换网段/IP 后也能秒级跟上，不再让用户长时间看「拉取失败」；
    /// ② `discover`：整段 /24 单播扫描兜底（20 秒预算），只在快轨没回应时才跑。
    ///
    /// - Parameter alertOnFailure: 非 nil 时表示「这次自愈是用户可见失败的兜底」：
    ///   自愈最终也没找到电脑、或自愈压根没跑起来（冷却/在途），才弹阻塞弹窗。
    private func tryAutoDiscoverPc(alertOnFailure: String? = nil) {
        guard isOnlineMode, UIApplication.shared.applicationState == .active else { return }
        // 自愈没能真正开跑（上一次还在跑 / 退避窗口内）时，不能把错误吞掉 —— 直接如实告知。
        if autoDiscovering {
            if let message = alertOnFailure { showError(message) }
            return
        }
        if Date().timeIntervalSince(lastAutoDiscoverAt) < autoDiscoverRetryDelay {
            if let message = alertOnFailure { showError(message) }
            return
        }
        lastAutoDiscoverAt = Date()
        autoDiscovering = true
        LanDiscovery.shared.probeBeacon { [weak self] probed in
            guard let self = self else { return }
            if let url = probed {
                self.finishAutoDiscover(url: url, viaBeacon: true, alertOnFailure: alertOnFailure)
                return
            }
            LanDiscovery.shared.discover { [weak self] found in
                guard let self = self else { return }
                self.finishAutoDiscover(url: found, viaBeacon: false, alertOnFailure: alertOnFailure)
            }
        }
    }

    private func finishAutoDiscover(url: String?, viaBeacon: Bool, alertOnFailure: String? = nil) {
        autoDiscovering = false
        guard isOnlineMode else { return }
        lastAutoDiscoverAt = Date()
        guard let url = url else {
            // 从失败完成时开始计时，避免 20 秒网段扫描结束后立刻再启动一轮。
            autoDiscoverRetryDelay = min(autoDiscoverRetryDelay * 2, autoDiscoverMaxRetryDelay)
            // 只有「自愈也彻底失败」才允许弹阻塞弹窗；普通场景一律用轻量 toast。
            if let message = alertOnFailure {
                showError(message + "\n暂未搜索到局域网内的电脑在线相册，请确认手机与电脑在同一 Wi-Fi。")
            } else {
                showToast("暂未搜索到电脑在线相册，可稍后再试")
            }
            return
        }
        OnlineGalleryClient.shared.applyDiscoveredBaseUrl(url)
        loadOnlineData(silent: true)
    }

    private func renderOnlineUI() {
        guard isViewLoaded, isOnlineMode else { return }
        // Keep the status bar in sync with the snapshot, refresh result, and failure state.
        // Without this call the label can remain stuck on the last "正在同步" text even
        // after loadOnlineData clears its override and updates onlineWorks.
        updateOnlineStatusHint()
        updateOnlineFilterTitles()
        updateFilterButtonStyle()
        updateActiveFilterChipsBar()
        collectionView.reloadData()
        let items = filteredOnlineWorks
        emptyStack.isHidden = !items.isEmpty
        collectionView.isHidden = items.isEmpty
        if items.isEmpty {
            let hasFilter = currentOnlineFilterState().activeCount > 0 || !searchQuery.isEmpty
            let activeWorks = OnlineWorkLifecycle.filterActiveOnlineWorks(works: onlineWorks)
            let catTotal: Int
            if selectedOnlineCategory == "全部" {
                catTotal = activeWorks.count
            } else {
                catTotal = activeWorks.filter { matchesOnlineCategory(work: $0, catKey: selectedOnlineCategory) }.count
            }
            if hasFilter {
                emptyHeading.text = "当前筛选条件下暂无作品"
                emptyDetail.text = catTotal > 0
                    ? "当前分类共有 \(catTotal) 套作品，已启用的筛选/搜索条件命中 0 套。"
                    : "当前筛选/搜索条件命中 0 套作品。"
                emptyActionButton.setTitle("清空筛选", for: .normal)
            } else {
                emptyHeading.text = "当前电脑分类暂无作品"
                emptyDetail.text = "电脑在线相册没有匹配作品。\n可下拉刷新或长按左上角电脑图标检查连接。"
                emptyActionButton.setTitle("刷新电脑相册", for: .normal)
            }
        }
    }

    private func updateOnlineFilterTitles() {
        for subview in filterStackView.arrangedSubviews {
            filterStackView.removeArrangedSubview(subview)
            subview.removeFromSuperview()
        }
        filterButtons.removeAll()

        let activeWorks = OnlineWorkLifecycle.filterActiveOnlineWorks(works: onlineWorks)
        var counts: [String: Int] = [:]
        for w in activeWorks {
            counts[w.destination, default: 0] += 1
        }

        // 1. 全部 (永久第一位)
        let allTitle = "全部 \(activeWorks.count)"
        let allBtn = createFilterButton(key: "全部", display: "全部", fullTitle: allTitle,
                                        isSelected: selectedOnlineCategory == "全部", isPinned: false)
        filterStackView.addArrangedSubview(allBtn)
        filterButtons["全部"] = allBtn

        // 2. 智能四阶排序 (DSH-131)
        let pinnedList = getPinnedOnlineCategories()
        var rawDict: [String: (display: String, count: Int, isPinned: Bool, score: Int)] = [:]
        for cat in onlineCategories {
            if cat.count <= 0 || cat.name == "全部" { continue }
            let cnt = counts[cat.name] ?? cat.count
            let disp = Self.formatFolderLabel(cat.name)
            let isPinned = pinnedList.contains(cat.name)
            let score = getOnlineCategoryUsage(key: cat.name)
            rawDict[cat.name] = (disp, cnt, isPinned, score)
        }

        var sortedKeys: [String] = []
        // 阶段 1: 📌 钉住项
        for pinKey in pinnedList {
            if rawDict[pinKey] != nil {
                sortedKeys.append(pinKey)
            }
        }
        // 阶段 2: 保持服务端权威分类原始顺序（严禁各设备按本地点击频次打乱，保证多端绝对一致）
        for cat in onlineCategories {
            if !sortedKeys.contains(cat.name) && rawDict[cat.name] != nil {
                sortedKeys.append(cat.name)
            }
        }

        // 依次渲染排好序的按钮
        for key in sortedKeys {
            guard let item = rawDict[key] else { continue }
            let isPinned = item.isPinned
            let titlePrefix = isPinned ? "📌 " : ""
            let fullTitle = "\(titlePrefix)\(item.display) \(item.count)"
            let isSelected = selectedOnlineCategory == key
            let btn = createFilterButton(key: key, display: item.display, fullTitle: fullTitle,
                                         isSelected: isSelected, isPinned: isPinned)
            filterStackView.addArrangedSubview(btn)
            filterButtons[key] = btn
        }

        // 3. 追加「♻️ 已发送」直达按钮，货架首页一眼可见并一键直达
        let sentStage = onlineStages.first(where: { $0.name == "已发送" })
        let sentCnt = sentStage?.count ?? 0
        let sentTitle = sentCnt > 0 ? "♻️ 已发送 \(sentCnt)" : "♻️ 已发送"
        let sentBtn = createFilterButton(key: "RECYCLE_SENT", display: "已发送", fullTitle: sentTitle,
                                         isSelected: false, isPinned: false)
        sentBtn.removeTarget(self, action: #selector(filterButtonTapped(_:)), for: .touchUpInside)
        sentBtn.addTarget(self, action: #selector(openTrash), for: .touchUpInside)
        filterStackView.addArrangedSubview(sentBtn)

        updateOnlineStatusHint()
    }

    // MARK: - 本地模式渲染
    private func render() {
        guard isViewLoaded, activeSourceTab == .localWork else { return }
        updateFilterTitles()
        collectionView.reloadData()
        collectionView.refreshControl?.endRefreshing()
        let noFolder = library.folderName == nil
        let hasFiltered = !filteredWorks.isEmpty
        emptyStack.isHidden = hasFiltered || (!noFolder && library.scanSummary == nil)
        collectionView.isHidden = !hasFiltered
        emptyHeading.text = library.supportsExternalFolderSelection ? "选择作品总文件夹" : "导入作品素材"
        emptyActionButton.setTitle(library.supportsExternalFolderSelection ? "选择文件夹" : "导入文件或 ZIP", for: .normal)
        if noFolder {
            emptyDetail.text = "只需选择一次。点击作品卡片上的平台按钮，会复制对应文案并把全部图片交给系统分享。"
        } else if selectedCategory != WorkCategory.all && !library.works.isEmpty {
            emptyDetail.text = "当前合集没有作品。切回“全部”可查看所有内容。"
        } else {
            emptyDetail.text = library.scanSummary ?? "没有找到同时包含图片和 TXT 的作品文件夹。"
        }
        if let error = library.errorMessage { showError(error) }
        if let message = library.message { showToast(message) }
    }

    static func formatFolderLabel(_ name: String) -> String {
        let trimmed = name.trimmingCharacters(in: .whitespacesAndNewlines)
        if trimmed.isEmpty || trimmed == WorkCategory.all {
            return "全部"
        }
        return trimmed
    }

    private func updateFilterTitles() {
        var folderCounts: [String: Int] = [:]
        var orderedFolders: [String] = []
        for work in library.works {
            let folder = work.folderName.trimmingCharacters(in: .whitespacesAndNewlines)
            if !folder.isEmpty {
                if folderCounts[folder] == nil {
                    orderedFolders.append(folder)
                }
                folderCounts[folder, default: 0] += 1
            }
        }

        if selectedCategory != WorkCategory.all && folderCounts[selectedCategory] == nil {
            selectedCategory = WorkCategory.all
        }

        for subview in filterStackView.arrangedSubviews {
            filterStackView.removeArrangedSubview(subview)
            subview.removeFromSuperview()
        }
        filterButtons.removeAll()

        // 1. 全部
        let allButton = createFilterButton(key: WorkCategory.all, display: "全部", fullTitle: "全部 \(library.works.count)", isSelected: selectedCategory == WorkCategory.all)
        filterStackView.addArrangedSubview(allButton)
        filterButtons[WorkCategory.all] = allButton

        // 2. Dynamic folders
        for folder in orderedFolders {
            let count = folderCounts[folder] ?? 0
            let formatted = Self.formatFolderLabel(folder)
            let fullTitle = "\(formatted) \(count)"
            let isSelected = folder == selectedCategory
            let button = createFilterButton(key: folder, display: formatted, fullTitle: fullTitle, isSelected: isSelected)
            filterStackView.addArrangedSubview(button)
            filterButtons[folder] = button
        }
        filterScrollView.accessibilityLabel = "作品合集分类"
        updateOnlineStatusHint()
    }

    private func createFilterButton(key: String, display: String, fullTitle: String, isSelected: Bool, isPinned: Bool = false) -> UIButton {
        let button = CategoryFilterButton(type: .system)
        button.folderKey = key
        button.displayLabel = display
        button.isPinned = isPinned
        button.translatesAutoresizingMaskIntoConstraints = false
        button.setTitle(fullTitle, for: .normal)
        button.titleLabel?.lineBreakMode = .byClipping
        button.setContentCompressionResistancePriority(.required, for: .horizontal)
        button.contentEdgeInsets = UIEdgeInsets(top: 6, left: 12, bottom: 6, right: 12)
        applyFilterButtonStyle(button, isSelected: isSelected, isPinned: isPinned)
        button.addTarget(self, action: #selector(filterButtonTapped(_:)), for: .touchUpInside)

        if key != "全部" && key != WorkCategory.all {
            let lp = UILongPressGestureRecognizer(target: self, action: #selector(categoryFilterLongPressed(_:)))
            lp.minimumPressDuration = 0.4
            button.addGestureRecognizer(lp)
        }
        return button
    }

    private func applyFilterButtonStyle(_ button: UIButton, isSelected: Bool, isPinned: Bool = false) {
        button.backgroundColor = isSelected ? AppColors.brandLightBg : .clear
        button.setTitleColor(isSelected ? AppColors.brandLightText : AppColors.secondaryText, for: .normal)
        button.titleLabel?.font = .systemFont(ofSize: 12, weight: isSelected ? .semibold : .regular)
        button.layer.cornerRadius = 14
    }

    func collectionView(_ collectionView: UICollectionView, numberOfItemsInSection section: Int) -> Int {
        return isOnlineMode ? displayedOnlineWorks.count : filteredWorks.count
    }

    func collectionView(_ collectionView: UICollectionView, cellForItemAt indexPath: IndexPath) -> UICollectionViewCell {
        let cell = collectionView.dequeueReusableCell(withReuseIdentifier: "WorkCell", for: indexPath) as! WorkCell
        if isOnlineMode {
            // DSH-188：下标兜底（异步刷新竞态曾致 2 次 SIGTRAP 崩溃）
            guard indexPath.item < displayedOnlineWorks.count else { return cell }
            let entry = displayedOnlineWorks[indexPath.item]
            cell.configureOnline(entry, viewMode: currentViewMode)
            cell.onCategoryStep = { [weak self] step in self?.stepOnlineCategory(step) }
            cell.onOnlineShare = { [weak self, weak cell] item in
                self?.shareOnline(entry, item: item, source: cell)
            }
            cell.onOnlinePreview = { [weak self] index, img in
                guard let self = self else { return }
                if self.currentViewMode == .compare {
                    self.openOnlineComparePreview(entry: entry, initialIndex: index)
                } else {
                    self.openOnlinePreview(entry: entry, initialIndex: index, initialImage: img)
                }
            }
            cell.onOnlineComparePreview = { [weak self] index in
                self?.openOnlineComparePreview(entry: entry, initialIndex: index)
            }
            cell.onOnlineDelete = { [weak self] in
                self?.confirmDeleteOnline(entry)
            }
            cell.onOnlineReset = { [weak self] in
                self?.confirmResetOnline(entry)
            }
            cell.onLabels = { [weak self] in self?.showWorkLabels(entry.workLabels, imageCount: entry.imageCount) }
            cell.onOnlineCopyPath = { [weak self] in
                self?.copyOnlineWorkPath(entry)
            }
            cell.onOnlineOpenFolder = { [weak self] in
                self?.openOnlineWorkFolderOnPC(entry)
            }
            cell.onCopyPreview = { [weak self, weak cell] item in
                self?.presentCopyPreview(item, workId: entry.id) {
                    self?.shareOnline(entry, item: item, source: cell)
                }
            }
            return cell
        }

        // DSH-188：本地列表下标兜底（与 sizeForItemAt 同款守卫）
        guard indexPath.item < filteredWorks.count else { return cell }
        let work = filteredWorks[indexPath.item]
        cell.configure(work, viewMode: currentViewMode)
        cell.onShare = { [weak self, weak cell] item in self?.share(work, item: item, source: cell) }
        cell.onCopyPreview = { [weak self, weak cell] item in
            self?.presentCopyPreview(item) {
                self?.share(work, item: item, source: cell)
            }
        }
        cell.onPreview = { [weak self] index in
            guard let self = self else { return }
            let preview = ImagePreviewController(workName: work.name, urls: work.imageURLs, initialIndex: index)
            preview.onDelete = { [weak self] targetURL in
                guard let self = self else { return "作品已关闭" }
                do {
                    try FileManager.default.removeItem(at: targetURL)
                    self.render()
                    return nil
                } catch {
                    return error.localizedDescription
                }
            }
            preview.onImageUpdated = { [weak self] in
                self?.render()
            }
            preview.modalPresentationStyle = .fullScreen
            preview.modalTransitionStyle = .crossDissolve
            self.present(preview, animated: true)
        }
        cell.onLabels = { [weak self] in self?.showWorkLabels(work.workLabels, imageCount: work.imageURLs.count) }
        cell.onReset = { [weak self] in self?.confirmResetWork(work) }
        cell.onDelete = { [weak self] in self?.confirmMoveToTrash(work) }
        cell.onCopyPath = { [weak self] in self?.copyLocalWorkPath(work) }
        return cell
    }

    func collectionView(_ collectionView: UICollectionView, didSelectItemAt indexPath: IndexPath) {
        if isOnlineMode {
            // DSH-188：下标兜底（异步刷新竞态曾致 2 次 SIGTRAP 崩溃）
            guard indexPath.item < displayedOnlineWorks.count else { return }
            let entry = displayedOnlineWorks[indexPath.item]
            // 对比视图即使某一页暂时没有素材，也要打开成品与空素材槽位，
            // 不能退回普通预览让用户误以为对比功能失效。
            if currentViewMode == .compare {
                openOnlineComparePreview(entry: entry, initialIndex: 0)
            } else {
                let cell = collectionView.cellForItem(at: indexPath) as? WorkCell
                openOnlinePreview(entry: entry, initialIndex: 0, initialImage: cell?.firstThumbnailImage)
            }
        } else {
            // DSH-188：本地列表点击路径下标兜底
            guard indexPath.item < filteredWorks.count else { return }
            let work = filteredWorks[indexPath.item]
            navigationController?.pushViewController(WorkDetailViewController(library: library, work: work), animated: true)
        }
    }

    // MARK: - 在线分享与流转
    /// 在线作品分享。
    ///
    /// 三处历史缺陷：
    /// 1. 文案取「被点的那一条」（2026-09-21 修复）——多版本文案（`<<<COPY_FORMAT:MULTI>>>`）里
    ///    11 个版本有 10 个 `platform` 都是 `.general`，按 platform 回查会永远拿到第一条；
    /// 2. 图片**全部拉取**后再唤起分享（2026-09-21 修复），与 Android `handleOnlineWorkUse` 对齐。
    ///    旧实现只 `entry.images.first`，导致跳到小红书/抖音后只有一张图；
    /// 3. 分享载体改为**文件 URL**（2026-09-22 修复，DSH-090）——旧实现把 `[UIImage]` 直接交给
    ///    `UIActivityViewController`，小红书/抖音的 share extension 会把 N 张图读成同一张
    ///    （实测 9 张全变 1 张，而预览正常）。现与本地相册 `prepareShare` 同传 `NSURL`。
    private func optimisticMarkOnlineWorkUsedAndTop(workId: String, versionLabel: String, destination: String) {
        // 1. 累计该分类的使用热度（让分类 Tab 智能靠前）
        incrementOnlineCategoryUsage(key: destination)

        guard let index = onlineWorks.firstIndex(where: { $0.id == workId }) else { return }
        let old = onlineWorks[index]
        OnlineWorkLifecycle.markUsed(work: old)

        var newDispatched = old.dispatchedTo
        let tag = "iPhone(\(versionLabel))"
        if !newDispatched.contains(tag) { newDispatched.append(tag) }
        var newVers = old.dispatchedVersions
        if !newVers.contains(versionLabel) { newVers.append(versionLabel) }

        let now = Date().timeIntervalSince1970 * 1000
        let newCount = old.useCount + 1
        let remaining = max(0, old.remainingUses - 1)
        let firstShared = old.firstSharedAtMs > 0 ? old.firstSharedAtMs : now
        let expireAt = 0.0

        let updated = OnlineWorkEntry(
            id: old.id, title: old.title, destination: old.destination, stage: old.stage,
            useCount: newCount, maxUses: old.maxUses, used: true, remainingUses: remaining,
            statusLabel: newCount >= 2 ? "已发送" : "已发1次",
            images: old.images, imageCount: old.imageCount, copyText: old.copyText,
            hasCopyText: old.hasCopyText, dispatchedTo: newDispatched,
            updatedAt: now, garbage: old.garbage, garbageRemark: old.garbageRemark,
            path: old.path, firstSharedAtMs: firstShared, expireAtMs: expireAt,
            lastUsedAtMs: now,
            originDevice: old.originDevice.isEmpty ? UIDevice.current.name : old.originDevice,
            dispatchedVersions: newVers,
            season: old.season, flowType: old.flowType, tags: old.tags, workLabels: old.workLabels,
            sourceImages: old.sourceImages, sourceNames: old.sourceNames,
            hasSourceCompare: old.hasSourceCompare, maxSimilarity: old.maxSimilarity,
            similarityTag: old.similarityTag,
            videoFilename: old.videoFilename,
            livePhotos: old.livePhotos
        )

        // DSH-130-A: 0ms 内存置顶
        onlineWorks.remove(at: index)
        onlineWorks.insert(updated, at: 0)

        // 立即刷新列表并平滑回顶
        collectionView.reloadData()
        if !displayedOnlineWorks.isEmpty {
            collectionView.scrollToItem(at: IndexPath(item: 0, section: 0), at: .top, animated: true)
        }
        updateOnlineFilterTitles()
    }

    private func shareOnline(_ entry: OnlineWorkEntry, item: AvailableCopyPlatform, source: UIView?) {
        let textToCopy = item.copyText.trimmingCharacters(in: .whitespacesAndNewlines)
        // 【深度防御】与 Android `handleOnlineWorkUse` 1:1 对齐：判据是「实质字数 < 30」，
        // 不是 `isEmpty` —— 骨架文案（标记齐全但正文全是填写说明）也拦得住。
        guard !PlatformCopyParser.isCopySubstanceMissing(item.copyText) else {
            showToast("⚠️ 该作品文案缺失（空壳作品），已阻止分发")
            return
        }
        let cleanedText = PlatformCopyParser.normalizeCopyTextForClipboard(textToCopy)
        UIPasteboard.general.string = cleanedText
        showToast("已复制：\(item.buttonLabel)")
        if ClipboardSyncPreferences.isEnabled {
            OnlineGalleryClient.shared.syncClipboard(cleanedText)
        }

        // ==================== DSH-130 & DSH-137: 本地持久化与 0ms 乐观 UI 更新与就地置顶 ====================
        LocalDispatchedStore.save(workId: entry.id, version: item.buttonLabel)
        optimisticMarkOnlineWorkUsedAndTop(workId: entry.id, versionLabel: item.buttonLabel, destination: entry.destination)

        // ==================== DSH-143: 0 秒立即向服务端同步使用记录（彻底切断对系统分享回调的依赖） ====================
        OnlineGalleryClient.shared.recordUse(
            workId: entry.id,
            platform: item.buttonLabel,
            retentionDurationMs: 0,
            versionTag: item.buttonLabel
        ) { [weak self] result in
            DispatchQueue.main.async {
                if result.ok {
                    self?.loadOnlineData(silent: true)
                } else if !result.message.isEmpty {
                    self?.showToast("同步使用状态失败：\(result.message)")
                }
            }
        }
        if !entry.videoFilename.isEmpty {
            let embedCover = VideoSharePreferences.embedCoverOnFirstFrame
            let firstCover = entry.images.first
            if embedCover, let cov = firstCover, !cov.isEmpty {
                openOrShareOnlineVideo(entry: entry, coverFilename: cov, shareSource: source)
            } else {
                if let cov = firstCover, !cov.isEmpty {
                    OnlineGalleryClient.shared.downloadSingleOriginalFile(workId: entry.id, imagePath: cov) { res in
                        if case .success(let url) = res {
                            UnifiedPreviewChrome.saveFileToSystemAlbum(fileURL: url, asLive: false) { _, _ in }
                        }
                    }
                }
                openOrShareOnlineVideo(entry: entry, coverFilename: nil, shareSource: source)
            }
            return
        }
        let autoLive = AutoLivePreferences.isEnabled
        let processing = ImageProcessing.settings
        if entry.hasLivePhotos || autoLive {
            shareOnlineLivePhotos(entry: entry, item: item, source: source, autoLive: autoLive)
            return
        }

        guard !entry.images.isEmpty else {
            showToast("已复制 \(item.buttonLabel)（无图片作品）")
            return
        }

        // DSH-170: 极速检测本地是否已 100% 缓存所有图片，若是则 0 弹窗秒呼系统分享（0毫秒）
        if OnlineGalleryClient.shared.areAllWorkImagesCachedLocally(entry) {
            let cachedURLs = OnlineGalleryClient.shared.getCachedLocalWorkImages(entry)
            if !cachedURLs.isEmpty {
                if processing.active {
                    shareProcessedOnlineImages(cachedURLs, options: processing, source: source)
                    return
                }
                showToast("✅ 已准备 \(cachedURLs.count) 张原图，正在唤起分享…")
                let activity = UIActivityViewController(activityItems: cachedURLs.map { $0 as NSURL },
                                                        applicationActivities: nil)
                activity.popoverPresentationController?.sourceView = source
                activity.completionWithItemsHandler = { [weak self] _, completed, _, _ in
                    guard let self = self else { return }
                    if completed { self.showToast("🚀 分享完成") }
                    self.loadOnlineData(silent: true)
                }
                present(activity, animated: true)
                return
            }
        }

        let total = entry.images.count
        // DSH-202：与安卓端对齐的进度面板 —— 标题 / 状态行（当前文件名）/ 横向进度条 / 右侧计数。
        // 之前是 UIAlertController 里一行每秒更换的文字，看不到进度条，也说不出第几张。
        let progressVC = PullProgressViewController(total: total)
        let cancelToken = ImageLoadRequest()
        progressVC.onCancel = { [weak self] in
            cancelToken.cancel()
            self?.showToast("已取消同步原图，文案已在剪贴板")
        }
        present(progressVC, animated: true)

        let ticker = Timer.scheduledTimer(withTimeInterval: 1.0, repeats: true) { [weak progressVC] _ in
            // DSH-198：秒级心跳，保证「已用时」一直在动，绝不出现假死。
            progressVC?.tick()
        }
        RunLoop.main.add(ticker, forMode: .common)

        OnlineGalleryClient.shared.downloadWorkImages(entry: entry, cancellationToken: cancelToken, onProgress: { done, count, name in
            progressVC.note(done: done, total: count, name: name)
        }, completion: { [weak self, weak progressVC] result in
            ticker.invalidate()
            guard let self = self else { return }
            let launchShare: ([URL]) -> Void = { urls in
                guard !urls.isEmpty else {
                    self.showToast("图片加载失败，无法拉起分享；文案已在剪贴板")
                    return
                }
                if processing.active {
                    self.shareProcessedOnlineImages(urls, options: processing, source: source)
                    return
                }
                // DSH-201：允许「少几张也先发」——过去少一张就整单报失败，明明可以发。
                if urls.count < total {
                    self.showToast("⚠️ 已准备 \(urls.count) 张原图（\(total - urls.count) 张没取到，已跳过），正在唤起分享…")
                } else {
                    self.showToast("✅ 已准备 \(urls.count) 张原图，正在唤起分享…")
                }
                let activity = UIActivityViewController(activityItems: urls.map { $0 as NSURL },
                                                        applicationActivities: nil)
                activity.popoverPresentationController?.sourceView = source
                activity.completionWithItemsHandler = { [weak self] _, completed, _, _ in
                    guard let self = self else { return }
                    if completed { self.showToast("🚀 分享完成") }
                    self.loadOnlineData(silent: true)
                }
                self.present(activity, animated: true)
            }

            if let vc = progressVC {
                vc.dismiss(animated: true) {
                    switch result {
                    case .success(let urls):
                        launchShare(urls)
                    case .failure(let error):
                        self.showToast("下载图片失败：\(error.localizedDescription)；文案已在剪贴板")
                    }
                }
            } else {
                if case .success(let urls) = result {
                    launchShare(urls)
                }
            }
        })
    }

    /// 按电脑端给出的顺序**依次**拉取全部原图并落盘为临时文件（`loadImage` 的回调保证在主线程）。
    ///
    /// DSH-090：返回 `[URL]` 而非 `[UIImage]` —— 与本地相册 `WorkLibrary.prepareShare`
    /// （`selected.map { $0 as NSURL }`）及 Android `launchOnlineShare`
    /// （`ACTION_SEND_MULTIPLE` + `Uri`）同机制。
    /// 把 `[UIImage]` 直接交给 `UIActivityViewController` 时，小红书/抖音的 share extension
    /// 会把 N 张图读成同一张（实测 9 张全变 1 张），改传文件 URL 后不再串图。
    private func downloadAllImages(paths: [String],
                                   workId: String,
                                   onProgress: @escaping (Int, Int, String) -> Void,
                                   completion: @escaping ([URL]) -> Void) {
        var collected = [URL?](repeating: nil, count: paths.count)
        let total = paths.count
        let dir = FileManager.default.temporaryDirectory
            .appendingPathComponent("online-share-\(UUID().uuidString)", isDirectory: true)
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)

        func step(_ index: Int) {
            guard index < total else {
                completion(collected.compactMap { $0 })
                return
            }
            let path = paths[index]
            let src = (path as NSString).lastPathComponent
            onProgress(index + 1, total, src)
            OnlineGalleryClient.shared.loadImage(path: path, workId: workId, isThumbnail: false) { image in
                defer { step(index + 1) }
                guard let image = image else { return }
                // 序号前缀保证分享顺序与电脑端一致，且不会因重名互相覆盖
                let safeName = NSString(format: "%02d_%@", index + 1,
                                        src.isEmpty ? "image.jpg" : src) as String
                let fileURL = dir.appendingPathComponent(safeName)
                let ext = (src as NSString).pathExtension.lowercased()
                let data = (ext == "png") ? image.pngData() : image.jpegData(compressionQuality: 0.95)
                guard let payload = data else { return }
                do {
                    try payload.write(to: fileURL)
                } catch {
                    // 【DSH-118】原本是 `try?`：写盘失败（磁盘满 / 目录只读 /
                    // 文件名非法）时被静默吞掉，而下面仍会把这个 URL 记进 collected
                    // ⇒ 后续分享指向一个**根本不存在**的文件，用户只看到「分享失败」，
                    // 完全查不到是哪一步没写成。这里必须留痕并跳过。
                    print("[Share] 写盘失败 \(fileURL.lastPathComponent)：\(error)")
                    return
                }
                collected[index] = fileURL
            }
        }

        step(0)
    }

    private func shareOnlineLivePhotos(entry: OnlineWorkEntry, item: AvailableCopyPlatform, source: UIView?, autoLive: Bool = false) {
        if autoLive && !entry.hasLivePhotos {
            shareOnlineWithLocalLiveEngine(entry: entry, source: source)
            return
        }
        let total = entry.images.count
        let progressVC = PullProgressViewController(total: total)
        present(progressVC, animated: true)

        let ticker = Timer.scheduledTimer(withTimeInterval: 1.0, repeats: true) { [weak progressVC] _ in
            progressVC?.tick()
        }
        RunLoop.main.add(ticker, forMode: .common)

        let selectedMode = AutoLivePreferences.motionMode.rawValue
        OnlineGalleryClient.shared.downloadWorkLiveAssets(entry: entry, autoLive: false, liveMode: selectedMode, onProgress: { done, count, name in
            progressVC.note(done: done, total: count, name: name)
        }, completion: { [weak self, weak progressVC] result in
            ticker.invalidate()
            guard let self = self else { return }
            let handleResult: (Result<OnlineGalleryClient.LiveAssetsDownloadResult, Error>) -> Void = { res in
                switch res {
                case .failure(let error):
                    self.showToast("实况素材拉取失败：\(error.localizedDescription)；文案已在剪贴板")
                case .success(let bundle):
                    self.saveOrShareLiveAssets(bundle, entry: entry, source: source)
                }
            }
            if let vc = progressVC {
                vc.dismiss(animated: true) { handleResult(result) }
            } else {
                handleResult(result)
            }
        })
    }

    private func shareOnlineWithLocalLiveEngine(entry: OnlineWorkEntry, source: UIView?) {
        let total = entry.images.count
        let mode = AutoLivePreferences.motionMode
        let ratio = AutoLivePreferences.motionRatio
        let duration = AutoLivePreferences.motionDuration
        let processing = ImageProcessing.settings

        let convertLocally: ([URL]) -> Void = { [weak self] imageURLs in
            guard let self = self, !imageURLs.isEmpty else {
                self?.showToast("原图为空，文案已在剪贴板")
                return
            }
            let loading = UIAlertController(title: "正在手机本地 1440P 生成实况图", message: "请稍候…", preferredStyle: .alert)
            self.present(loading, animated: true)
            DispatchQueue.global(qos: .userInitiated).async {
                let stageDir = FileManager.default.temporaryDirectory
                    .appendingPathComponent("online-locallive-\(UUID().uuidString)", isDirectory: true)
                var assets: [OnlineGalleryClient.DownloadedLiveAsset] = []
                var firstErr: Error?
                for url in imageURLs {
                    do {
                        let input = try ImageProcessing.prepare(url, using: processing)
                        let pair = try OnDeviceLivePhotoEngine.shared.convertFileToLivePair(
                            imageURL: input, preset: mode, ratio: ratio, duration: duration
                        )
                        assets.append(OnlineGalleryClient.DownloadedLiveAsset(imageURL: pair.imageURL, videoURL: pair.videoURL))
                    } catch {
                        firstErr = error
                        break
                    }
                }
                DispatchQueue.main.async {
                    loading.dismiss(animated: true) {
                        if let err = firstErr, assets.isEmpty || processing.active {
                            self.showToast("本地生成实况失败：\(err.localizedDescription)；文案已在剪贴板")
                            return
                        }
                        let bundle = OnlineGalleryClient.LiveAssetsDownloadResult(directory: stageDir, assets: assets)
                        self.saveOrShareLiveAssets(bundle, entry: entry, source: source)
                    }
                }
            }
        }

        if OnlineGalleryClient.shared.areAllWorkImagesCachedLocally(entry) {
            let cachedURLs = OnlineGalleryClient.shared.getCachedLocalWorkImages(entry)
            if !cachedURLs.isEmpty {
                convertLocally(cachedURLs)
                return
            }
        }

        let progressVC = PullProgressViewController(total: total)
        let cancelToken = ImageLoadRequest()
        progressVC.onCancel = { [weak self] in
            cancelToken.cancel()
            self?.showToast("已取消同步原图，文案已在剪贴板")
        }
        present(progressVC, animated: true)
        let ticker = Timer.scheduledTimer(withTimeInterval: 1.0, repeats: true) { [weak progressVC] _ in
            progressVC?.tick()
        }
        RunLoop.main.add(ticker, forMode: .common)

        OnlineGalleryClient.shared.downloadWorkImages(entry: entry, cancellationToken: cancelToken, onProgress: { done, count, name in
            progressVC.note(done: done, total: count, name: name)
        }, completion: { [weak self, weak progressVC] result in
            ticker.invalidate()
            guard let self = self else { return }
            let nextStep: () -> Void = {
                switch result {
                case .success(let urls):
                    convertLocally(urls)
                case .failure(let error):
                    self.showToast("原图拉取失败：\(error.localizedDescription)；文案已在剪贴板")
                }
            }
            if let vc = progressVC {
                vc.dismiss(animated: true) { nextStep() }
            } else {
                nextStep()
            }
        })
    }

    private func saveOrShareLiveAssets(
        _ bundle: OnlineGalleryClient.LiveAssetsDownloadResult,
        entry: OnlineWorkEntry,
        source: UIView?
    ) {
        let fallbackShare: () -> Void = { [weak self] in
            guard let self = self else { return }
            var shareURLs: [URL] = []
            for asset in bundle.assets {
                shareURLs.append(asset.imageURL)
                if let vid = asset.videoURL { shareURLs.append(vid) }
            }
            guard !shareURLs.isEmpty else {
                try? FileManager.default.removeItem(at: bundle.directory)
                self.showToast("实况文件为空；文案已在剪贴板")
                return
            }
            let activity = UIActivityViewController(activityItems: shareURLs.map { $0 as NSURL },
                                                    applicationActivities: nil)
            activity.popoverPresentationController?.sourceView = source ?? self.view
            activity.completionWithItemsHandler = { [weak self] _, _, _, _ in
                try? FileManager.default.removeItem(at: bundle.directory)
                self?.loadOnlineData(silent: true)
            }
            self.present(activity, animated: true)
        }

        if #available(iOS 14, *) {
            PHPhotoLibrary.requestAuthorization(for: .addOnly) { status in
                guard status == .authorized || status == .limited else {
                    DispatchQueue.main.async { fallbackShare() }
                    return
                }
                PHPhotoLibrary.shared().performChanges({
                    for asset in bundle.assets {
                        let req = PHAssetCreationRequest.forAsset()
                        req.addResource(with: .photo, fileURL: asset.imageURL, options: nil)
                        if let vid = asset.videoURL {
                            req.addResource(with: .pairedVideo, fileURL: vid, options: nil)
                        }
                    }
                }) { success, _ in
                    DispatchQueue.main.async { [weak self] in
                        if success {
                            try? FileManager.default.removeItem(at: bundle.directory)
                            self?.showToast("✅ 已保存 \(bundle.assets.count) 张实况图到系统相册，文案已复制")
                            self?.loadOnlineData(silent: true)
                        } else {
                            fallbackShare()
                        }
                    }
                }
            }
        } else {
            fallbackShare()
        }
    }

    private func openOrShareOnlineVideo(entry: OnlineWorkEntry, coverFilename: String? = nil, shareSource: UIView? = nil) {
        let hasCover = OnlineGalleryClient.normalizeCoverFilename(coverFilename) != nil
        showToast((shareSource != nil && hasCover) ? "正在合成封面并从电脑加载视频…" : "正在从电脑加载视频…")
        OnlineGalleryClient.shared.downloadWorkVideo(entry: entry, coverFilename: coverFilename) { [weak self] result in
            guard let self = self else { return }
            switch result {
            case .success(let url):
                if let source = shareSource {
                    let activity = UIActivityViewController(activityItems: [url], applicationActivities: nil)
                    activity.popoverPresentationController?.sourceView = source.window == nil ? self.view : source
                    activity.completionWithItemsHandler = { _, _, _, _ in
                        try? FileManager.default.removeItem(at: url.deletingLastPathComponent())
                    }
                    self.present(activity, animated: true)
                } else {
                    let player = AVPlayerViewController()
                    player.player = AVPlayer(url: url)
                    self.present(player, animated: true) { player.player?.play() }
                }
            case .failure(let error):
                self.showToast("读取视频失败：\(error.localizedDescription)")
            }
        }
    }

    private func openOnlinePreview(entry: OnlineWorkEntry, initialIndex: Int, initialImage: UIImage? = nil) {
        guard !entry.images.isEmpty else { return }
        OnlineGalleryClient.shared.prewarmWorkImages(entry)   // 2026-10-22 预缓存原图，点分享秒开
        let vc = OnlineImagePreviewController(entry: entry, initialIndex: initialIndex, initialImage: initialImage)
        vc.modalPresentationStyle = .fullScreen
        vc.modalTransitionStyle = .crossDissolve
        vc.onImageDeleted = { [weak self] workId, remainingImages in
            guard let self = self else { return }
            self.handleOnlineImageDeleted(workId: workId, remainingImages: remainingImages)
        }
        vc.onImageReplaced = { [weak self] workId, updatedImages in
            guard let self = self else { return }
            self.handleOnlineImageReplaced(workId: workId, updatedImages: updatedImages)
        }
        present(vc, animated: true)
    }

    private func openOnlineComparePreview(entry: OnlineWorkEntry, initialIndex: Int) {
        if !entry.videoFilename.isEmpty {
            openOnlinePreview(entry: entry, initialIndex: initialIndex)
            return
        }
        guard !entry.images.isEmpty else { return }
        OnlineGalleryClient.shared.prewarmWorkImages(entry)   // 2026-10-22 预缓存原图，点分享秒开
        let vc = OnlineComparePreviewController(entry: entry, initialIndex: initialIndex)
        vc.modalPresentationStyle = .fullScreen
        vc.modalTransitionStyle = .crossDissolve
        vc.onImageReplaced = { [weak self] workId, updatedImages in
            self?.handleOnlineImageReplaced(workId: workId, updatedImages: updatedImages)
        }
        present(vc, animated: true)
    }

    private func handleOnlineImageDeleted(workId: String, remainingImages: [String]) {
        for (i, w) in onlineWorks.enumerated() {
            if w.id == workId {
                onlineWorks[i] = OnlineWorkEntry(
                    id: w.id,
                    title: w.title,
                    destination: w.destination,
                    stage: w.stage,
                    useCount: w.useCount,
                    maxUses: w.maxUses,
                    used: w.used,
                    remainingUses: w.remainingUses,
                    statusLabel: w.statusLabel,
                    images: remainingImages,
                    imageCount: remainingImages.count,
                    copyText: w.copyText,
                    hasCopyText: w.hasCopyText,
                    dispatchedTo: w.dispatchedTo,
                    updatedAt: w.updatedAt,
                    garbage: w.garbage,
                    garbageRemark: w.garbageRemark,
                    path: w.path,
                    firstSharedAtMs: w.firstSharedAtMs,
                    expireAtMs: w.expireAtMs,
                    lastUsedAtMs: w.lastUsedAtMs,
                    originDevice: w.originDevice,
                    dispatchedVersions: w.dispatchedVersions,
                    season: w.season,
                    flowType: w.flowType,
                    tags: w.tags, workLabels: w.workLabels,
                    sourceImages: w.sourceImages,
                    sourceNames: w.sourceNames,
                    hasSourceCompare: w.hasSourceCompare,
                    maxSimilarity: w.maxSimilarity,
                    similarityTag: w.similarityTag,
                    videoFilename: w.videoFilename,
                    livePhotos: w.livePhotos
                )
                break
            }
        }
        DispatchQueue.main.async { [weak self] in
            self?.collectionView.reloadData()
        }
    }

    /// T16: 确认替换单页成品图后立即同步主列表与缓存
    private func handleOnlineImageReplaced(workId: String, updatedImages: [String]) {
        OnlineGalleryClient.shared.clearMemoryImageCache()
        for (i, w) in onlineWorks.enumerated() {
            if w.id == workId {
                onlineWorks[i] = OnlineWorkEntry(
                    id: w.id,
                    title: w.title,
                    destination: w.destination,
                    stage: w.stage,
                    useCount: w.useCount,
                    maxUses: w.maxUses,
                    used: w.used,
                    remainingUses: w.remainingUses,
                    statusLabel: w.statusLabel,
                    images: updatedImages,
                    imageCount: updatedImages.count,
                    copyText: w.copyText,
                    hasCopyText: w.hasCopyText,
                    dispatchedTo: w.dispatchedTo,
                    updatedAt: w.updatedAt,
                    garbage: w.garbage,
                    garbageRemark: w.garbageRemark,
                    path: w.path,
                    firstSharedAtMs: w.firstSharedAtMs,
                    expireAtMs: w.expireAtMs,
                    lastUsedAtMs: w.lastUsedAtMs,
                    originDevice: w.originDevice,
                    dispatchedVersions: w.dispatchedVersions,
                    season: w.season,
                    flowType: w.flowType,
                    tags: w.tags, workLabels: w.workLabels,
                    sourceImages: w.sourceImages,
                    sourceNames: w.sourceNames,
                    hasSourceCompare: w.hasSourceCompare,
                    maxSimilarity: w.maxSimilarity,
                    similarityTag: w.similarityTag,
                    videoFilename: w.videoFilename,
                    livePhotos: w.livePhotos
                )
                break
            }
        }
        DispatchQueue.main.async { [weak self] in
            self?.collectionView.reloadData()
        }
    }

    /// 「重置」（在线）：与 Android `confirmResetOnlineWork` 交互 1:1 对齐。
    private func confirmResetOnline(_ entry: OnlineWorkEntry) {
        let alert = UIAlertController(title: "重置使用状态",
                                      message: "是否重置该电脑在线作品为待首发状态？",
                                      preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "取消", style: .cancel))
        alert.addAction(UIAlertAction(title: "重置", style: .default) { [weak self] _ in
            OnlineGalleryClient.shared.resetWork(workId: entry.id) { ok, msg in
                DispatchQueue.main.async {
                    if ok {
                        LocalDispatchedStore.clear(workId: entry.id)
                        OnlineWorkLifecycle.deletePermanently(id: entry.id)
                        if entry.id.contains("__link_") {
                            let baseId = entry.id.components(separatedBy: "__link_").first ?? entry.id
                            OnlineWorkLifecycle.deletePermanently(id: baseId)
                        }
                        self?.showToast(msg.isEmpty ? "已重置为待首发状态" : msg)
                        self?.loadOnlineData(silent: true)
                    } else {
                        self?.showToast(msg.isEmpty ? "重置失败，请稍后重试" : "重置失败：\(msg)")
                    }
                }
            }
        })
        present(alert, animated: true)
    }

    private func confirmDeleteOnline(_ entry: OnlineWorkEntry) {
        let alert = UIAlertController(title: "删除未发送作品？",
                                      message: "《\(entry.title)》\n\n手机端：移入回收站（右上角垃圾箱可随时恢复）\n电脑端：用过的作品移入「_已发送」，从没用过的才移入垃圾样本库并标记垃圾\n\n选择「备注并删除」可先填写垃圾原因备注。",
                                      preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "取消", style: .cancel))
        alert.addAction(UIAlertAction(title: "备注并删除", style: .default) { [weak self] _ in
            self?.promptRemarkThenDeleteOnline(entry)
        })
        alert.addAction(UIAlertAction(title: "删除", style: .destructive) { [weak self] _ in
            self?.performDeleteOnline(entry, remark: nil)
        })
        present(alert, animated: true)
    }

    private func promptRemarkThenDeleteOnline(_ entry: OnlineWorkEntry) {
        let alert = UIAlertController(title: "垃圾备注（随作品写入元数据）",
                                      message: "例如：文案公文味重 / 图片 AI 味浓 / 选题不合适",
                                      preferredStyle: .alert)
        alert.addTextField { tf in
            tf.placeholder = "填写垃圾原因备注"
            tf.clearButtonMode = .whileEditing
        }
        alert.addAction(UIAlertAction(title: "取消", style: .cancel))
        alert.addAction(UIAlertAction(title: "确认删除", style: .destructive) { [weak self] _ in
            let remark = alert.textFields?.first?.text ?? ""
            self?.performDeleteOnline(entry, remark: remark)
        })
        present(alert, animated: true)
    }

    private func performDeleteOnline(_ entry: OnlineWorkEntry, remark: String?) {
        // 1. 手机端移入本地回收站记录（可恢复）
        OnlineWorkLifecycle.moveToTrash(work: entry)
        renderOnlineUI()

        let startMsg = (remark ?? "").trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
            ? "🗑️ 已移到手机回收站（可恢复）；电脑端归档同步中"
            : "🗑️ 已备注并移到手机回收站（可恢复）；电脑端归档同步中"
        showToast(startMsg)

        // 2. 异步通知电脑端按「用过 / 没用过」规则归档；如实回报结果
        OnlineGalleryClient.shared.deleteWork(workId: entry.id, remark: remark) { [weak self] ok, msg in
            DispatchQueue.main.async {
                guard let self = self else { return }
                if ok {
                    let desc = msg.isEmpty ? "已按「用过/没用过」完成物理归档" : msg
                    self.showToast("✔ 电脑端：" + desc)
                } else if msg.contains("只读") || msg.contains("批准") || msg.contains("禁止") || msg.contains("授权") {
                    self.showToast("手机回收站已完成；电脑端未归档：" + msg + "，请从回收站恢复")
                } else {
                    let detail = msg.isEmpty ? "未确认归档，请从回收站恢复后重试" : msg
                    self.showToast("手机回收站已完成；电脑端" + detail)
                }
            }
        }
    }

    private func shareProcessedOnlineImages(_ images: [URL], options: ImageProcessing.Settings, source: UIView?) {
        let loading = UIAlertController(title: "正在加工图片", message: "请稍候…", preferredStyle: .alert)
        present(loading, animated: true)
        DispatchQueue.global(qos: .userInitiated).async {
            let result = Result { try images.map { try ImageProcessing.prepare($0, using: options) } }
            DispatchQueue.main.async { [weak self] in
                loading.dismiss(animated: true) {
                    guard let self = self else { return }
                    switch result {
                    case .success(let urls):
                        let activity = UIActivityViewController(activityItems: urls as [NSURL], applicationActivities: nil)
                        activity.popoverPresentationController?.sourceView = source
                        self.present(activity, animated: true)
                    case .failure(let error):
                        self.showToast("图片准备失败：\(error.localizedDescription)")
                    }
                }
            }
        }
    }

    private func share(_ work: WorkItem, item: AvailableCopyPlatform, source: UIView?) {
        do {
            let preparedItems = try library.prepareShare(
                work, images: work.imageURLs, platform: item.platform, copyText: item.copyText,
                versionTag: item.buttonLabel)
            let processing = ImageProcessing.settings
            let live = AutoLivePreferences.isEnabled
            if !live && !processing.active {
                let controller = UIActivityViewController(activityItems: preparedItems, applicationActivities: nil)
                controller.popoverPresentationController?.sourceView = source
                present(controller, animated: true)
                return
            }
            let mode = AutoLivePreferences.motionMode
            let ratio = AutoLivePreferences.motionRatio
            let duration = AutoLivePreferences.motionDuration
            let urls = work.imageURLs
            let loading = UIAlertController(title: live ? "正在手机本地 1440P 生成实况图" : "正在加工图片",
                                            message: "请稍候…", preferredStyle: .alert)
            present(loading, animated: true)
            DispatchQueue.global(qos: .userInitiated).async {
                var shareItems: [NSURL] = []
                var firstErr: Error?
                for url in urls {
                    do {
                        let input = try ImageProcessing.prepare(url, using: processing)
                        if live {
                            let pair = try OnDeviceLivePhotoEngine.shared.convertFileToLivePair(
                                imageURL: input, preset: mode, ratio: ratio, duration: duration
                            )
                            shareItems.append(pair.imageURL as NSURL)
                            shareItems.append(pair.videoURL as NSURL)
                        } else {
                            shareItems.append(input as NSURL)
                        }
                    } catch {
                        firstErr = error
                        break
                    }
                }
                DispatchQueue.main.async { [weak self] in
                    loading.dismiss(animated: true) {
                        guard let self = self else { return }
                        if let err = firstErr {
                            if processing.active {
                                self.showToast("图片准备失败：\(err.localizedDescription)")
                                return
                            }
                            self.showToast("实况转换失败：\(err.localizedDescription)，改为原图分享")
                            let fallback = UIActivityViewController(activityItems: preparedItems, applicationActivities: nil)
                            fallback.popoverPresentationController?.sourceView = source
                            self.present(fallback, animated: true)
                            return
                        }
                        let controller = UIActivityViewController(activityItems: shareItems, applicationActivities: nil)
                        controller.popoverPresentationController?.sourceView = source
                        self.present(controller, animated: true)
                    }
                }
            }
        } catch {
            render()
            showError((error as? LocalizedError)?.errorDescription ?? error.localizedDescription)
        }
    }

    func collectionView(_ collectionView: UICollectionView, layout collectionViewLayout: UICollectionViewLayout,
                        sizeForItemAt indexPath: IndexPath) -> CGSize {
        let width = floor(collectionView.bounds.width - 32)
        // stack 内部实际可用宽度 = 卡片宽 - 左右外边距 24
        let inner = max(width - 24, 100)
        var extraDetailLines = 0
        let labels: [String]
        if isOnlineMode {
            guard indexPath.item < displayedOnlineWorks.count else {
                return CGSize(width: width, height: WorkCell.cardBaseHeight)
            }
            let entry = displayedOnlineWorks[indexPath.item]
            if PlatformCopyParser.isCopySubstanceMissing(entry.copyText) {
                labels = [WorkCell.copyMissingTitle]
            } else {
                let localDispatched = LocalDispatchedStore.get(workId: entry.id)
                labels = PlatformCopyParser.parseAvailablePlatforms(entry.copyText).map { item in
                    let isDispatched = PlatformCopyParser.isPlatformOrVersionDispatched(
                        buttonLabel: item.buttonLabel,
                        platformCode: item.platform.code,
                        localDispatched: localDispatched,
                        dispatchedVersions: entry.dispatchedVersions,
                        dispatchedTo: entry.dispatchedTo
                    )
                    return WorkCell.platformTitle(item, used: isDispatched)
                }
            }
            if currentViewMode != .list {
                if !entry.dispatchedTo.isEmpty {
                    extraDetailLines += 1
                    if entry.dispatchedTo.count > 1 {
                        extraDetailLines += 1
                    }
                }
                if entry.garbage {
                    extraDetailLines += 1
                }
                if currentViewMode == .compare {
                    extraDetailLines += 1
                }
            }
        } else {
            guard indexPath.item < filteredWorks.count else {
                return CGSize(width: width, height: WorkCell.cardBaseHeight)
            }
            let work = filteredWorks[indexPath.item]
            let allPlatforms = CopyParserCache.platforms(for: work.textURL)
            let count = allPlatforms.count
            labels = allPlatforms.enumerated().map { index, item in
                WorkCell.platformTitle(item, used: WorkCell.localCopyUsed(item, at: index, count: count, work: work))
            }
            if currentViewMode != .list && work.shareCount > 0 { extraDetailLines += 1 }
        }
        let rows = platformRowCount(labels: labels, width: inner)
        let baseH: CGFloat
        switch currentViewMode {
        case .grid:
            baseH = WorkCell.cardBaseHeight
        case .list:
            baseH = WorkCell.listBaseHeight
        case .compare:
            baseH = WorkCell.compareBaseHeight
        }
        let height = baseH + 37 + WorkCapsuleButton.touchHeight - 36
            + CGFloat(max(rows, 1) - 1) * (WorkCell.platformRowHeight + WorkCell.platformSpacing)
            + max(0, WorkCell.platformRowHeight - 36)
            + CGFloat(extraDetailLines) * WorkCell.cardDetailLineStep
        return CGSize(width: width, height: height)
    }

    /// 平台按钮在给定宽度下会排成几行 —— 与 `PlatformFlowView.measure` 同一套数学，
    /// 保证「预估的卡片高度」与「实际渲染出来的行数」一致（不一致就会裁切或大片留白）。
    private func platformRowCount(labels: [String], width: CGFloat) -> Int {
        guard !labels.isEmpty, width > 0 else { return 1 }
        let font = WorkCell.platformFont(used: true)
        var x: CGFloat = 0
        var rows = 1
        for label in labels {
            let textW = (label as NSString).size(withAttributes: [.font: font]).width + WorkCell.platformButtonPadding
            let w = max(min(textW, width), 44)
            if x > 0, x + WorkCell.platformSpacing + w > width {
                rows += 1
                x = w
            } else {
                x = (x == 0 ? w : x + WorkCell.platformSpacing + w)
            }
        }
        return rows
    }

    /// DSH-091 C1：长按平台按钮 → 预览该版本文案。
    /// **零副作用**：不写剪贴板、不调用 recordUse、不移动作品 —— 与点按分享严格区分。
    /// DSH-092 C5：`onUse` = 「前往使用」，等价于 Android 弹窗的 PositiveButton
    /// （复制 + 唤起分享）。长按本身仍是零副作用，只有点这个按钮才算一次使用。
    private func presentCopyPreview(_ item: AvailableCopyPlatform, workId: String? = nil, onUse: @escaping () -> Void) {
        let vc = CopyPreviewViewController(title: item.buttonLabel, text: item.copyText, workId: workId, onUse: onUse)
        let nav = UINavigationController(rootViewController: vc)
        nav.modalPresentationStyle = .pageSheet
        present(nav, animated: true)
    }

    /// DSH-091 C2：搜索框输入回调 —— 本地 / 在线两条列表共用同一个 `searchQuery`。
    func searchBarTextDidBeginEditing(_ searchBar: UISearchBar) {
        setWorkHeaderCollapsed(false, animated: true)
    }

    func searchBar(_ searchBar: UISearchBar, textDidChange searchText: String) {
        noteUserTouch()   // DSH-111：正在打字搜索，先别自动刷新
        searchQuery = searchText.trimmingCharacters(in: .whitespacesAndNewlines)
        resetOnlinePaging()
        if isOnlineMode { renderOnlineUI() } else { render() }
    }

    func searchBarSearchButtonClicked(_ searchBar: UISearchBar) {
        searchBar.resignFirstResponder()
    }

    func searchBarCancelButtonClicked(_ searchBar: UISearchBar) {
        searchQuery = ""
        searchBar.text = ""
        searchBar.resignFirstResponder()
        if isOnlineMode { renderOnlineUI() } else { render() }
    }

    private func confirmResetWork(_ work: WorkItem) {
        let alert = UIAlertController(title: "重置作品状态？",
                                      message: "将清空分享计数、取消自动删除排期，并移回普通列表排序。",
                                      preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "取消", style: .cancel))
        alert.addAction(UIAlertAction(title: "重置", style: .default) { [weak self] _ in
            guard let self = self else { return }
            do {
                try self.library.resetShare(work)
                self.render()
            } catch {
                self.showError((error as? LocalizedError)?.errorDescription ?? error.localizedDescription)
            }
        })
        present(alert, animated: true)
    }

    private func confirmMoveToTrash(_ work: WorkItem) {
        let alert = UIAlertController(title: "移到回收站？",
                                      message: "《\(work.name)》\n\n作品会从当前列表消失，并移动到“相册回收站”；分享次数会保留。\n\n选择「备注并删除」可先填写垃圾原因备注（随作品写入手机本地元数据）。",
                                      preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "取消", style: .cancel))
        alert.addAction(UIAlertAction(title: "备注并删除", style: .default) { [weak self] _ in
            self?.promptRemarkThenMoveToTrash(work)
        })
        alert.addAction(UIAlertAction(title: "移到回收站", style: .destructive) { [weak self] _ in
            self?.performMoveToTrash(work, remark: nil)
        })
        present(alert, animated: true)
    }

    /// 「备注并删除」（本地）：与在线 `promptRemarkThenDeleteOnline` 交互 1:1 对齐。
    private func promptRemarkThenMoveToTrash(_ work: WorkItem) {
        let alert = UIAlertController(title: "垃圾备注（随作品写入元数据）",
                                      message: "例如：文案公文味重 / 图片 AI 味浓 / 选题不合适",
                                      preferredStyle: .alert)
        alert.addTextField { tf in
            tf.placeholder = "填写垃圾原因备注"
            tf.clearButtonMode = .whileEditing
        }
        alert.addAction(UIAlertAction(title: "取消", style: .cancel))
        alert.addAction(UIAlertAction(title: "确认删除", style: .destructive) { [weak self] _ in
            let remark = alert.textFields?.first?.text ?? ""
            self?.performMoveToTrash(work, remark: remark)
        })
        present(alert, animated: true)
    }

    private func performMoveToTrash(_ work: WorkItem, remark: String?) {
        let trimmed = (remark ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        do {
            try library.moveWorkToTrash(work, remark: remark)
            showToast(trimmed.isEmpty ? "已移到回收站" : "已移到回收站并备注")
            render()
        } catch {
            showError((error as? LocalizedError)?.errorDescription ?? error.localizedDescription)
        }
    }

    private func showWorkLabels(_ labels: AlbumWorkLabels, imageCount: Int) {
        let alert = UIAlertController(title: "作品标签", message: labels.detail(imageCount: imageCount), preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "关闭", style: .cancel))
        present(alert, animated: true)
    }

    /// 「复制路径」（本地）：复制手机上该作品文件夹的绝对路径。
    private func copyLocalWorkPath(_ work: WorkItem) {
        copyFolderPath(work.folderURL.path, origin: "手机本地作品")
    }

    /// 「复制路径」（在线）：复制电脑成品库中该作品文件夹的绝对路径。
    private func copyOnlineWorkPath(_ entry: OnlineWorkEntry) {
        copyFolderPath(entry.path, origin: "电脑在线作品")
    }

    /// 长按「复制路径」1.5 秒：在电脑端打开该作品文件夹。
    private func openOnlineWorkFolderOnPC(_ entry: OnlineWorkEntry) {
        OnlineGalleryClient.shared.openWorkFolder(workId: entry.id, path: entry.path) { [weak self] ok, msg in
            self?.showToast(ok ? "📂 已在电脑打开文件夹" : "⚠️ \(msg)")
        }
    }

    private func copyFolderPath(_ path: String, origin: String) {
        let trimmed = path.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else {
            showToast("⚠️ 该作品没有可复制的文件夹路径")
            return
        }
        UIPasteboard.general.string = trimmed
        showToast("📋 已复制\(origin)文件夹路径")
    }

    @objc private func refreshPulled(_ sender: UIRefreshControl) {
        if isOnlineMode {
            loadOnlineData()
        } else {
            CopyParserCache.clear()
            ThumbnailLoader.shared.clearCache()
            library.refresh()
        }
    }

    @objc private func emptyAction() {
        if isOnlineMode {
            var slot = currentOnlineFilterState()
            let hasFilter = slot.activeCount > 0 || !searchQuery.isEmpty
            if hasFilter {
                slot.clearFilters()
                saveCurrentOnlineFilterState(slot)
                searchQuery = ""
                workSearchBar.text = ""
                updateFilterButtonStyle()
                updateActiveFilterChipsBar()
                resetOnlinePaging()
                renderOnlineUI()
                showToast("已清空筛选条件")
            } else {
                loadOnlineData()
            }
        } else {
            library.supportsExternalFolderSelection ? presentFolderPicker() : presentImportPicker()
        }
    }

    @objc private func openTrash() {
        if isOnlineMode {
            // 【直达在线回收站】在线模式下点击回收站，直接打开电脑端在线回收站（_已发送 + _垃圾作品）
            navigationController?.pushViewController(OnlineRecycleViewController(library: library), animated: true)
        } else {
            navigationController?.pushViewController(TrashViewController(library: library), animated: true)
        }
    }

    @objc private func openSettings() {
        navigationController?.pushViewController(SettingsViewController(library: library), animated: true)
    }

    @objc private func openFiles() {
        guard activeSourceTab == .localWork else { return }
        guard let root = library.receivingRootURL else {
            showError("请先在设置中选择作品文件夹。")
            return
        }
        navigationController?.pushViewController(
            LibraryFilesViewController(rootURL: root, currentURL: root), animated: true)
    }

    private func presentFolderPicker() {
        guard #available(iOS 13.0, *) else { return }
        let picker = FolderPickerController()
        picker.onPick = { [weak self] url in self?.library.selectFolder(url) }
        present(picker, animated: true)
    }

    private func presentImportPicker() {
        let picker = ImportPickerController()
        picker.onPick = { [weak self] urls in self?.library.importItems(urls) }
        present(picker, animated: true)
    }

    private func showInitialFolderPromptIfNeeded() {
        guard !initialFolderPromptShown, library.supportsExternalFolderSelection,
              library.folderName == nil, presentedViewController == nil else { return }
        initialFolderPromptShown = true
        let alert = UIAlertController(title: "先选择作品文件夹",
                                      message: "只需设置一次。相册会递归识别里面包含图片和 TXT 的作品文件夹。",
                                      preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "稍后", style: .cancel))
        alert.addAction(UIAlertAction(title: "选择文件夹", style: .default) { [weak self] _ in
            self?.presentFolderPicker()
        })
        present(alert, animated: true)
    }

    private func showError(_ text: String) {
        guard presentedViewController == nil else { return }
        library.consumeError()
        let alert = UIAlertController(title: "提示", message: text, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "知道了", style: .default))
        present(alert, animated: true)
    }

    private func showToast(_ text: String) {
        library.consumeMessage()
        toastView?.removeFromSuperview()
        let label = UILabel()
        label.text = text
        label.font = .boldSystemFont(ofSize: 14)
        label.textColor = .white
        label.backgroundColor = UIColor.black.withAlphaComponent(0.82)
        label.textAlignment = .center
        label.layer.cornerRadius = 18
        label.clipsToBounds = true
        label.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(label)
        NSLayoutConstraint.activate([
            label.centerXAnchor.constraint(equalTo: view.centerXAnchor),
            label.bottomAnchor.constraint(equalTo: view.safeAreaLayoutGuide.bottomAnchor, constant: -86),
            label.heightAnchor.constraint(equalToConstant: 36),
            label.widthAnchor.constraint(lessThanOrEqualTo: view.widthAnchor, constant: -40),
            label.widthAnchor.constraint(greaterThanOrEqualToConstant: 120)
        ])
        toastView = label
        UIView.animate(withDuration: 0.25, delay: 2, options: [], animations: { label.alpha = 0 }) {
            _ in label.removeFromSuperview()
        }
    }
}

enum AlbumToolbarSymbol { case plane, share, refresh, trash, settings, folder, phone, computer, gallery, tag }

enum AlbumToolbarIcon {
    static func image(_ symbol: AlbumToolbarSymbol, color: UIColor) -> UIImage {
        let size = CGSize(width: 23, height: 23)
        UIGraphicsBeginImageContextWithOptions(size, false, 0)
        defer { UIGraphicsEndImageContext() }
        color.setStroke()
        color.setFill()
        let path = UIBezierPath()
        path.lineWidth = 1.8
        path.lineCapStyle = .round
        path.lineJoinStyle = .round
        switch symbol {
        case .plane:
            path.move(to: CGPoint(x: 2.5, y: 3.5)); path.addLine(to: CGPoint(x: 21, y: 11.5))
            path.addLine(to: CGPoint(x: 2.5, y: 19.5)); path.addLine(to: CGPoint(x: 6.1, y: 11.5))
            path.close(); path.move(to: CGPoint(x: 6.1, y: 11.5)); path.addLine(to: CGPoint(x: 16.8, y: 11.5))
            path.stroke()
        case .share:
            path.move(to: CGPoint(x: 8.2, y: 10.2)); path.addLine(to: CGPoint(x: 15.4, y: 6.6))
            path.move(to: CGPoint(x: 8.2, y: 12.8)); path.addLine(to: CGPoint(x: 15.4, y: 16.4))
            path.move(to: CGPoint(x: 18.2, y: 7.9)); path.addLine(to: CGPoint(x: 18.2, y: 15.1))
            path.stroke()
            for center in [CGPoint(x: 5.2, y: 11.5), CGPoint(x: 18.2, y: 5.2), CGPoint(x: 18.2, y: 17.8)] {
                let dot = UIBezierPath(ovalIn: CGRect(x: center.x - 2.7, y: center.y - 2.7, width: 5.4, height: 5.4))
                dot.fill()
            }
        case .refresh:
            path.addArc(withCenter: CGPoint(x: 11.5, y: 11.5), radius: 7.2,
                        startAngle: -.pi * 0.10, endAngle: .pi * 0.90, clockwise: true)
            path.move(to: CGPoint(x: 4.3, y: 11.5))
            path.addArc(withCenter: CGPoint(x: 11.5, y: 11.5), radius: 7.2,
                        startAngle: .pi * 0.90, endAngle: .pi * 1.90, clockwise: true)
            path.move(to: CGPoint(x: 17.0, y: 4.6)); path.addLine(to: CGPoint(x: 18.9, y: 7.6))
            path.addLine(to: CGPoint(x: 15.4, y: 7.2))
            path.move(to: CGPoint(x: 6.0, y: 18.4)); path.addLine(to: CGPoint(x: 4.1, y: 15.4))
            path.addLine(to: CGPoint(x: 7.6, y: 15.8)); path.stroke()
        case .trash:
            path.move(to: CGPoint(x: 5.8, y: 7)); path.addLine(to: CGPoint(x: 17.2, y: 7))
            path.move(to: CGPoint(x: 8.5, y: 4.2)); path.addLine(to: CGPoint(x: 14.5, y: 4.2))
            path.move(to: CGPoint(x: 7.2, y: 7)); path.addLine(to: CGPoint(x: 8, y: 19))
            path.addLine(to: CGPoint(x: 15, y: 19)); path.addLine(to: CGPoint(x: 15.8, y: 7))
            path.move(to: CGPoint(x: 10, y: 10)); path.addLine(to: CGPoint(x: 10.3, y: 16))
            path.move(to: CGPoint(x: 13, y: 10)); path.addLine(to: CGPoint(x: 12.7, y: 16)); path.stroke()
        case .settings:
            path.addArc(withCenter: CGPoint(x: 11.5, y: 11.5), radius: 3.2,
                        startAngle: 0, endAngle: .pi * 2, clockwise: true)
            path.addArc(withCenter: CGPoint(x: 11.5, y: 11.5), radius: 6.2,
                        startAngle: 0, endAngle: .pi * 2, clockwise: true)
            for index in 0..<8 {
                let angle = CGFloat(index) * .pi / 4
                path.move(to: CGPoint(x: 11.5 + cos(angle) * 6.2, y: 11.5 + sin(angle) * 6.2))
                path.addLine(to: CGPoint(x: 11.5 + cos(angle) * 8.2, y: 11.5 + sin(angle) * 8.2))
            }
            path.stroke()
        case .tag:
            path.move(to: CGPoint(x: 3, y: 4)); path.addLine(to: CGPoint(x: 12, y: 4))
            path.addLine(to: CGPoint(x: 21, y: 13)); path.addLine(to: CGPoint(x: 13, y: 21))
            path.addLine(to: CGPoint(x: 3, y: 11)); path.close()
            path.move(to: CGPoint(x: 7.5, y: 8)); path.addLine(to: CGPoint(x: 8.5, y: 8))
            path.stroke()
        case .folder:
            path.move(to: CGPoint(x: 2.5, y: 7.2)); path.addLine(to: CGPoint(x: 8.8, y: 7.2))
            path.addLine(to: CGPoint(x: 10.7, y: 9.2)); path.addLine(to: CGPoint(x: 20.5, y: 9.2))
            path.addLine(to: CGPoint(x: 19.2, y: 18.6)); path.addLine(to: CGPoint(x: 3.8, y: 18.6))
            path.close(); path.stroke()
        case .phone:
            let body = UIBezierPath(roundedRect: CGRect(x: 5, y: 2, width: 13, height: 19), cornerRadius: 2.8)
            body.lineWidth = 1.6
            body.stroke()
            let screen = UIBezierPath(roundedRect: CGRect(x: 6.8, y: 4.8, width: 9.4, height: 12.5), cornerRadius: 1)
            screen.lineWidth = 1.0
            screen.stroke()
            let home = UIBezierPath(ovalIn: CGRect(x: 10.6, y: 18.2, width: 1.8, height: 1.8))
            home.fill()
        case .computer:
            let monitor = UIBezierPath(roundedRect: CGRect(x: 2.5, y: 3, width: 18, height: 12.5), cornerRadius: 2)
            monitor.lineWidth = 1.6
            monitor.stroke()
            let innerScreen = UIBezierPath(rect: CGRect(x: 4.5, y: 5, width: 14, height: 8.5))
            innerScreen.lineWidth = 1.0
            innerScreen.stroke()
            let stand = UIBezierPath()
            stand.move(to: CGPoint(x: 11.5, y: 15.5))
            stand.addLine(to: CGPoint(x: 11.5, y: 18.5))
            stand.lineWidth = 1.8
            stand.stroke()
            let base = UIBezierPath(roundedRect: CGRect(x: 7.5, y: 18.5, width: 8, height: 1.8), cornerRadius: 0.9)
            base.fill()
        case .gallery:
            let frame = UIBezierPath(roundedRect: CGRect(x: 3, y: 4, width: 17, height: 15), cornerRadius: 2.2)
            frame.lineWidth = 1.7
            frame.stroke()
            let sun = UIBezierPath(ovalIn: CGRect(x: 6.5, y: 7, width: 2.8, height: 2.8))
            sun.fill()
            path.move(to: CGPoint(x: 4.5, y: 17.5))
            path.addLine(to: CGPoint(x: 11.5, y: 11))
            path.addLine(to: CGPoint(x: 19, y: 17.5))
            path.stroke()
        }
        return UIGraphicsGetImageFromCurrentImageContext() ?? UIImage()
    }
}

private final class ThumbnailLoader {
    static let shared = ThumbnailLoader()
    private let cache = NSCache<NSURL, UIImage>()
    private let queue = DispatchQueue(label: "com.zwm.album.thumbnailLoader", qos: .userInitiated, attributes: .concurrent)

    private init() {
        cache.countLimit = 400
        cache.totalCostLimit = 80 * 1024 * 1024
    }

    func loadThumbnail(at url: URL, maxPixel: CGFloat = 200, completion: @escaping (UIImage?) -> Void) {
        let key = url as NSURL
        if let cached = cache.object(forKey: key) {
            completion(cached)
            return
        }

        queue.async {
            let options = [kCGImageSourceShouldCache: false] as CFDictionary
            guard let source = CGImageSourceCreateWithURL(url as CFURL, options) else {
                DispatchQueue.main.async { completion(nil) }
                return
            }
            let thumbnailOptions = [
                kCGImageSourceCreateThumbnailFromImageAlways: true,
                kCGImageSourceCreateThumbnailWithTransform: true,
                kCGImageSourceThumbnailMaxPixelSize: maxPixel,
                kCGImageSourceShouldCacheImmediately: true
            ] as CFDictionary

            if let cgImage = CGImageSourceCreateThumbnailAtIndex(source, 0, thumbnailOptions) {
                let image = UIImage(cgImage: cgImage)
                let cost = Int(maxPixel * maxPixel * 4)
                self.cache.setObject(image, forKey: key, cost: cost)
                DispatchQueue.main.async { completion(image) }
            } else {
                DispatchQueue.main.async { completion(nil) }
            }
        }
    }

    func clearCache() {
        cache.removeAllObjects()
    }
}

private final class ThumbnailButton: UIButton {
    let imageViewWidget = UIImageView()
    var currentURL: URL?
    var currentOnlinePath: String?
    private var currentOnlineWorkId: String?
    private(set) var failedOnlineLoad = false
    private let retryIndicator = UIActivityIndicatorView(style: .gray)
    private var widthConstraint: NSLayoutConstraint?
    private var heightConstraint: NSLayoutConstraint?

    override init(frame: CGRect) {
        super.init(frame: frame)
        imageViewWidget.contentMode = .scaleAspectFill
        imageViewWidget.clipsToBounds = true
        imageViewWidget.backgroundColor = AppColors.sharedBackground
        imageViewWidget.translatesAutoresizingMaskIntoConstraints = false
        addSubview(imageViewWidget)
        retryIndicator.color = AppColors.secondaryText
        retryIndicator.hidesWhenStopped = true
        retryIndicator.translatesAutoresizingMaskIntoConstraints = false
        addSubview(retryIndicator)
        translatesAutoresizingMaskIntoConstraints = false
        layer.cornerRadius = 10
        layer.borderWidth = 1
        refreshBorderColor()
        clipsToBounds = true
        let wc = widthAnchor.constraint(equalToConstant: 84)
        let hc = heightAnchor.constraint(equalToConstant: 112)
        widthConstraint = wc
        heightConstraint = hc
        NSLayoutConstraint.activate([
            imageViewWidget.leadingAnchor.constraint(equalTo: leadingAnchor),
            imageViewWidget.trailingAnchor.constraint(equalTo: trailingAnchor),
            imageViewWidget.topAnchor.constraint(equalTo: topAnchor),
            imageViewWidget.bottomAnchor.constraint(equalTo: bottomAnchor),
            retryIndicator.centerXAnchor.constraint(equalTo: centerXAnchor),
            retryIndicator.centerYAnchor.constraint(equalTo: centerYAnchor),
            wc,
            hc
        ])
    }

    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    private func refreshBorderColor() {
        if #available(iOS 13.0, *) {
            layer.borderColor = AppColors.separator.resolvedColor(with: traitCollection).cgColor
        } else {
            layer.borderColor = AppColors.separator.cgColor
        }
    }

    override func traitCollectionDidChange(_ previousTraitCollection: UITraitCollection?) {
        super.traitCollectionDidChange(previousTraitCollection)
        if #available(iOS 13.0, *), traitCollection.hasDifferentColorAppearance(comparedTo: previousTraitCollection) {
            refreshBorderColor()
        }
    }

    func setDimensions(width: CGFloat, height: CGFloat) {
        widthConstraint?.constant = width
        heightConstraint?.constant = height
        layer.cornerRadius = width <= 48 ? 6 : 8
    }

    func setSize(_ side: CGFloat) {
        setDimensions(width: side, height: side)
    }

    func load(url: URL) {
        currentURL = url
        currentOnlinePath = nil
        currentOnlineWorkId = nil
        failedOnlineLoad = false
        retryIndicator.stopAnimating()
        accessibilityLabel = nil
        imageViewWidget.image = nil
        imageViewWidget.contentMode = .scaleAspectFill
        imageViewWidget.tintColor = nil
        ThumbnailLoader.shared.loadThumbnail(at: url, maxPixel: 200) { [weak self] image in
            guard let self = self, self.currentURL == url else { return }
            self.imageViewWidget.image = image
        }
    }

    func loadOnline(path: String, workId: String? = nil, showsRetryProgress: Bool = false) {
        currentOnlinePath = path
        currentOnlineWorkId = workId
        currentURL = nil
        failedOnlineLoad = false
        if showsRetryProgress {
            retryIndicator.startAnimating()
            accessibilityLabel = "缩略图正在重试"
        } else {
            retryIndicator.stopAnimating()
            accessibilityLabel = "缩略图加载中"
        }
        imageViewWidget.image = nil
        imageViewWidget.contentMode = .scaleAspectFill
        imageViewWidget.tintColor = nil
        OnlineGalleryClient.shared.loadImage(path: path, workId: workId, isThumbnail: true, maxPixel: 200) { [weak self] image in
            guard let self = self,
                  self.currentOnlinePath == path,
                  self.currentOnlineWorkId == workId else { return }
            self.retryIndicator.stopAnimating()
            self.imageViewWidget.image = image
            self.imageViewWidget.contentMode = image == nil ? .center : .scaleAspectFill
            self.failedOnlineLoad = image == nil
            if image == nil {
                if #available(iOS 13.0, *) {
                    self.imageViewWidget.image = UIImage(systemName: "arrow.clockwise")
                    self.imageViewWidget.tintColor = AppColors.secondaryText
                }
                self.accessibilityLabel = "缩略图加载失败，轻点重试"
                if !showsRetryProgress {
                    DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { [weak self] in
                        guard let self = self, let window = self.window,
                              self.currentOnlinePath == path, self.currentOnlineWorkId == workId,
                              self.convert(self.bounds, to: window).intersects(window.bounds) else { return }
                        _ = self.retryOnlineLoadIfNeeded()
                    }
                }
            } else {
                self.accessibilityLabel = "查看图片"
            }
        }
    }

    func retryOnlineLoadIfNeeded() -> Bool {
        guard failedOnlineLoad, let path = currentOnlinePath else { return false }
        loadOnline(path: path, workId: currentOnlineWorkId, showsRetryProgress: true)
        return true
    }

    func prepareForReuse() {
        currentURL = nil
        currentOnlinePath = nil
        currentOnlineWorkId = nil
        failedOnlineLoad = false
        retryIndicator.stopAnimating()
        accessibilityLabel = nil
        imageViewWidget.image = nil
        imageViewWidget.contentMode = .scaleAspectFill
        imageViewWidget.tintColor = nil
    }
}

/// 对比视图专用双图卡片（左：原素材 / 右：AI 成品）
private final class ComparePairThumbView: UIControl {
    /// iPhone 上每个对比卡占一页横向空间，保证两张图都按 3:4 看得清楚。
    /// 旧版固定 190×158、84×112，实际只占安卓同类缩略图的一半。
    static var cardWidth: CGFloat {
        min(max(UIScreen.main.bounds.width - 32, 288), 360)
    }
    static var imageWidth: CGFloat { (cardWidth - 26) / 2 }
    static var imageHeight: CGFloat { imageWidth * 4.0 / 3.0 }
    static var cardHeight: CGFloat { imageHeight + 27 }

    override var intrinsicContentSize: CGSize {
        CGSize(width: Self.cardWidth, height: Self.cardHeight)
    }

    private let headerLabel = UILabel()
    private let leftImageView = UIImageView()
    private let rightImageView = UIImageView()
    private let leftBadge = UILabel()
    private let rightBadge = UILabel()
    private let emptySourceLabel = UILabel()

    var currentWorkId: String?
    var currentSourcePath: String?
    var currentOutputPath: String?

    override init(frame: CGRect) {
        super.init(frame: frame)
        translatesAutoresizingMaskIntoConstraints = false
        backgroundColor = AppColors.secondaryBackground
        layer.cornerRadius = 10
        // The compare preview is a content surface, not a framed card.
        layer.borderWidth = 0
        layer.borderColor = UIColor.clear.cgColor
        clipsToBounds = true

        headerLabel.font = .boldSystemFont(ofSize: 10.5)
        headerLabel.textColor = AppColors.brandLightText
        headerLabel.textAlignment = .center
        headerLabel.translatesAutoresizingMaskIntoConstraints = false
        addSubview(headerLabel)

        for iv in [leftImageView, rightImageView] {
            // Keep the complete source/final thumbnail visible. The 3:4 pane
            // is a preview window, not permission to crop arbitrary originals.
            iv.contentMode = .scaleAspectFit
            iv.clipsToBounds = true
            iv.layer.cornerRadius = 6
            iv.backgroundColor = AppColors.sharedBackground
            iv.isUserInteractionEnabled = false
            iv.translatesAutoresizingMaskIntoConstraints = false
            addSubview(iv)
        }

        // 空槽位是按页对齐的合法状态，不把它写成“无素材原片”，避免与
        // 加载失败混淆；真正的成品页仍继续显示在右侧。
        emptySourceLabel.text = "未关联素材"
        emptySourceLabel.font = .systemFont(ofSize: 10, weight: .medium)
        emptySourceLabel.textColor = AppColors.secondaryText
        emptySourceLabel.textAlignment = .center
        emptySourceLabel.translatesAutoresizingMaskIntoConstraints = false
        leftImageView.addSubview(emptySourceLabel)

        leftBadge.text = "素材"
        leftBadge.font = .systemFont(ofSize: 9.5, weight: .bold)
        leftBadge.textColor = .white
        leftBadge.backgroundColor = UIColor.black.withAlphaComponent(0.62)
        leftBadge.textAlignment = .center
        leftBadge.layer.cornerRadius = 4
        leftBadge.clipsToBounds = true
        leftBadge.translatesAutoresizingMaskIntoConstraints = false
        leftImageView.addSubview(leftBadge)

        rightBadge.text = "成品"
        rightBadge.font = .systemFont(ofSize: 9.5, weight: .bold)
        rightBadge.textColor = .white
        rightBadge.backgroundColor = UIColor(red: 0.06, green: 0.52, blue: 0.34, alpha: 0.85)
        rightBadge.textAlignment = .center
        rightBadge.layer.cornerRadius = 4
        rightBadge.clipsToBounds = true
        rightBadge.translatesAutoresizingMaskIntoConstraints = false
        rightImageView.addSubview(rightBadge)

        NSLayoutConstraint.activate([
            widthAnchor.constraint(equalToConstant: Self.cardWidth),
            heightAnchor.constraint(equalToConstant: Self.cardHeight),

            headerLabel.topAnchor.constraint(equalTo: topAnchor, constant: 3),
            headerLabel.leadingAnchor.constraint(equalTo: leadingAnchor, constant: 4),
            headerLabel.trailingAnchor.constraint(equalTo: trailingAnchor, constant: -4),
            headerLabel.heightAnchor.constraint(equalToConstant: 16),

            leftImageView.topAnchor.constraint(equalTo: headerLabel.bottomAnchor, constant: 2),
            leftImageView.leadingAnchor.constraint(equalTo: leadingAnchor, constant: 8),
            leftImageView.bottomAnchor.constraint(equalTo: bottomAnchor, constant: -6),
            leftImageView.widthAnchor.constraint(equalToConstant: Self.imageWidth),

            rightImageView.topAnchor.constraint(equalTo: headerLabel.bottomAnchor, constant: 2),
            rightImageView.leadingAnchor.constraint(equalTo: leftImageView.trailingAnchor, constant: 10),
            rightImageView.trailingAnchor.constraint(equalTo: trailingAnchor, constant: -8),
            rightImageView.bottomAnchor.constraint(equalTo: bottomAnchor, constant: -6),
            rightImageView.widthAnchor.constraint(equalToConstant: Self.imageWidth),

            emptySourceLabel.centerXAnchor.constraint(equalTo: leftImageView.centerXAnchor),
            emptySourceLabel.centerYAnchor.constraint(equalTo: leftImageView.centerYAnchor),

            leftBadge.centerXAnchor.constraint(equalTo: leftImageView.centerXAnchor),
            leftBadge.bottomAnchor.constraint(equalTo: leftImageView.bottomAnchor, constant: -8),
            leftBadge.widthAnchor.constraint(equalToConstant: 38),
            leftBadge.heightAnchor.constraint(equalToConstant: 18),

            rightBadge.centerXAnchor.constraint(equalTo: rightImageView.centerXAnchor),
            rightBadge.bottomAnchor.constraint(equalTo: rightImageView.bottomAnchor, constant: -8),
            rightBadge.widthAnchor.constraint(equalToConstant: 38),
            rightBadge.heightAnchor.constraint(equalToConstant: 18)
        ])
    }

    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    func configure(pageIndex: Int, workId: String, sourcePath: String, outputPath: String) {
        currentWorkId = workId
        currentSourcePath = sourcePath
        currentOutputPath = outputPath
        leftImageView.image = nil
        rightImageView.image = nil

        headerLabel.text = "P\(pageIndex + 1)"
        if sourcePath.isEmpty {
            emptySourceLabel.isHidden = false
            emptySourceLabel.text = "未关联素材"
        } else {
            emptySourceLabel.isHidden = true
            OnlineGalleryClient.shared.loadImage(path: sourcePath, workId: workId, isThumbnail: true, maxPixel: 220) { [weak self] img in
                guard let self = self, self.currentWorkId == workId, self.currentSourcePath == sourcePath else { return }
                self.leftImageView.image = img
                self.emptySourceLabel.isHidden = (img != nil)
                if img == nil {
                    self.emptySourceLabel.text = "原图未命中"
                }
            }
        }

        OnlineGalleryClient.shared.loadImage(path: outputPath, workId: workId, isThumbnail: true, maxPixel: 220) { [weak self] img in
            guard let self = self, self.currentWorkId == workId, self.currentOutputPath == outputPath else { return }
            self.rightImageView.image = img
        }
    }
}

/// 视频分享封面偏好（默认路线 C：将当前选定封面叠进视频第 1 帧，可一键切回「存相册 + 发原视频」）
enum VideoSharePreferences {
    private static let key = "video_share_embed_cover"

    static var embedCoverOnFirstFrame: Bool {
        get {
            guard UserDefaults.standard.object(forKey: key) != nil else { return true }
            return UserDefaults.standard.bool(forKey: key)
        }
        set {
            UserDefaults.standard.set(newValue, forKey: key)
        }
    }
}

/// 视频作品专用的紧凑单封面横向卡片（去掉空白「未关联素材」占位框，仅显示清晰封面 + ▶ 角标）
private final class VideoCoverThumbView: UIControl {
    static var cardWidth: CGFloat { ComparePairThumbView.imageWidth + 16 }
    static var cardHeight: CGFloat { ComparePairThumbView.cardHeight }

    private let headerLabel = UILabel()
    private let coverImageView = UIImageView()
    private let playCircle = UILabel()
    private let videoBadge = UILabel()

    var currentWorkId: String?
    var currentOutputPath: String?
    var coverImage: UIImage? { coverImageView.image }

    override init(frame: CGRect) {
        super.init(frame: frame)
        backgroundColor = AppColors.secondaryBackground
        layer.cornerRadius = 10
        clipsToBounds = true

        headerLabel.font = .boldSystemFont(ofSize: 10.5)
        headerLabel.textColor = AppColors.brandLightText
        headerLabel.textAlignment = .center
        headerLabel.translatesAutoresizingMaskIntoConstraints = false
        addSubview(headerLabel)

        coverImageView.contentMode = .scaleAspectFill
        coverImageView.clipsToBounds = true
        coverImageView.layer.cornerRadius = 6
        coverImageView.backgroundColor = AppColors.sharedBackground
        coverImageView.isUserInteractionEnabled = false
        coverImageView.translatesAutoresizingMaskIntoConstraints = false
        addSubview(coverImageView)

        playCircle.text = "▶"
        playCircle.font = .boldSystemFont(ofSize: 13)
        playCircle.textColor = .white
        playCircle.textAlignment = .center
        playCircle.backgroundColor = UIColor.black.withAlphaComponent(0.58)
        playCircle.layer.cornerRadius = 17
        playCircle.clipsToBounds = true
        playCircle.isUserInteractionEnabled = false
        playCircle.translatesAutoresizingMaskIntoConstraints = false
        coverImageView.addSubview(playCircle)

        videoBadge.text = "视频"
        videoBadge.font = .systemFont(ofSize: 9.5, weight: .bold)
        videoBadge.textColor = .white
        videoBadge.backgroundColor = UIColor(red: 0.06, green: 0.52, blue: 0.34, alpha: 0.88)
        videoBadge.textAlignment = .center
        videoBadge.layer.cornerRadius = 4
        videoBadge.clipsToBounds = true
        videoBadge.isUserInteractionEnabled = false
        videoBadge.translatesAutoresizingMaskIntoConstraints = false
        coverImageView.addSubview(videoBadge)

        NSLayoutConstraint.activate([
            widthAnchor.constraint(equalToConstant: Self.cardWidth),
            heightAnchor.constraint(equalToConstant: Self.cardHeight),

            headerLabel.topAnchor.constraint(equalTo: topAnchor, constant: 3),
            headerLabel.leadingAnchor.constraint(equalTo: leadingAnchor, constant: 4),
            headerLabel.trailingAnchor.constraint(equalTo: trailingAnchor, constant: -4),
            headerLabel.heightAnchor.constraint(equalToConstant: 16),

            coverImageView.topAnchor.constraint(equalTo: headerLabel.bottomAnchor, constant: 2),
            coverImageView.leadingAnchor.constraint(equalTo: leadingAnchor, constant: 6),
            coverImageView.trailingAnchor.constraint(equalTo: trailingAnchor, constant: -6),
            coverImageView.bottomAnchor.constraint(equalTo: bottomAnchor, constant: -6),

            playCircle.centerXAnchor.constraint(equalTo: coverImageView.centerXAnchor),
            playCircle.centerYAnchor.constraint(equalTo: coverImageView.centerYAnchor),
            playCircle.widthAnchor.constraint(equalToConstant: 34),
            playCircle.heightAnchor.constraint(equalToConstant: 34),

            videoBadge.trailingAnchor.constraint(equalTo: coverImageView.trailingAnchor, constant: -6),
            videoBadge.bottomAnchor.constraint(equalTo: coverImageView.bottomAnchor, constant: -6),
            videoBadge.widthAnchor.constraint(equalToConstant: 34),
            videoBadge.heightAnchor.constraint(equalToConstant: 18)
        ])
    }

    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    func configure(pageIndex: Int, totalCount: Int, workId: String, outputPath: String) {
        currentWorkId = workId
        currentOutputPath = outputPath
        coverImageView.image = nil
        headerLabel.text = totalCount > 1 ? "封面 \(pageIndex + 1)" : "视频封面"
        OnlineGalleryClient.shared.loadImage(path: outputPath, workId: workId, isThumbnail: true, maxPixel: 260) { [weak self] img in
            guard let self = self, self.currentWorkId == workId, self.currentOutputPath == outputPath else { return }
            self.coverImageView.image = img
        }
    }
}

private enum CopyParserCache {
    private static var cache: [URL: [AvailableCopyPlatform]] = [:]
    private static let lock = NSLock()

    static func platforms(for url: URL) -> [AvailableCopyPlatform] {
        lock.lock()
        if let cached = cache[url] {
            lock.unlock()
            return cached
        }
        lock.unlock()

        let text = (try? String(contentsOf: url, encoding: .utf8)) ?? ""
        let parsed = PlatformCopyParser.parseAvailablePlatforms(text)
        lock.lock()
        cache[url] = parsed
        lock.unlock()
        return parsed
    }

    static func clear() {
        lock.lock()
        cache.removeAll()
        lock.unlock()
    }
}

/// DSH-091 C1：长按平台按钮弹出的文案预览。
/// DSH-092 C5：补齐 Android AlertDialog 的**三个出口** —— 关闭 / 复制全文 / 前往使用。
/// 只复制（复制全文）仍然零副作用；「前往使用」才会复制 + 唤起分享 + 计使用次数。
private final class CopyPreviewViewController: UIViewController, UITextViewDelegate {
    private var bodyText: String
    private let versionLabel: String
    private let workId: String?
    private let subtitle = UILabel()
    private let textView = UITextView()
    private let saveButton = UIButton(type: .system)
    /// DSH-092 C5：「前往使用」—— 由外部注入，保持本类不知道分享细节。
    var onUse: (() -> Void)?

    init(title: String, text: String, workId: String? = nil, onUse: (() -> Void)? = nil) {
        self.bodyText = text
        self.versionLabel = title
        self.workId = workId
        self.onUse = onUse
        super.init(nibName: nil, bundle: nil)
        self.title = title
    }

    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    /// 与 Android 同一口径：`copyText.length()`（UTF-16 码元数），不是 Swift 的 `count`（字形数）。
    private var charCount: Int { (textView.text ?? bodyText).utf16.count }

    override func viewDidLoad() {
        super.viewDidLoad()
        // ⚠️ `.systemBackground` 要 iOS 13+，项目 deploymentTarget 更低 ⇒ 用 AppColors 的兜底版本
        view.backgroundColor = AppColors.background

        let isOnline = (workId != nil && !workId!.isEmpty)
        let tipSuffix = isOnline ? " · ✏️ 可直接编辑" : ""
        subtitle.text = "【\(versionLabel)】 共 \(charCount) 字\(tipSuffix)"
        subtitle.font = .systemFont(ofSize: 12)
        subtitle.textColor = AppColors.brandLightText
        subtitle.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(subtitle)

        textView.font = .systemFont(ofSize: 15)
        textView.isEditable = isOnline
        // Android 是 `setTextIsSelectable(true)` —— iOS 对应允许选中拷贝。
        textView.isSelectable = true
        textView.text = bodyText
        textView.textColor = AppColors.text
        textView.delegate = self
        textView.layer.cornerRadius = 8
        textView.backgroundColor = isOnline ? AppColors.secondaryBackground : .clear
        textView.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(textView)

        saveButton.setTitle("💾 保存修改到电脑真源", for: .normal)
        saveButton.titleLabel?.font = .systemFont(ofSize: 15, weight: .semibold)
        saveButton.setTitleColor(.white, for: .normal)
        saveButton.backgroundColor = AppColors.brandSolidBg
        saveButton.layer.cornerRadius = 8
        saveButton.addTarget(self, action: #selector(saveTapped), for: .touchUpInside)
        saveButton.translatesAutoresizingMaskIntoConstraints = false

        let copyButton = UIButton(type: .system)
        copyButton.setTitle("复制全文", for: .normal)
        copyButton.titleLabel?.font = .systemFont(ofSize: 15, weight: .semibold)
        copyButton.addTarget(self, action: #selector(copyAllTapped), for: .touchUpInside)
        let useButton = UIButton(type: .system)
        useButton.setTitle("前往使用", for: .normal)
        useButton.titleLabel?.font = .systemFont(ofSize: 15, weight: .semibold)
        useButton.addTarget(self, action: #selector(useTapped), for: .touchUpInside)
        let bar = UIStackView(arrangedSubviews: [copyButton, useButton])
        bar.axis = .horizontal
        bar.distribution = .fillEqually
        bar.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(bar)

        var constraints = [
            subtitle.leadingAnchor.constraint(equalTo: view.leadingAnchor, constant: 16),
            subtitle.trailingAnchor.constraint(equalTo: view.trailingAnchor, constant: -16),
            subtitle.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor, constant: 10),

            textView.leadingAnchor.constraint(equalTo: view.leadingAnchor, constant: 16),
            textView.trailingAnchor.constraint(equalTo: view.trailingAnchor, constant: -16),
            textView.topAnchor.constraint(equalTo: subtitle.bottomAnchor, constant: 8),

            bar.leadingAnchor.constraint(equalTo: view.leadingAnchor, constant: 16),
            bar.trailingAnchor.constraint(equalTo: view.trailingAnchor, constant: -16),
            bar.bottomAnchor.constraint(equalTo: view.safeAreaLayoutGuide.bottomAnchor, constant: -10),
            bar.heightAnchor.constraint(equalToConstant: 44)
        ]

        if isOnline {
            view.addSubview(saveButton)
            constraints.append(contentsOf: [
                textView.bottomAnchor.constraint(equalTo: saveButton.topAnchor, constant: -10),
                saveButton.leadingAnchor.constraint(equalTo: view.leadingAnchor, constant: 16),
                saveButton.trailingAnchor.constraint(equalTo: view.trailingAnchor, constant: -16),
                saveButton.bottomAnchor.constraint(equalTo: bar.topAnchor, constant: -8),
                saveButton.heightAnchor.constraint(equalToConstant: 40)
            ])
        } else {
            constraints.append(textView.bottomAnchor.constraint(equalTo: bar.topAnchor, constant: -8))
        }

        NSLayoutConstraint.activate(constraints)
        navigationItem.rightBarButtonItem = UIBarButtonItem(barButtonSystemItem: .done,
                                                           target: self,
                                                           action: #selector(closeTapped))
    }

    func textViewDidChange(_ textView: UITextView) {
        bodyText = textView.text
        let isOnline = (workId != nil && !workId!.isEmpty)
        let tipSuffix = isOnline ? " · ✏️ 可直接编辑" : ""
        subtitle.text = "【\(versionLabel)】 共 \(charCount) 字\(tipSuffix)"
    }

    @objc private func closeTapped() { dismiss(animated: true) }

    /// DSH-138: 保存修改到电脑真源文案.txt
    @objc private func saveTapped() {
        guard let wid = workId, !wid.isEmpty else { return }
        let currentText = textView.text ?? ""
        if currentText.trimmingCharacters(in: .whitespacesAndNewlines).count < 30 {
            showToast("⚠️ 文案内容过少（需>=30字），为防误删已拦截保存")
            return
        }
        saveButton.isEnabled = false
        saveButton.setTitle("⏳ 正在保存至电脑...", for: .normal)
        OnlineGalleryClient.shared.updateCopy(workId: wid, updatedCopy: currentText, versionTag: versionLabel) { [weak self] ok, msg in
            guard let self = self else { return }
            self.saveButton.isEnabled = true
            self.saveButton.setTitle("💾 保存修改到电脑真源", for: .normal)
            self.showToast(ok ? "✅ " + msg : "❌ " + msg)
        }
    }

    /// 复制全文：**不分享、不计使用次数**（Android `setNeutralButton` 同语义）。
    @objc private func copyAllTapped() {
        let rawText = textView.text ?? bodyText
        let textToCopy = PlatformCopyParser.normalizeCopyTextForClipboard(rawText)
        UIPasteboard.general.string = textToCopy
        showToast("已复制 \(versionLabel) 全文 (\(textToCopy.utf16.count)字)")
        if ClipboardSyncPreferences.isEnabled {
            OnlineGalleryClient.shared.syncClipboard(textToCopy)
        }
    }

    private func showToast(_ message: String) {
        let toast = UILabel()
        toast.text = message
        toast.backgroundColor = UIColor(white: 0.1, alpha: 0.85)
        toast.textColor = .white
        toast.font = .systemFont(ofSize: 13)
        toast.textAlignment = .center
        toast.layer.cornerRadius = 8
        toast.clipsToBounds = true
        toast.alpha = 0
        toast.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(toast)
        NSLayoutConstraint.activate([
            toast.centerXAnchor.constraint(equalTo: view.centerXAnchor),
            toast.bottomAnchor.constraint(equalTo: view.safeAreaLayoutGuide.bottomAnchor, constant: -70),
            toast.heightAnchor.constraint(equalToConstant: 36),
            toast.leadingAnchor.constraint(greaterThanOrEqualTo: view.leadingAnchor, constant: 16),
            toast.trailingAnchor.constraint(lessThanOrEqualTo: view.trailingAnchor, constant: -16)
        ])
        UIView.animate(withDuration: 0.2, animations: { toast.alpha = 1 }, completion: { _ in
            UIView.animate(withDuration: 0.3, delay: 1.2, animations: { toast.alpha = 0 },
                           completion: { _ in toast.removeFromSuperview() })
        })
    }

    /// 前往使用：复制 + 关闭 + 交回外层唤起分享（有副作用，与长按预览的只读语义严格分开）。
    @objc private func useTapped() {
        let rawText = textView.text ?? bodyText
        let textToCopy = PlatformCopyParser.normalizeCopyTextForClipboard(rawText)
        UIPasteboard.general.string = textToCopy
        if ClipboardSyncPreferences.isEnabled {
            OnlineGalleryClient.shared.syncClipboard(textToCopy)
        }
        let handler = onUse
        dismiss(animated: true) { handler?() }
    }
}

/// DSH-092 C6：在线列表底部的「加载更多作品 (已显示 X / N 套)」。
/// 文案与 Android `MainActivity:3575` 逐字对齐。
private final class LoadMoreFooterView: UICollectionReusableView {
    private let button = UIButton(type: .system)
    var onTap: (() -> Void)?

    override init(frame: CGRect) {
        super.init(frame: frame)
        button.titleLabel?.font = .systemFont(ofSize: 13)
        button.setTitleColor(AppColors.brandLightText, for: .normal)
        button.layer.cornerRadius = 14
        button.layer.borderWidth = 1
        refreshBorderColor()
        button.addTarget(self, action: #selector(tapped), for: .touchUpInside)
        button.translatesAutoresizingMaskIntoConstraints = false
        addSubview(button)
        NSLayoutConstraint.activate([
            button.leadingAnchor.constraint(equalTo: leadingAnchor, constant: 16),
            button.trailingAnchor.constraint(equalTo: trailingAnchor, constant: -16),
            button.topAnchor.constraint(equalTo: topAnchor, constant: 6),
            button.heightAnchor.constraint(equalToConstant: 44)
        ])
    }

    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    private func refreshBorderColor() {
        let border = AppColors.pinnedTabBorder
        if #available(iOS 13.0, *) {
            button.layer.borderColor = border.resolvedColor(with: traitCollection).cgColor
        } else {
            button.layer.borderColor = border.cgColor
        }
    }

    override func traitCollectionDidChange(_ previousTraitCollection: UITraitCollection?) {
        super.traitCollectionDidChange(previousTraitCollection)
        if #available(iOS 13.0, *), traitCollection.hasDifferentColorAppearance(comparedTo: previousTraitCollection) {
            refreshBorderColor()
        }
    }

    func configure(shown: Int, total: Int) {
        button.setTitle("加载更多作品 (已显示 \(shown) / \(total) 套)", for: .normal)
    }

    @objc private func tapped() { onTap?() }
}

/// DSH-091 C3：平台按钮的**换行容器** —— 对齐 Android `FlowLayout`（横向排满自动折行）。
/// iOS 之前是「单行横向滚动」，V4.5 的 11 个版本要左右滑才看得全；Android 用 FlowLayout
/// 直接换行全展开。本类把 `FlowLayout.onMeasure/onLayout` 的数学原样搬过来。
private final class PlatformFlowView: UIView {
    /// 对齐 Android `FlowLayout.setHorizontalSpacing(dp(8))`
    var horizontalSpacing: CGFloat = 8
    /// 对齐 Android `FlowLayout.setVerticalSpacing(dp(8))`
    var verticalSpacing: CGFloat = 8
    /// 按钮固定行高（对齐 Android `compactButton` 的 dp(36)）
    var rowHeight: CGFloat = 36

    /// 兼容 `UIStackView` 的调用面 —— `WorkCell` 里的增删代码一行都不用改。
    var arrangedSubviews: [UIView] { subviews }

    func addArrangedSubview(_ view: UIView) {
        view.translatesAutoresizingMaskIntoConstraints = true
        addSubview(view)
        setNeedsLayout()
        invalidateIntrinsicContentSize()
    }

    func removeArrangedSubview(_ view: UIView) { view.removeFromSuperview() }

    /// 折行试算 + 居中布局：`apply = true` 时同时写 frame。返回所需总高度。
    /// DSH-097：每行累计可见子视图宽度 → 行末用 (width - lineWidth) / 2 当 lineXOffset，
    /// 整行 view 加上 lineXOffset 实现居中（与 Android FlowLayout.onLayout 中的 rowXCenter 同语义）。
    private func measure(width: CGFloat, apply: Bool) -> CGFloat {
        var x: CGFloat = 0
        var y: CGFloat = 0
        var lineHeight: CGFloat = 0
        var lineWidth: CGFloat = 0          // 当前行已用宽度（含 horizontalSpacing）
        var lineRow: [(view: UIView, xInLine: CGFloat, width: CGFloat)] = []  // 待居中的本行视图
        var totalHeight: CGFloat = 0
        for view in subviews where !view.isHidden {
            var w: CGFloat = view.intrinsicContentSize.width
            if let btn = view as? UIButton, let title = btn.currentTitle, !title.isEmpty {
                let font = btn.titleLabel?.font ?? UIFont.systemFont(ofSize: 13, weight: .semibold)
                let textW = (title as NSString).size(withAttributes: [.font: font]).width + WorkCell.platformButtonPadding
                w = max(w, textW)
            }
            w = max(min(w, width), 44)
            // 换行：先结算上一行 lineXOffset，再开新行
            if x > 0, x + horizontalSpacing + w > width {
                if apply {
                    let lineXOffset = max((width - (lineWidth - horizontalSpacing)) / 2, 0)
                    for item in lineRow {
                        item.view.frame = CGRect(x: lineXOffset + item.xInLine,
                                                 y: y,
                                                 width: item.width,
                                                 height: rowHeight)
                    }
                }
                totalHeight += lineHeight + verticalSpacing
                x = 0
                y = totalHeight
                lineHeight = 0
                lineWidth = 0
                lineRow.removeAll(keepingCapacity: true)
            }
            if apply {
                lineRow.append((view, x, w))
            }
            x += w + horizontalSpacing
            lineWidth += w + horizontalSpacing
            lineHeight = max(lineHeight, rowHeight)
        }
        // 末行同样要居中
        if apply, !lineRow.isEmpty {
            let lineXOffset = max((width - (lineWidth - horizontalSpacing)) / 2, 0)
            for item in lineRow {
                item.view.frame = CGRect(x: lineXOffset + item.xInLine,
                                         y: y,
                                         width: item.width,
                                         height: rowHeight)
            }
        }
        return totalHeight + lineHeight
    }

    /// `intrinsicContentSize` 可能在宽度确定之前被问到 —— 逐级回退，避免算成 1 行。
    private var fallbackWidth: CGFloat {
        if bounds.width > 0 { return bounds.width }
        if let s = superview?.bounds.width, s > 0 { return s }
        return UIScreen.main.bounds.width - 44
    }

    private var effectiveWidth: CGFloat { bounds.width > 0 ? bounds.width : fallbackWidth }

    override func layoutSubviews() {
        super.layoutSubviews()
        _ = measure(width: effectiveWidth, apply: true)
    }

    override var intrinsicContentSize: CGSize {
        let w = effectiveWidth
        return CGSize(width: w, height: measure(width: w, apply: false))
    }

    /// `UIStackView` 排布时走这个入口 —— 必须按「给到的宽度」算，否则高度永远按 1 行算。
    override func systemLayoutSizeFitting(
        _ targetSize: CGSize,
        withHorizontalFittingPriority horizontalFittingPriority: UILayoutPriority,
        verticalFittingPriority: UILayoutPriority) -> CGSize {
        let w = targetSize.width > 0 ? targetSize.width : fallbackWidth
        return CGSize(width: w, height: measure(width: w, apply: false))
    }
}

private final class WorkCell: UICollectionViewCell, UIGestureRecognizerDelegate {
    var onCategoryStep: ((Int) -> Void)?
    private lazy var categoryPan: UIPanGestureRecognizer = {
        let pan = UIPanGestureRecognizer(target: self, action: #selector(categoryDragged(_:)))
        pan.maximumNumberOfTouches = 1
        pan.delegate = self
        return pan
    }()

    func gestureRecognizer(_ gestureRecognizer: UIGestureRecognizer, shouldReceive touch: UITouch) -> Bool {
        guard gestureRecognizer === categoryPan else { return true }
        return onCategoryStep != nil && touch.location(in: previewScroll).y >= previewScroll.bounds.maxY
    }

    override func gestureRecognizerShouldBegin(_ gestureRecognizer: UIGestureRecognizer) -> Bool {
        guard gestureRecognizer === categoryPan else { return super.gestureRecognizerShouldBegin(gestureRecognizer) }
        let delta = categoryPan.translation(in: contentView)
        return abs(delta.x) > abs(delta.y) * 1.5
    }

    func gestureRecognizer(_ gestureRecognizer: UIGestureRecognizer, shouldBeRequiredToFailBy other: UIGestureRecognizer) -> Bool {
        return gestureRecognizer === categoryPan && other === (other.view as? UICollectionView)?.panGestureRecognizer
    }

    @objc private func categoryDragged(_ pan: UIPanGestureRecognizer) {
        guard pan.state == .ended else { return }
        let delta = pan.translation(in: contentView)
        guard abs(delta.x) >= 32, abs(delta.x) > abs(delta.y) * 1.5 else { return }
        onCategoryStep?(delta.x < 0 ? 1 : -1)
    }

    private let icon = UILabel()
    private let count = UILabel()
    private let name = UILabel()
    private let previewScroll = UIScrollView()
    private let previewStack = UIStackView()
    private let detail = UILabel()
    private let resetButton = WorkCapsuleButton(type: .custom)
    private let deleteButton = WorkCapsuleButton(type: .custom)
    /// 「复制路径」：紧跟在「删除」之后，复制该作品文件夹的绝对路径
    private let copyPathButton = WorkCapsuleButton(type: .custom)
    /// 平台按钮区（可横向滚动）。
    /// 按钮**数量由解析结果决定**：V4.5 多版本文案（`<<<COPY_FORMAT:MULTI>>>`）会解析出
    /// 11 个版本，因此不能像旧版那样写死三个按钮 —— 与 Android 的动态渲染对齐。
    /// 平台按钮区（**换行全展开**，DSH-091 C3 对齐 Android FlowLayout）。
    private let platformRow = PlatformFlowView()
    /// 操作行：重置 / 删除 / 复制路径。数量固定，不随平台数变化。
    private let workLabelsButton = UIButton(type: .system)
    private let moreTagsLabel = UILabel()
    var onLabels: (() -> Void)?
    private let actionRow = UIStackView()
    private let platformContainer = UIStackView()
    /// 当前卡片上每个平台按钮对应的解析结果，下标 = `button.tag`。
    /// 分享时必须用它取「被点的这一条」的正文：MULTI 格式下 11 个版本里有 10 个
    /// `platform` 都是 `.general`，若按 platform 回查会全部命中第一条。
    private var platformItems: [AvailableCopyPlatform] = []
    /// 平台按钮左右 `contentEdgeInsets` 之和（15 + 15）—— 与 `rebuildPlatformButtons` 保持一致，
    /// `sizeForItemAt` 预估行数时要用到，两边必须同源。
    static let platformButtonPadding: CGFloat = 10
    /// 平台按钮间距（对齐 Android `FlowLayout` 的 dp(8)）
    static let platformSpacing: CGFloat = 4
    /// 平台按钮行高（对齐 Android `compactButton` 的 dp(36)）
    static var platformRowHeight: CGFloat { max(36, platformFont(used: true).lineHeight + 10) }
    static func platformFont(used: Bool) -> UIFont {
        UIFontMetrics(forTextStyle: .caption1).scaledFont(
            for: .systemFont(ofSize: 12, weight: used ? .bold : .semibold))
    }

    static func platformTitle(_ item: AvailableCopyPlatform, used: Bool) -> String {
        (used ? "✓ " : "") + PlatformCopyParser.albumLabel(item.buttonLabel)
    }

    static func localCopyUsed(_ item: AvailableCopyPlatform, at index: Int,
                              count: Int, work: WorkItem) -> Bool {
        let slot = PlatformCopyParser.albumSlot(item.buttonLabel)
        if slot != 0 { return work.usedCopyVersions.contains(item.buttonLabel) }
        switch index {
        case 0: return count <= 1 ? work.shareCount > 0 : work.xhsShareCount > 0
        case 1: return count == 2 && work.shareCount > 0 && work.xhsShareCount == 0
        case 2: return count >= 3 && work.douyinShareCount > 0
        default: return false
        }
    }
    /// 卡片基准高度（平台按钮 1 行时）。
    static let cardBaseHeight: CGFloat = 276
    /// 列表视图卡片基准高度（紧凑小缩略图与底部操作行）
    static let listBaseHeight: CGFloat = 188
    /// 对比视图卡片基准高度（自适应 3:4 双图区 + 底部操作行）
    static var compareBaseHeight: CGFloat { ComparePairThumbView.cardHeight + 172 }
    /// 元信息行每多一行（⇢ ✓ 平台明细）增加的高度（单行约 18pt）
    static let cardDetailLineStep: CGFloat = 18
    /// 空壳作品占位按钮文案（单一真源：`makeCopyMissingButton` 与 `sizeForItemAt` 共用）
    static let copyMissingTitle = "⚠️ 文案缺失（空壳作品，不可分发）"
    /// 本卡片当前渲染的是「在线作品」还是「手机本地作品」——决定平台按钮走哪个回调。
    private var isOnlineCard = false
    private var isUsedCard = false
    private var currentIsVideoCard = false
    private var currentViewMode: LibraryViewController.GalleryViewMode = .grid
    private var previewScrollHeightConstraint: NSLayoutConstraint?

    /// 本地作品：回调直接携带「被点的那一条」（按钮文案 + 正文），不再只传平台。
    var onShare: ((AvailableCopyPlatform) -> Void)?
    var onPreview: ((Int) -> Void)?
    /// DSH-091：长按平台按钮 → 预览该版本文案（零副作用：不复制、不计使用次数）。
    /// 对齐 Android `MainActivity` 平台按钮的 `setOnLongClickListener`。—— 供 C1 契约识别。
    var onCopyPreview: ((AvailableCopyPlatform) -> Void)?
    /// 长按手势识别器标记名（供源码级契约 `platformLongPress` 识别）
    private static let platformLongPressName = "platformLongPress"
    var onReset: (() -> Void)?
    var onDelete: (() -> Void)?
    /// 本地作品：复制手机上的作品文件夹路径
    var onCopyPath: (() -> Void)?

    /// 在线作品：同上，携带「被点的那一条」。
    var onOnlineShare: ((AvailableCopyPlatform) -> Void)?
    var onOnlinePreview: ((Int, UIImage?) -> Void)?
    /// 在线作品对比视图：点击任意对比卡打开全屏同框对比预览
    var onOnlineComparePreview: ((Int) -> Void)?
    var onOnlineDelete: (() -> Void)?
    var onOnlineReset: (() -> Void)?
    /// 在线作品：复制电脑成品库里的作品文件夹路径
    var onOnlineCopyPath: (() -> Void)?
    /// 在线作品：长按「复制路径」1.5 秒直接在电脑打开文件夹
    var onOnlineOpenFolder: (() -> Void)?
    private lazy var copyPathLongPressGesture: UILongPressGestureRecognizer = {
        let g = UILongPressGestureRecognizer(target: self, action: #selector(copyPathLongPressed(_:)))
        g.minimumPressDuration = 1.5
        return g
    }()

    var firstThumbnailImage: UIImage? {
        if let tb = previewStack.arrangedSubviews.first as? ThumbnailButton {
            return tb.imageViewWidget.image
        }
        if let vc = previewStack.arrangedSubviews.first as? VideoCoverThumbView {
            return vc.coverImage
        }
        return nil
    }

    override init(frame: CGRect) {
        super.init(frame: frame)
        contentView.layer.cornerRadius = 16
        contentView.layer.borderWidth = 1
        name.font = .boldSystemFont(ofSize: 14.5)
        name.numberOfLines = 1
        name.isUserInteractionEnabled = true
        name.setContentCompressionResistancePriority(.required, for: .vertical)
        name.setContentHuggingPriority(.required, for: .vertical)
        let nameTap = UITapGestureRecognizer(target: self, action: #selector(cardHeaderTapped))
        name.addGestureRecognizer(nameTap)

        detail.font = .systemFont(ofSize: 11.5)
        detail.textColor = AppColors.secondaryText
        detail.numberOfLines = 0
        detail.isUserInteractionEnabled = true
        detail.setContentCompressionResistancePriority(.defaultHigh, for: .vertical)
        let detailTap = UITapGestureRecognizer(target: self, action: #selector(cardHeaderTapped))
        detail.addGestureRecognizer(detailTap)
        contentView.addGestureRecognizer(categoryPan)
        previewScroll.showsHorizontalScrollIndicator = false
        previewScroll.alwaysBounceHorizontal = false
        previewScroll.accessibilityLabel = "作品缩略图，可横向查看全部图片"
        previewStack.axis = .horizontal
        previewStack.spacing = 6
        previewStack.alignment = .center
        previewStack.translatesAutoresizingMaskIntoConstraints = false
        previewScroll.addSubview(previewStack)
        NSLayoutConstraint.activate([
            previewStack.leadingAnchor.constraint(equalTo: previewScroll.contentLayoutGuide.leadingAnchor),
            previewStack.trailingAnchor.constraint(equalTo: previewScroll.contentLayoutGuide.trailingAnchor),
            previewStack.topAnchor.constraint(equalTo: previewScroll.contentLayoutGuide.topAnchor),
            previewStack.bottomAnchor.constraint(equalTo: previewScroll.contentLayoutGuide.bottomAnchor),
            previewStack.heightAnchor.constraint(equalTo: previewScroll.frameLayoutGuide.heightAnchor)
        ])
        configureResetButton()
        configureDeleteButton()
        configureCopyPathButton()
        copyPathButton.addGestureRecognizer(copyPathLongPressGesture)

        // DSH-091 C3：换行参数逐项对齐 Android `FlowLayout`
        // （horizontalSpacing = verticalSpacing = dp(8)，按钮高 dp(36)）。
        platformRow.horizontalSpacing = WorkCell.platformSpacing
        platformRow.verticalSpacing = WorkCell.platformSpacing
        platformRow.rowHeight = WorkCell.platformRowHeight
        platformRow.translatesAutoresizingMaskIntoConstraints = false

        actionRow.axis = .horizontal
        actionRow.spacing = 8
        actionRow.alignment = .fill
        actionRow.distribution = .fillEqually
        platformContainer.axis = .vertical
        platformContainer.spacing = 6
        platformContainer.addArrangedSubview(platformRow)
        platformContainer.addArrangedSubview(actionRow)
        actionRow.translatesAutoresizingMaskIntoConstraints = false
        actionRow.heightAnchor.constraint(greaterThanOrEqualToConstant: 44).isActive = true
        actionRow.setContentCompressionResistancePriority(.required, for: .vertical)
        platformContainer.setContentCompressionResistancePriority(.required, for: .vertical)

        workLabelsButton.tintColor = AppColors.secondaryText
        workLabelsButton.setImage(AlbumToolbarIcon.image(.tag, color: AppColors.secondaryText), for: .normal)
        workLabelsButton.setTitleColor(AppColors.secondaryText, for: .normal)
        workLabelsButton.titleLabel?.font = .systemFont(ofSize: 11)
        workLabelsButton.titleLabel?.lineBreakMode = .byTruncatingTail
        workLabelsButton.contentHorizontalAlignment = .leading
        workLabelsButton.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
        workLabelsButton.addTarget(self, action: #selector(labelsTapped), for: .touchUpInside)
        moreTagsLabel.font = .systemFont(ofSize: 11, weight: .semibold)
        moreTagsLabel.textColor = AppColors.secondaryText
        moreTagsLabel.setContentCompressionResistancePriority(.required, for: .horizontal)
        let labelRow = UIStackView(arrangedSubviews: [workLabelsButton, moreTagsLabel])
        labelRow.alignment = .center
        labelRow.spacing = 4
        labelRow.heightAnchor.constraint(equalToConstant: 32).isActive = true
        let stack = UIStackView(arrangedSubviews: [name, previewScroll, detail, labelRow, platformContainer])
        stack.axis = .vertical
        stack.spacing = 5
        stack.translatesAutoresizingMaskIntoConstraints = false
        contentView.addSubview(stack)
        let pshc = previewScroll.heightAnchor.constraint(equalToConstant: 116)
        previewScrollHeightConstraint = pshc
        NSLayoutConstraint.activate([
            stack.leadingAnchor.constraint(equalTo: contentView.leadingAnchor, constant: 12),
            stack.trailingAnchor.constraint(equalTo: contentView.trailingAnchor, constant: -12),
            stack.topAnchor.constraint(equalTo: contentView.topAnchor, constant: 10),
            pshc,
            // 平台区高度由 `PlatformFlowView.intrinsicContentSize` 决定（换行后自动增高），
            // 不再写死 36 —— 卡片高度在 `sizeForItemAt` 里按行数同步补偿。
        ])
        let bottomConstraint = stack.bottomAnchor.constraint(equalTo: contentView.bottomAnchor, constant: -10)
        bottomConstraint.priority = UILayoutPriority(999)
        bottomConstraint.isActive = true
    }

    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    override func prepareForReuse() {
        super.prepareForReuse()
        onShare = nil
        onPreview = nil
        onReset = nil
        onDelete = nil
        onOnlineShare = nil
        onOnlinePreview = nil
        onCategoryStep = nil
        onOnlineComparePreview = nil
        onOnlineDelete = nil
        onOnlineReset = nil
        for view in previewStack.arrangedSubviews {
            if let tb = view as? ThumbnailButton {
                tb.prepareForReuse()
            } else if let cp = view as? ComparePairThumbView {
                cp.currentWorkId = nil
                cp.currentSourcePath = nil
                cp.currentOutputPath = nil
            } else if let vc = view as? VideoCoverThumbView {
                vc.currentWorkId = nil
                vc.currentOutputPath = nil
            }
        }
    }

    private func applyViewModeLayout(_ viewMode: LibraryViewController.GalleryViewMode, hasSourceCompare: Bool = true) {
        currentViewMode = viewMode
        switch viewMode {
        case .grid:
            previewScrollHeightConstraint?.constant = 116
            actionRow.isHidden = false
        case .list:
            previewScrollHeightConstraint?.constant = 44
            actionRow.isHidden = false
        case .compare:
            previewScrollHeightConstraint?.constant = ComparePairThumbView.cardHeight
            actionRow.isHidden = false
        }
    }

    /// DSH-093 C12：自动清理倒计时 —— 文案与 Android `deleteCountdown` 逐字一致：
    /// 「N 分钟后自动删除」/「N 小时后自动删除」/「N 小时 M 分钟后自动删除」/「即将自动删除」。
    /// 没设清理计划就返回空串（调用方据此整行不追加，不留空行）。
    static func deleteCountdownText(deleteScheduledAtMs: Double?) -> String {
        guard let ms = deleteScheduledAtMs, ms > 0 else { return "" }
        let remaining = ms - Date().timeIntervalSince1970 * 1000
        if remaining <= 0 { return "即将自动删除" }
        let minutes = max(1, Int((remaining + 59_999.0) / 60_000.0))
        if minutes < 60 { return "\(minutes) 分钟后自动删除" }
        let hours = minutes / 60
        let rest = minutes % 60
        return rest == 0 ? "\(hours) 小时后自动删除"
            : "\(hours) 小时 \(rest) 分钟后自动删除"
    }

    /// 卡片日期后缀：与 Android `extractTimestampBadge` 同源同格式（`MM-dd HH:mm`），
    /// 从作品 id/title 的 `yyyyMMdd_HHmmss` 前缀解析；解析不到返回空串（调用方省略）。
    static func cardDateSuffix(_ rawID: String, _ rawTitle: String) -> String {
        let pattern = "^(\\d{4})(\\d{2})(\\d{2})_(\\d{2})(\\d{2})"
        guard let re = try? NSRegularExpression(pattern: pattern) else { return "" }
        for raw in [rawID, rawTitle] where !raw.isEmpty {
            let full = NSRange(raw.startIndex..<raw.endIndex, in: raw)
            guard let m = re.firstMatch(in: raw, range: full), m.numberOfRanges >= 6 else { continue }
            func part(_ i: Int) -> String {
                guard let r = Range(m.range(at: i), in: raw) else { return "" }
                return String(raw[r])
            }
            return part(2) + "-" + part(3) + " " + part(4) + ":" + part(5)
        }
        return ""
    }

    func refreshDynamicBorders() {
        let stroke: UIColor
        if isOnlineCard {
            if currentViewMode == .compare {
                stroke = UIColor(red: 0.08, green: 0.56, blue: 0.36, alpha: 0.42)
            } else if isUsedCard {
                stroke = AppColors.cardUsedStroke
            } else {
                stroke = AppColors.onlineBlueText.withAlphaComponent(0.25)
            }
        } else {
            stroke = AppColors.separator
        }
        if #available(iOS 13.0, *) {
            contentView.layer.borderColor = stroke.resolvedColor(with: traitCollection).cgColor
        } else {
            contentView.layer.borderColor = stroke.cgColor
        }
    }

    override func traitCollectionDidChange(_ previousTraitCollection: UITraitCollection?) {
        super.traitCollectionDidChange(previousTraitCollection)
        if #available(iOS 13.0, *), traitCollection.hasDifferentColorAppearance(comparedTo: previousTraitCollection) {
            refreshDynamicBorders()
        }
    }

    func configureOnline(_ entry: OnlineWorkEntry, viewMode: LibraryViewController.GalleryViewMode = .grid) {
        isOnlineCard = true
        let record = OnlineWorkLifecycle.getRecord(id: entry.id)
        let usedCount = max(entry.useCount, record?.useCount ?? 0)
        isUsedCard = usedCount > 0 || entry.used
        configureLabels(entry.workLabels)
        applyViewModeLayout(viewMode, hasSourceCompare: entry.hasSourceCompare)
        contentView.backgroundColor = isUsedCard ? AppColors.cardUsedBg : AppColors.secondaryBackground
        // 对比缩略图自身负责层次和留白，外层不再加浅色矩形框。
        contentView.layer.borderWidth = viewMode == .compare ? 0 : 1
        refreshDynamicBorders()

        name.text = isUsedCard ? "📌 [\(entry.destination)] \(entry.title)" : "[\(entry.destination)] \(entry.title)"
        // 日期后缀：与 Android `extractTimestampBadge` 同源同格式（MM-dd HH:mm），
        // 取作品 id/title 的 `yyyyMMdd_HHmmss` 前缀；取不到就省略（不显示占位）。
        let onlineDate = WorkCell.cardDateSuffix(entry.id, entry.title)
        let onlineDatePart = onlineDate.isEmpty ? "" : " · " + onlineDate

        // Source and production date are shown from the explicit label projection only.
        var onlineDetail = entry.imageCountText
        if usedCount > 0 {
            onlineDetail += " · 已使用 \(usedCount) 次"
        }

        if viewMode == .compare {
            if !entry.videoFilename.isEmpty {
                onlineDetail += " · 视频 · \(entry.images.count) 张封面"
            } else if entry.maxSimilarity > 0 {
                let pct = Int(round(entry.maxSimilarity * 100))
                let simBadge = entry.similarityTag.isEmpty ? "原图相似度 \(pct)%" : "\(entry.similarityTag)(\(pct)%)"
                onlineDetail += " · \(simBadge.replacingOccurrences(of: "🛡️", with: "").replacingOccurrences(of: "🆚", with: "").trimmingCharacters(in: .whitespaces))"
            } else if entry.hasSourceCompare {
                onlineDetail += " · 点击卡片同框对比"
            } else {
                onlineDetail += " · 纯AI直出作品"
            }
        }

        // DSH-093 & DSH-142：分发去向精简展示，彻底防止文字超长挤压按钮
        if !entry.dispatchedTo.isEmpty {
            let compactRec = WorkCell.formatCompactDispatchedRecords(entry.dispatchedTo)
            if !compactRec.isEmpty {
                onlineDetail += "\n记录：" + compactRec
            }
        }
        // DSH-093 C11：垃圾备注。称呼统一叫「垃圾备注：」
        if entry.garbage {
            onlineDetail += " · 🗑️ 垃圾样本\n垃圾备注：" + (entry.garbageRemark.isEmpty ? "（未填写）" : entry.garbageRemark)
        }
        detail.text = onlineDetail
        detail.textColor = usedCount > 0
            ? AppColors.onlineBlueText
            : AppColors.secondaryText

        if viewMode == .compare {
            renderOnlineComparePreviews(entry)
        } else {
            // DSH-102：传 workId 给 renderOnlinePreviews → 缩略图取图用 id+file 双键
            renderOnlinePreviews(entry.images, workId: entry.id, thumbSide: viewMode == .list ? 44 : 84)
        }
        configureOnlineButtons(entry)
    }

    /// DSH-142: 精简分发记录展示，避免冗长文字挤压底部按钮
    static func formatCompactDispatchedRecords(_ records: [String]) -> String {
        guard !records.isEmpty else { return "" }
        var compactList: [String] = []
        for r in records {
            let trimmed = r.trimmingCharacters(in: .whitespacesAndNewlines)
            if trimmed.isEmpty { continue }
            var dev = trimmed
            if let parenIdx = dev.range(of: "(") {
                dev = String(dev[..<parenIdx.lowerBound]).trimmingCharacters(in: .whitespaces)
            }
            if dev.count > 10 {
                dev = String(dev.prefix(10))
            }
            let ver = PlatformCopyParser.extractVersionFromRecord(trimmed)
            var timeStr = ""
            if let atIdx = trimmed.range(of: "@") {
                let afterAt = String(trimmed[atIdx.upperBound...]).trimmingCharacters(in: .whitespaces)
                let parts = afterAt.components(separatedBy: " ")
                if parts.count >= 2 {
                    let hm = parts[1].prefix(5)
                    timeStr = String(hm)
                }
            }
            var item = dev
            if !ver.isEmpty {
                item += "·" + ver
            }
            if !timeStr.isEmpty {
                item += " " + timeStr
            }
            if !compactList.contains(item) {
                compactList.append(item)
            }
        }
        if compactList.isEmpty { return "" }
        if compactList.count <= 2 {
            return compactList.joined(separator: " | ")
        }
        return compactList.prefix(2).joined(separator: " | ") + " 等\(compactList.count)条"
    }

    private func renderOnlinePreviews(_ paths: [String], workId: String, thumbSide: CGFloat = 84) {
        for v in previewStack.arrangedSubviews where !(v is ThumbnailButton) {
            previewStack.removeArrangedSubview(v)
            v.removeFromSuperview()
        }
        let currentViews = previewStack.arrangedSubviews.compactMap { $0 as? ThumbnailButton }
        if currentViews.count > paths.count {
            for v in currentViews[paths.count...] {
                previewStack.removeArrangedSubview(v)
                v.removeFromSuperview()
            }
        }
        for (index, path) in paths.enumerated() {
            let button: ThumbnailButton
            if index < currentViews.count {
                button = currentViews[index]
            } else {
                button = ThumbnailButton(type: .custom)
                button.addTarget(self, action: #selector(onlineThumbnailTapped(_:)), for: .touchUpInside)
                previewStack.addArrangedSubview(button)
            }
            if thumbSide <= 44 {
                button.setDimensions(width: 44, height: 44)
            } else {
                button.setDimensions(width: 84, height: 112)
            }
            button.tag = index
            // DSH-102：loadOnline 传入 workId，让 loadImage 走 ?id+?file 双键
            // 封面（第 1 张）立刻秒级上屏，后续图片错峰微延迟加载，杜绝打满 URLSession
            if index == 0 {
                button.loadOnline(path: path, workId: workId)
            } else {
                DispatchQueue.main.asyncAfter(deadline: .now() + Double(index) * 0.04) { [weak button] in
                    button?.loadOnline(path: path, workId: workId)
                }
            }
        }
    }

    private func renderOnlineComparePreviews(_ entry: OnlineWorkEntry) {
        currentIsVideoCard = !entry.videoFilename.isEmpty
        if currentIsVideoCard {
            for v in previewStack.arrangedSubviews where !(v is VideoCoverThumbView) {
                previewStack.removeArrangedSubview(v)
                v.removeFromSuperview()
            }
            let currentViews = previewStack.arrangedSubviews.compactMap { $0 as? VideoCoverThumbView }
            let paths = entry.images
            if currentViews.count > paths.count {
                for v in currentViews[paths.count...] {
                    previewStack.removeArrangedSubview(v)
                    v.removeFromSuperview()
                }
            }
            for (index, outputPath) in paths.enumerated() {
                let covView: VideoCoverThumbView
                if index < currentViews.count {
                    covView = currentViews[index]
                } else {
                    covView = VideoCoverThumbView()
                    covView.addTarget(self, action: #selector(onlineVideoCoverTapped(_:)), for: .touchUpInside)
                    previewStack.addArrangedSubview(covView)
                }
                covView.tag = index
                covView.configure(pageIndex: index, totalCount: paths.count, workId: entry.id, outputPath: outputPath)
            }
            return
        }
        for v in previewStack.arrangedSubviews where !(v is ComparePairThumbView) {
            previewStack.removeArrangedSubview(v)
            v.removeFromSuperview()
        }
        let currentViews = previewStack.arrangedSubviews.compactMap { $0 as? ComparePairThumbView }
        let paths = entry.images
        if currentViews.count > paths.count {
            for v in currentViews[paths.count...] {
                previewStack.removeArrangedSubview(v)
                v.removeFromSuperview()
            }
        }
        for (index, outputPath) in paths.enumerated() {
            let pairView: ComparePairThumbView
            if index < currentViews.count {
                pairView = currentViews[index]
            } else {
                pairView = ComparePairThumbView()
                pairView.addTarget(self, action: #selector(onlineComparePairTapped(_:)), for: .touchUpInside)
                previewStack.addArrangedSubview(pairView)
            }
            pairView.tag = index
            let sourcePath = index < entry.sourceImages.count ? entry.sourceImages[index] : ""
            pairView.configure(pageIndex: index, workId: entry.id, sourcePath: sourcePath, outputPath: outputPath)
        }
    }

    @objc private func onlineVideoCoverTapped(_ sender: VideoCoverThumbView) {
        onOnlinePreview?(sender.tag, sender.coverImage)
    }

    @objc private func cardHeaderTapped() {
        if isOnlineCard {
            if currentViewMode == .compare && !currentIsVideoCard {
                onOnlineComparePreview?(0)
            } else {
                onOnlinePreview?(0, firstThumbnailImage)
            }
        } else {
            onPreview?(0)
        }
    }

    @objc private func onlineThumbnailTapped(_ sender: ThumbnailButton) {
        if sender.retryOnlineLoadIfNeeded() { return }
        onOnlinePreview?(sender.tag, sender.imageViewWidget.image)
    }

    @objc private func onlineComparePairTapped(_ sender: ComparePairThumbView) {
        onOnlineComparePreview?(sender.tag)
    }

    private func configureOnlineButtons(_ entry: OnlineWorkEntry) {
        let platforms = PlatformCopyParser.parseAvailablePlatforms(entry.copyText)
        let copyMissing = PlatformCopyParser.isCopySubstanceMissing(entry.copyText)
        // DSH-137 & DSH-142: 多来源持久化与模糊别名精准打勾 ✓ 判定
        let localDispatched = LocalDispatchedStore.get(workId: entry.id)
        let isDispatched: (Int) -> Bool = { idx in
            guard idx >= 0 && idx < platforms.count else { return false }
            let item = platforms[idx]
            return PlatformCopyParser.isPlatformOrVersionDispatched(
                buttonLabel: item.buttonLabel,
                platformCode: item.platform.code,
                localDispatched: localDispatched,
                dispatchedVersions: entry.dispatchedVersions,
                dispatchedTo: entry.dispatchedTo
            )
        }
        rebuildPlatformButtons(copyMissing ? [] : platforms, isOptimistic: isDispatched,
                               action: #selector(platformButtonTapped(_:)))
        if copyMissing { platformRow.addArrangedSubview(makeCopyMissingButton()) }
        rebuildActionRow()
        // DSH-108：用户口径「按钮应该换成 重置、复制、删除 这 3 个」+「三按钮都放底部」
        actionRow.addArrangedSubview(resetButton)
        actionRow.addArrangedSubview(copyPathButton)
        actionRow.addArrangedSubview(deleteButton)

        resetButton.removeTarget(nil, action: nil, for: .allEvents)
        deleteButton.removeTarget(nil, action: nil, for: .allEvents)
        copyPathButton.removeTarget(nil, action: nil, for: .allEvents)

        resetButton.addTarget(self, action: #selector(onlineResetTapped), for: .touchUpInside)
        copyPathButton.addTarget(self, action: #selector(onlineCopyPathTapped), for: .touchUpInside)
        deleteButton.addTarget(self, action: #selector(onlineDeleteTapped), for: .touchUpInside)
        copyPathLongPressGesture.isEnabled = true
    }

    /// 空壳作品占位按钮：文案与 Android `onlineWorkCard` 的不可点击占位**逐字一致**，
    /// 保证两端「有按钮 / 没按钮」的观感也一致。
    private func makeCopyMissingButton() -> UIButton {
        let missing = UIButton(type: .system)
        missing.setTitle(WorkCell.copyMissingTitle, for: .normal)
        missing.titleLabel?.font = .systemFont(ofSize: 13, weight: .semibold)
        missing.setTitleColor(.systemRed, for: .normal)
        missing.isEnabled = false
        missing.alpha = 0.55
        missing.backgroundColor = AppColors.secondaryBackground
        missing.layer.cornerRadius = 8
        missing.contentEdgeInsets = UIEdgeInsets(top: 5, left: 15, bottom: 5, right: 15)
        missing.accessibilityLabel = "该在线作品文案缺失，已禁止分发"
        return missing
    }

    /// 按解析结果**动态**创建平台按钮，数量不限（V4.5 多版本文案为 11 个）。
    private func rebuildPlatformButtons(_ platforms: [AvailableCopyPlatform],
                                        isOptimistic: (Int) -> Bool,
                                        action: Selector) {
        platformRow.arrangedSubviews.forEach {
            platformRow.removeArrangedSubview($0)
            $0.removeFromSuperview()
        }
        platformItems = platforms
        for (index, item) in platforms.enumerated() {
            let button = UIButton(type: .system)
            let isDispatched = isOptimistic(index)
            button.setTitle(Self.platformTitle(item, used: isDispatched), for: .normal)
            button.titleLabel?.font = Self.platformFont(used: isDispatched)
            button.layer.cornerRadius = 10
            let inset = Self.platformButtonPadding / 2
            button.contentEdgeInsets = UIEdgeInsets(top: 5, left: inset, bottom: 5, right: inset)
            button.tag = index
            let label = PlatformCopyParser.albumLabel(item.buttonLabel)
            button.accessibilityLabel = label
            button.accessibilityValue = isDispatched ? "已使用" : nil
            let isXHS = label.hasPrefix("小红书") || [.xhs, .xhs2, .xhs3].contains(item.platform)
            button.backgroundColor = isXHS ? AppColors.albumCopyRedBackground : AppColors.actionGrayBg
            button.setTitleColor(isXHS ? AppColors.albumCopyRedText : AppColors.text, for: .normal)
            button.addTarget(self, action: action, for: .touchUpInside)
            // DSH-091 C1：长按 = 预览文案（零副作用），与 Android 对齐。
            let lp = UILongPressGestureRecognizer(target: self,
                                                  action: #selector(platformLongPress(_:)))
            lp.name = WorkCell.platformLongPressName
            lp.minimumPressDuration = 0.35
            lp.cancelsTouchesInView = true
            button.addGestureRecognizer(lp)
            platformRow.addArrangedSubview(button)
        }
    }

    /// DSH-091 C1：长按平台按钮 → 把「这一条」交给外层预览。
    /// 用 `button.tag` 定位，MULTI 下 11 个版本里有多个同名 platform，不能按名字回查。
    @objc private func platformLongPress(_ gesture: UILongPressGestureRecognizer) {
        guard gesture.state == .began, let button = gesture.view as? UIButton else { return }
        let index = button.tag
        guard index >= 0, index < platformItems.count else { return }
        onCopyPreview?(platformItems[index])
    }

    private func rebuildActionRow() {
        actionRow.arrangedSubviews.forEach {
            actionRow.removeArrangedSubview($0)
            $0.removeFromSuperview()
        }
    }

    /// 平台按钮统一入口：下标定位到「被点的那一条」，本地/在线由 `isOnlineCard` 分流。
    @objc private func platformButtonTapped(_ sender: UIButton) {
        guard sender.tag >= 0, sender.tag < platformItems.count else { return }
        let item = platformItems[sender.tag]
        if isOnlineCard {
            onOnlineShare?(item)
        } else {
            onShare?(item)
        }
    }

    @objc private func onlineResetTapped() { onOnlineReset?() }
    @objc private func onlineDeleteTapped() { onOnlineDelete?() }
    @objc private func onlineCopyPathTapped() { onOnlineCopyPath?() }
    @objc private func copyPathLongPressed(_ gesture: UILongPressGestureRecognizer) {
        guard gesture.state == .began else { return }
        UIImpactFeedbackGenerator(style: .medium).impactOccurred()
        onOnlineOpenFolder?()
    }

    func configure(_ work: WorkItem, viewMode: LibraryViewController.GalleryViewMode = .grid) {
        isOnlineCard = false
        isUsedCard = false
        configureLabels(work.workLabels)
        applyViewModeLayout(viewMode)
        contentView.backgroundColor = AppColors.secondaryBackground
        contentView.layer.borderWidth = 1
        refreshDynamicBorders()

        name.text = work.name
        // DSH-093 C9：计数口径对齐 Android —— 用「小红书 + 抖音」之和，不是 shareCount。
        // 因为下面一行明细就是这两个数，总数必须等于明细之和；用 shareCount 会出现
        // 「已使用 3 次 / ✓ 小红书 1 · 抖音 1」这种自相矛盾的显示。
        let localUsed = work.xhsShareCount + work.douyinShareCount
        var localDetail = "📱 手机本地 · \(work.imageURLs.count) 图 · "
            + (localUsed > 0 ? "已使用 \(localUsed) 次" : "未使用")
        let localDate = WorkCell.cardDateSuffix(work.name, work.name)
        if !localDate.isEmpty { localDetail += " · " + localDate }
        // DSH-091 C4：与 Android 对齐 —— 本地作品已使用时追加各平台次数明细。
        if localUsed > 0 {
            localDetail += "\n✓ 小红书 \(work.xhsShareCount) · 抖音 \(work.douyinShareCount)"
            // DSH-093 C12：自动清理倒计时，文案与 Android `deleteCountdown` 逐字一致。
            let countdown = WorkCell.deleteCountdownText(deleteScheduledAtMs: work.deleteScheduledAtMs)
            if !countdown.isEmpty { localDetail += "\n" + countdown }
        }
        detail.text = localDetail
        detail.textColor = AppColors.secondaryText

        renderPreviews(work.imageURLs, thumbSide: viewMode == .list ? 44 : 84)
        configureButtons(work)
    }

    private func renderPreviews(_ urls: [URL], thumbSide: CGFloat = 84) {
        for v in previewStack.arrangedSubviews where !(v is ThumbnailButton) {
            previewStack.removeArrangedSubview(v)
            v.removeFromSuperview()
        }
        let currentViews = previewStack.arrangedSubviews.compactMap { $0 as? ThumbnailButton }
        if currentViews.count > urls.count {
            for v in currentViews[urls.count...] {
                previewStack.removeArrangedSubview(v)
                v.removeFromSuperview()
            }
        }

        for (index, url) in urls.enumerated() {
            let button: ThumbnailButton
            if index < currentViews.count {
                button = currentViews[index]
            } else {
                button = ThumbnailButton(type: .custom)
                button.addTarget(self, action: #selector(thumbnailTapped(_:)), for: .touchUpInside)
                previewStack.addArrangedSubview(button)
            }
            if thumbSide <= 44 {
                button.setDimensions(width: 44, height: 44)
            } else {
                button.setDimensions(width: 84, height: 112)
            }
            button.tag = index
            button.load(url: url)
        }
    }

    @objc private func thumbnailTapped(_ sender: ThumbnailButton) {
        onPreview?(sender.tag)
    }

    private func configureLabels(_ labels: AlbumWorkLabels) {
        let core = labels.core
        let summary = core.isEmpty ? "未分类" : core.prefix(4).joined(separator: " · ")
        workLabelsButton.setTitle("  " + summary, for: .normal)
        workLabelsButton.accessibilityLabel = "查看作品标签，" + summary
        moreTagsLabel.text = core.count > 4 ? "+\(core.count - 4)" : nil
        moreTagsLabel.isHidden = core.count <= 4
    }

    @objc private func labelsTapped() { onLabels?() }

    private func configureButtons(_ work: WorkItem) {
        let platforms = CopyParserCache.platforms(for: work.textURL)
        let count = platforms.count
        // 沿用旧版「已分享过就置灰」的语义，按按钮下标映射：
        // 只有 1 个按钮时看整体分享次数；2 个按钮时第 2 个看小红书是否已发；
        // 3 个及以上时第 3 个看抖音次数；新增的版本按钮不做置灰。
        rebuildPlatformButtons(platforms, isOptimistic: { index in
            Self.localCopyUsed(platforms[index], at: index, count: count, work: work)
        }, action: #selector(platformButtonTapped(_:)))

        rebuildActionRow()
        // DSH-108：底部三按钮顺序统一 = 重置 → 复制 → 删除（与 Android 对齐，用户口径）
        actionRow.addArrangedSubview(resetButton)
        actionRow.addArrangedSubview(copyPathButton)
        actionRow.addArrangedSubview(deleteButton)

        resetButton.removeTarget(nil, action: nil, for: .allEvents)
        deleteButton.removeTarget(nil, action: nil, for: .allEvents)
        copyPathButton.removeTarget(nil, action: nil, for: .allEvents)

        resetButton.addTarget(self, action: #selector(resetTapped), for: .touchUpInside)
        copyPathButton.addTarget(self, action: #selector(copyPathTapped), for: .touchUpInside)
        deleteButton.addTarget(self, action: #selector(deleteTapped), for: .touchUpInside)
        copyPathLongPressGesture.isEnabled = false
    }

    private func configureResetButton() { resetButton.apply(.reset, title: "重置状态") }
    private func configureCopyPathButton() { copyPathButton.apply(.copy, title: "复制路径") }
    private func configureDeleteButton() { deleteButton.apply(.trash, title: "删除") }
    @objc private func resetTapped() { onReset?() }
    @objc private func deleteTapped() { onDelete?() }
    @objc private func copyPathTapped() { onCopyPath?() }
}

final class OnlineImagePreviewController: UIViewController, UIScrollViewDelegate, UIGestureRecognizerDelegate {
    private var entry: OnlineWorkEntry
    private let customImages: [String]?
    private let isSourceMode: Bool
    private var isVideoCoverMode: Bool { !isSourceMode && !entry.videoFilename.isEmpty }
    private var videoPlayButton: UIButton?
    private var videoEmbedToggleButton: UIButton?
    private var activeImages: [String] { customImages ?? entry.images }
    private var currentIndex: Int
    private var initialImage: UIImage?
    private let scrollView = UIScrollView()
    private let imageView = UIImageView()
    private var chrome: UnifiedPreviewChrome!
    private var userToggledLive = false
    private var swipeLeftRecognizer: UISwipeGestureRecognizer?
    private var swipeRightRecognizer: UISwipeGestureRecognizer?
    private var dismissPanGesture: UIPanGestureRecognizer?

    /// DSH-141: 删除单图后的外部联动回调 (workId, remainingImages)
    var onImageDeleted: ((String, [String]) -> Void)?
    /// T16: 确认替换单页图片后的外部联动回调 (workId, updatedImages)
    var onImageReplaced: ((String, [String]) -> Void)?

    // 请求竞态防乱序标识
    private var currentRequestId = UUID().uuidString
    // 静默预加载防乱序与生命周期标识
    private var adjacentThumbnailRequests: [ImageLoadRequest] = []

    init(entry: OnlineWorkEntry, initialIndex: Int, initialImage: UIImage? = nil,
         customImages: [String]? = nil, isSourceMode: Bool = false) {
        self.entry = entry
        self.customImages = customImages
        self.isSourceMode = isSourceMode
        let listCount = (customImages ?? entry.images).count
        self.currentIndex = max(0, min(initialIndex, max(0, listCount - 1)))
        self.initialImage = initialImage
        super.init(nibName: nil, bundle: nil)
    }

    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    override var preferredStatusBarStyle: UIStatusBarStyle { .lightContent }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = .black
        setupScrollView()
        setupUI()
        setupGestures()

        // 【0ms 极速秒开】：优先展示传入的卡片封面或快速缓存图片，杜绝黑屏等待
        if let initImg = initialImage {
            self.imageView.image = initImg
        }
        loadCurrent(isInitial: true)
    }

    private func setupScrollView() {
        scrollView.frame = view.bounds
        scrollView.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        scrollView.delegate = self
        scrollView.maximumZoomScale = 3.5
        scrollView.minimumZoomScale = 1.0
        scrollView.showsHorizontalScrollIndicator = false
        scrollView.showsVerticalScrollIndicator = false
        view.addSubview(scrollView)

        imageView.frame = scrollView.bounds
        imageView.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        imageView.contentMode = .scaleAspectFit
        imageView.clipsToBounds = true
        scrollView.addSubview(imageView)
    }

    private func setupUI() {
        chrome = UnifiedPreviewChrome(hostView: view, isSourceMode: isSourceMode)
        chrome.onPrev = { [weak self] in self?.prevImage() }
        chrome.onNext = { [weak self] in self?.nextImage() }
        chrome.onClose = { [weak self] in self?.close() }
        chrome.onAiEdit = { [weak self] in self?.aiEditTapped() }
        chrome.onDelete = { [weak self] in self?.trashBtnTapped() }
        chrome.onRetryLoad = { [weak self] in self?.retryLoadOriginal() }
        chrome.onLiveToggled = { [weak self] _ in self?.userToggledLive = true }
        chrome.onLiveFrame = { [weak self] zoom, ox, oy in
            guard let self = self, self.scrollView.zoomScale <= 1.03 else { return }
            let tx = (0.5 - ox) * self.view.bounds.width * max(0, zoom - 1.0)
            let ty = (0.5 - oy) * self.view.bounds.height * max(0, zoom - 1.0)
            self.imageView.transform = CGAffineTransform(translationX: tx, y: ty).scaledBy(x: zoom, y: zoom)
        }
        chrome.onLiveStop = { [weak self] in
            self?.imageView.transform = .identity
        }
        chrome.onSave = { [weak self] liveOn in
            guard let self = self else { return }
            let imagesList = self.activeImages
            guard self.currentIndex >= 0, self.currentIndex < imagesList.count else { return }
            let path = imagesList[self.currentIndex]
            self.showToast(liveOn ? "正在准备原图并保存实况…" : "正在保存原图到相册…")
            OnlineGalleryClient.shared.downloadSingleOriginalFile(workId: self.entry.id, imagePath: path) { [weak self] result in
                guard let self = self else { return }
                switch result {
                case .success(let fileURL):
                    UnifiedPreviewChrome.saveFileToSystemAlbum(fileURL: fileURL, asLive: liveOn) { ok, err in
                        if ok {
                            self.showToast(liveOn ? "✅ 已保存实况图到系统相册" : "✅ 已保存到系统相册")
                        } else {
                            self.showToast("存图失败：\(err ?? "请重试")")
                        }
                    }
                case .failure(let err):
                    self.showToast("原图下载失败：\(err.localizedDescription)")
                }
            }
        }
        chrome.onShare = { [weak self] liveOn in
            guard let self = self else { return }
            let imagesList = self.activeImages
            guard self.currentIndex >= 0, self.currentIndex < imagesList.count else { return }
            let path = imagesList[self.currentIndex]
            if self.isVideoCoverMode {
                let embedCover = VideoSharePreferences.embedCoverOnFirstFrame
                if embedCover {
                    self.playOrShareVideo(coverFilename: path, shareSource: self.chrome.shareBtn)
                } else {
                    OnlineGalleryClient.shared.downloadSingleOriginalFile(workId: self.entry.id, imagePath: path) { res in
                        if case .success(let fileURL) = res {
                            UnifiedPreviewChrome.saveFileToSystemAlbum(fileURL: fileURL, asLive: false) { _, _ in }
                        }
                    }
                    self.playOrShareVideo(coverFilename: nil, shareSource: self.chrome.shareBtn)
                }
                return
            }
            self.showToast(liveOn ? "正在准备实况分享…" : "正在准备高清原图分享…")
            OnlineGalleryClient.shared.downloadSingleOriginalFile(workId: self.entry.id, imagePath: path) { [weak self] result in
                guard let self = self else { return }
                switch result {
                case .success(let fileURL):
                    UnifiedPreviewChrome.shareFile(from: self, sourceView: self.chrome.shareBtn, fileURL: fileURL, asLive: liveOn)
                case .failure(let err):
                    self.showToast("原图下载失败：\(err.localizedDescription)")
                }
            }
        }

        if isVideoCoverMode {
            chrome.setLiveControlsVisible(false)
            chrome.setShareTitle("分享视频")

            let playBtn = UIButton(type: .system)
            playBtn.setTitle("▶ 播放视频", for: .normal)
            playBtn.setTitleColor(.white, for: .normal)
            playBtn.titleLabel?.font = .systemFont(ofSize: 15, weight: .bold)
            playBtn.backgroundColor = UIColor(red: 16/255, green: 20/255, blue: 24/255, alpha: 0.78)
            playBtn.layer.cornerRadius = 22
            playBtn.layer.borderWidth = 1
            playBtn.layer.borderColor = UIColor.white.withAlphaComponent(0.45).cgColor
            playBtn.contentEdgeInsets = UIEdgeInsets(top: 0, left: 22, bottom: 0, right: 22)
            playBtn.accessibilityLabel = "播放视频"
            playBtn.accessibilityIdentifier = "video-play-button"
            playBtn.translatesAutoresizingMaskIntoConstraints = false
            playBtn.addTarget(self, action: #selector(playVideoTapped), for: .touchUpInside)
            view.addSubview(playBtn)
            self.videoPlayButton = playBtn

            let toggleBtn = UIButton(type: .system)
            toggleBtn.titleLabel?.font = .systemFont(ofSize: 12, weight: .semibold)
            toggleBtn.layer.cornerRadius = 16
            toggleBtn.layer.borderWidth = 1
            toggleBtn.contentEdgeInsets = UIEdgeInsets(top: 0, left: 14, bottom: 0, right: 14)
            toggleBtn.accessibilityIdentifier = "video-embed-cover-toggle"
            toggleBtn.translatesAutoresizingMaskIntoConstraints = false
            toggleBtn.addTarget(self, action: #selector(toggleEmbedCoverTapped), for: .touchUpInside)
            view.addSubview(toggleBtn)
            self.videoEmbedToggleButton = toggleBtn
            syncEmbedCoverToggleStyle()

            NSLayoutConstraint.activate([
                playBtn.centerXAnchor.constraint(equalTo: view.centerXAnchor),
                playBtn.centerYAnchor.constraint(equalTo: view.centerYAnchor),
                playBtn.heightAnchor.constraint(equalToConstant: 44),

                toggleBtn.centerXAnchor.constraint(equalTo: view.centerXAnchor),
                toggleBtn.bottomAnchor.constraint(equalTo: chrome.shareBtn.topAnchor, constant: -12),
                toggleBtn.heightAnchor.constraint(equalToConstant: 32)
            ])
        }
    }

    private func syncEmbedCoverToggleStyle() {
        guard let btn = videoEmbedToggleButton else { return }
        let on = VideoSharePreferences.embedCoverOnFirstFrame
        btn.setTitle(on ? "✓ 分享时封面叠进第1帧" : "○ 分享时存封面到相册 + 发原视频", for: .normal)
        btn.setTitleColor(on ? UIColor(red: 167/255, green: 243/255, blue: 208/255, alpha: 1.0)
                             : UIColor(red: 226/255, green: 232/255, blue: 240/255, alpha: 1.0), for: .normal)
        btn.backgroundColor = on
            ? UIColor(red: 6/255, green: 95/255, blue: 70/255, alpha: 0.80)
            : UIColor(red: 30/255, green: 34/255, blue: 40/255, alpha: 0.72)
        btn.layer.borderColor = (on
            ? UIColor(red: 52/255, green: 211/255, blue: 153/255, alpha: 0.6)
            : UIColor.white.withAlphaComponent(0.35)).cgColor
    }

    @objc private func toggleEmbedCoverTapped() {
        let next = !VideoSharePreferences.embedCoverOnFirstFrame
        VideoSharePreferences.embedCoverOnFirstFrame = next
        syncEmbedCoverToggleStyle()
        showToast(next ? "已开启：分享时将当前封面叠进第1帧" : "已切换：分享时自动存封面到相册 + 发原视频")
    }

    @objc private func playVideoTapped() {
        playOrShareVideo(coverFilename: nil, shareSource: nil)
    }

    private func playOrShareVideo(coverFilename: String?, shareSource: UIView?) {
        let hasCover = OnlineGalleryClient.normalizeCoverFilename(coverFilename) != nil
        showToast((shareSource != nil && hasCover) ? "正在合成封面并从电脑加载视频…" : "正在从电脑加载视频…")
        OnlineGalleryClient.shared.downloadWorkVideo(entry: entry, coverFilename: coverFilename) { [weak self] result in
            guard let self = self else { return }
            switch result {
            case .success(let url):
                if let source = shareSource {
                    let activity = UIActivityViewController(activityItems: [url], applicationActivities: nil)
                    activity.popoverPresentationController?.sourceView = source.window == nil ? self.view : source
                    activity.completionWithItemsHandler = { _, _, _, _ in
                        try? FileManager.default.removeItem(at: url.deletingLastPathComponent())
                    }
                    self.present(activity, animated: true)
                } else {
                    let player = AVPlayerViewController()
                    player.player = AVPlayer(url: url)
                    self.present(player, animated: true) { player.player?.play() }
                }
            case .failure(let error):
                self.showToast("读取视频失败：\(error.localizedDescription)")
            }
        }
    }

    private func setupGestures() {
        let swipeLeft = UISwipeGestureRecognizer(target: self, action: #selector(nextImage))
        swipeLeft.direction = .left
        swipeLeft.delegate = self
        view.addGestureRecognizer(swipeLeft)
        self.swipeLeftRecognizer = swipeLeft

        let swipeRight = UISwipeGestureRecognizer(target: self, action: #selector(prevImage))
        swipeRight.direction = .right
        swipeRight.delegate = self
        view.addGestureRecognizer(swipeRight)
        self.swipeRightRecognizer = swipeRight

        let dismissPan = UIPanGestureRecognizer(target: self, action: #selector(handleDismissPan(_:)))
        dismissPan.delegate = self
        view.addGestureRecognizer(dismissPan)
        self.dismissPanGesture = dismissPan

        // 1.0x 未放大状态下让 scrollView.panGestureRecognizer 等待左右切换/下滑关闭手势失败再接管 (T14)
        scrollView.panGestureRecognizer.require(toFail: swipeLeft)
        scrollView.panGestureRecognizer.require(toFail: swipeRight)
        scrollView.panGestureRecognizer.require(toFail: dismissPan)

        // 双击放大/还原
        let doubleTap = UITapGestureRecognizer(target: self, action: #selector(handleDoubleTap(_:)))
        doubleTap.numberOfTapsRequired = 2
        view.addGestureRecognizer(doubleTap)
    }

    func gestureRecognizerShouldBegin(_ gestureRecognizer: UIGestureRecognizer) -> Bool {
        if gestureRecognizer === swipeLeftRecognizer || gestureRecognizer === swipeRightRecognizer {
            return scrollView.zoomScale <= 1.05
        }
        if gestureRecognizer === dismissPanGesture {
            guard scrollView.zoomScale <= 1.05, let pan = dismissPanGesture else { return false }
            let vel = pan.velocity(in: view)
            return vel.y > abs(vel.x) * 1.25 && vel.y > 0
        }
        return true
    }

    @objc private func handleDismissPan(_ gesture: UIPanGestureRecognizer) {
        let trans = gesture.translation(in: view)
        let vel = gesture.velocity(in: view)
        switch gesture.state {
        case .changed:
            let dy = max(0, trans.y)
            scrollView.transform = CGAffineTransform(translationX: 0, y: dy)
            view.backgroundColor = UIColor.black.withAlphaComponent(max(0.25, 1.0 - dy / 340.0))
        case .ended, .cancelled:
            if trans.y > 100 || vel.y > 600 {
                close()
            } else {
                UIView.animate(withDuration: 0.2) {
                    self.scrollView.transform = .identity
                    self.view.backgroundColor = .black
                }
            }
        default:
            break
        }
    }

    func scrollViewDidZoom(_ scrollView: UIScrollView) {
        if scrollView.zoomScale > 1.02 {
            imageView.transform = .identity
        }
    }

    @objc private func handleDoubleTap(_ gesture: UITapGestureRecognizer) {
        if scrollView.zoomScale > 1.0 {
            scrollView.setZoomScale(1.0, animated: true)
        } else {
            let point = gesture.location(in: imageView)
            let zoomRect = zoomRectForScale(scale: 2.5, center: point)
            scrollView.zoom(to: zoomRect, animated: true)
        }
    }

    private func zoomRectForScale(scale: CGFloat, center: CGPoint) -> CGRect {
        var zoomRect = CGRect.zero
        zoomRect.size.height = imageView.frame.size.height / scale
        zoomRect.size.width  = imageView.frame.size.width  / scale
        zoomRect.origin.x    = center.x - (zoomRect.size.width  / 2.0)
        zoomRect.origin.y    = center.y - (zoomRect.size.height / 2.0)
        return zoomRect
    }

    @objc private func close() {
        chrome?.stopLive()
        adjacentThumbnailRequests.forEach { $0.cancel() }
        dismiss(animated: true)
    }

    override func viewWillDisappear(_ animated: Bool) {
        super.viewWillDisappear(animated)
        chrome?.stopLive()
        adjacentThumbnailRequests.forEach { $0.cancel() }
    }

    deinit {
        chrome?.stopLive()
        adjacentThumbnailRequests.forEach { $0.cancel() }
    }

    @objc private func nextImage() {
        if currentIndex < activeImages.count - 1 {
            currentIndex += 1
            loadCurrent()
        }
    }

    @objc private func prevImage() {
        if currentIndex > 0 {
            currentIndex -= 1
            loadCurrent()
        }
    }

    @objc private func retryLoadOriginal() {
        loadCurrent(forceReloadOriginal: true)
    }

    // MARK: - T16 Level-1: 唤起二级 AI 改图底部面板
    @objc private func aiEditTapped() {
        guard !isSourceMode else { return }
        let imagesList = activeImages
        guard currentIndex >= 0, currentIndex < imagesList.count else { return }
        let pageOneBased = currentIndex + 1
        let activeToken = imagesList[currentIndex]
        let sheet = OnlineAiEditSheetController(
            workId: entry.id,
            workTitle: entry.title,
            pageIndex: pageOneBased,
            activeImageToken: activeToken,
            previewImage: imageView.image
        )
        sheet.modalPresentationStyle = .overFullScreen
        sheet.modalTransitionStyle = .crossDissolve
        sheet.onImageReplaced = { [weak self] newToken in
            guard let self = self, !newToken.isEmpty else { return }
            let idx = pageOneBased - 1
            guard idx >= 0, idx < self.entry.images.count else { return }
            var newImages = self.entry.images
            newImages[idx] = newToken
            self.entry = OnlineWorkEntry(
                id: self.entry.id,
                title: self.entry.title,
                destination: self.entry.destination,
                stage: self.entry.stage,
                useCount: self.entry.useCount,
                maxUses: self.entry.maxUses,
                used: self.entry.used,
                remainingUses: self.entry.remainingUses,
                statusLabel: self.entry.statusLabel,
                images: newImages,
                imageCount: newImages.count,
                copyText: self.entry.copyText,
                hasCopyText: self.entry.hasCopyText,
                dispatchedTo: self.entry.dispatchedTo,
                updatedAt: self.entry.updatedAt,
                garbage: self.entry.garbage,
                garbageRemark: self.entry.garbageRemark,
                path: self.entry.path,
                firstSharedAtMs: self.entry.firstSharedAtMs,
                expireAtMs: self.entry.expireAtMs,
                lastUsedAtMs: self.entry.lastUsedAtMs,
                originDevice: self.entry.originDevice,
                dispatchedVersions: self.entry.dispatchedVersions,
                season: self.entry.season,
                flowType: self.entry.flowType,
                tags: self.entry.tags, workLabels: self.entry.workLabels,
                sourceImages: self.entry.sourceImages,
                sourceNames: self.entry.sourceNames,
                hasSourceCompare: self.entry.hasSourceCompare,
                maxSimilarity: self.entry.maxSimilarity,
                similarityTag: self.entry.similarityTag,
                videoFilename: self.entry.videoFilename,
                livePhotos: self.entry.livePhotos
            )
            self.imageView.image = nil
            self.loadCurrent(forceReloadOriginal: true, isInitial: false)
            self.onImageReplaced?(self.entry.id, newImages)
        }
        present(sheet, animated: true)
    }

    // MARK: - DSH-141: 删除单张图片
    @objc private func trashBtnTapped() {
        if isSourceMode { return }
        if entry.images.count <= 1 {
            let alert = UIAlertController(
                title: "无法删除单张",
                message: "作品至少需保留 1 张图片。如需整套下架，请直接在相册卡片底部点击「删除」按钮。",
                preferredStyle: .alert
            )
            alert.addAction(UIAlertAction(title: "我知道了", style: .default, handler: nil))
            present(alert, animated: true, completion: nil)
            return
        }

        guard currentIndex >= 0 && currentIndex < entry.images.count else { return }
        let targetImage = entry.images[currentIndex]

        let alert = UIAlertController(
            title: "删除单张图片",
            message: "确定要删除第 \(currentIndex + 1) 张图片（\(targetImage)）吗？\n\n图片将安全备份至垃圾样本库，作品其余图片仍将保留。",
            preferredStyle: .actionSheet
        )
        alert.addAction(UIAlertAction(title: "删除单图", style: .destructive, handler: { [weak self] _ in
            guard let self = self else { return }
            self.performDeleteCurrentImage(targetImage)
        }))
        alert.addAction(UIAlertAction(title: "取消", style: .cancel, handler: nil))

        if let popover = alert.popoverPresentationController {
            popover.sourceView = chrome.trashBtn
            popover.sourceRect = chrome.trashBtn.bounds
            popover.permittedArrowDirections = [.up, .down]
        }
        present(alert, animated: true, completion: nil)
    }

    private func performDeleteCurrentImage(_ imageName: String) {
        let wid = entry.id
        chrome.setLoadingStatus(visible: true, spinning: true, text: "🗑️ 删除中…")
        OnlineGalleryClient.shared.deleteOnlineImage(workId: wid, image: imageName) { [weak self] ok, msg, remaining in
            guard let self = self else { return }
            self.chrome.setLoadingStatus(visible: false, spinning: false, text: "")
            if ok {
                self.showToast("已删除: \(imageName)")
                var newImages = self.entry.images
                newImages.removeAll { $0 == imageName }
                if !remaining.isEmpty {
                    newImages = remaining
                }
                self.entry = OnlineWorkEntry(
                    id: self.entry.id,
                    title: self.entry.title,
                    destination: self.entry.destination,
                    stage: self.entry.stage,
                    useCount: self.entry.useCount,
                    maxUses: self.entry.maxUses,
                    used: self.entry.used,
                    remainingUses: self.entry.remainingUses,
                    statusLabel: self.entry.statusLabel,
                    images: newImages,
                    imageCount: newImages.count,
                    copyText: self.entry.copyText,
                    hasCopyText: self.entry.hasCopyText,
                    dispatchedTo: self.entry.dispatchedTo,
                    updatedAt: self.entry.updatedAt,
                    garbage: self.entry.garbage,
                    garbageRemark: self.entry.garbageRemark,
                    path: self.entry.path,
                    firstSharedAtMs: self.entry.firstSharedAtMs,
                    expireAtMs: self.entry.expireAtMs,
                    lastUsedAtMs: self.entry.lastUsedAtMs,
                    originDevice: self.entry.originDevice,
                    dispatchedVersions: self.entry.dispatchedVersions,
                    season: self.entry.season,
                    flowType: self.entry.flowType,
                    tags: self.entry.tags, workLabels: self.entry.workLabels,
                    sourceImages: self.entry.sourceImages,
                    sourceNames: self.entry.sourceNames,
                    hasSourceCompare: self.entry.hasSourceCompare,
                    maxSimilarity: self.entry.maxSimilarity,
                    similarityTag: self.entry.similarityTag,
                    videoFilename: self.entry.videoFilename,
                    livePhotos: self.entry.livePhotos
                )
                self.onImageDeleted?(wid, newImages)

                if self.entry.images.isEmpty {
                    self.close()
                } else {
                    if self.currentIndex >= self.entry.images.count {
                        self.currentIndex = max(0, self.entry.images.count - 1)
                    }
                    self.imageView.image = nil
                    self.loadCurrent(isInitial: false)
                }
            } else {
                if !remaining.isEmpty && remaining != self.entry.images {
                    self.entry = OnlineWorkEntry(
                        id: self.entry.id, title: self.entry.title, destination: self.entry.destination,
                        stage: self.entry.stage, useCount: self.entry.useCount, maxUses: self.entry.maxUses,
                        used: self.entry.used, remainingUses: self.entry.remainingUses,
                        statusLabel: self.entry.statusLabel, images: remaining, imageCount: remaining.count,
                        copyText: self.entry.copyText, hasCopyText: self.entry.hasCopyText,
                        dispatchedTo: self.entry.dispatchedTo, updatedAt: self.entry.updatedAt,
                        garbage: self.entry.garbage, garbageRemark: self.entry.garbageRemark,
                        path: self.entry.path, firstSharedAtMs: self.entry.firstSharedAtMs,
                        expireAtMs: self.entry.expireAtMs, lastUsedAtMs: self.entry.lastUsedAtMs,
                        originDevice: self.entry.originDevice, dispatchedVersions: self.entry.dispatchedVersions,
                        season: self.entry.season, flowType: self.entry.flowType, tags: self.entry.tags,
                        workLabels: self.entry.workLabels, sourceImages: self.entry.sourceImages,
                        sourceNames: self.entry.sourceNames, hasSourceCompare: self.entry.hasSourceCompare,
                        maxSimilarity: self.entry.maxSimilarity, similarityTag: self.entry.similarityTag,
                        videoFilename: self.entry.videoFilename, livePhotos: self.entry.livePhotos
                    )
                    self.onImageDeleted?(wid, remaining)
                    if self.currentIndex >= self.entry.images.count {
                        self.currentIndex = max(0, self.entry.images.count - 1)
                    }
                    self.loadCurrent(isInitial: false)
                }
                let errAlert = UIAlertController(title: "删除失败", message: msg.isEmpty ? "网络错误" : msg, preferredStyle: .alert)
                errAlert.addAction(UIAlertAction(title: "确定", style: .default, handler: nil))
                self.present(errAlert, animated: true, completion: nil)
            }
        }
    }

    private func showToast(_ text: String) {
        UnifiedPreviewChrome.showToast(text, in: view)
    }

    private func updateBadge(status: ImageLoadStatus) {
        switch status {
        case .loading:
            chrome.setLoadingStatus(visible: true, spinning: true, text: "原图…")
        case .cachedFull, .loadedFull:
            chrome.setLoadingStatus(visible: false, spinning: false, text: "")
        case .failed:
            chrome.setLoadingStatus(visible: true, spinning: false, text: "⚠️ 重试")
        }
    }

    private enum ImageLoadStatus {
        case loading
        case cachedFull
        case loadedFull
        case failed
    }

    private func loadCurrent(forceReloadOriginal: Bool = false, isInitial: Bool = false) {
        let imagesList = activeImages
        guard currentIndex >= 0, currentIndex < imagesList.count else { return }
        scrollView.setZoomScale(1.0, animated: false)
        let title = isVideoCoverMode
            ? "封面 \(currentIndex + 1) / \(imagesList.count)"
            : (isSourceMode
                ? "素材 P \(currentIndex + 1) / \(imagesList.count)"
                : "P \(currentIndex + 1) / \(imagesList.count)")
        chrome.updateCounter(title, hasPrev: currentIndex > 0, hasNext: currentIndex < imagesList.count - 1)

        let path = imagesList[currentIndex]
        if !isVideoCoverMode && !userToggledLive {
            let hasLive = (entry.liveVideoFilename(for: path) != nil)
            chrome.setLiveState(hasLive)
        }
        let requestId = UUID().uuidString
        self.currentRequestId = requestId

        // 尝试从内存/磁盘同步获取缩略图或原图（有图则直接呈现，杜绝黑屏）
        if let fastThumb = OnlineGalleryClient.shared.getFastCachedImage(path: path, workId: entry.id, isThumbnail: true) {
            self.imageView.image = fastThumb
        } else if !isInitial && self.imageView.image == nil {
            self.imageView.image = nil
        }

        // 1. 异步缩略图补充（若同步未命中且当前无图）
        if self.imageView.image == nil {
            OnlineGalleryClient.shared.loadImage(path: path, workId: entry.id, isThumbnail: true) { [weak self] thumbImg in
                guard let self = self, self.currentRequestId == requestId else { return }
                if let thumb = thumbImg, self.imageView.image == nil {
                    self.imageView.image = thumb
                }
            }
        }

        // 2. 检查高清原图是否已在内存/本地磁盘命中
        let isFullCached = !forceReloadOriginal && OnlineGalleryClient.shared.hasFullImageCached(path: path, workId: entry.id)
        if isFullCached {
            if let fullSync = OnlineGalleryClient.shared.getFastCachedImage(path: path, workId: entry.id, isThumbnail: false) {
                self.imageView.image = fullSync
                updateBadge(status: .cachedFull)
            } else {
                updateBadge(status: .loading)
            }
        } else {
            updateBadge(status: .loading)
        }

        // 3. 异步拉取 100% 原始画质（与 Android 端两阶段原画逻辑 1:1 对齐）
        OnlineGalleryClient.shared.loadImage(path: path, workId: entry.id, isThumbnail: false) { [weak self] fullImg in
            guard let self = self, self.currentRequestId == requestId else { return }
            if let full = fullImg {
                UIView.transition(with: self.imageView, duration: 0.2, options: .transitionCrossDissolve, animations: {
                    self.imageView.image = full
                }, completion: nil)
                self.updateBadge(status: .loadedFull)
            } else {
                if !isFullCached {
                    self.updateBadge(status: .failed)
                }
            }
        }

        adjacentThumbnailRequests.forEach { $0.cancel() }
        adjacentThumbnailRequests.removeAll()
        for index in [currentIndex + 1, currentIndex - 1] where imagesList.indices.contains(index) {
            let request = OnlineGalleryClient.shared.loadImage(path: imagesList[index], workId: entry.id, isThumbnail: true) { _ in }
            adjacentThumbnailRequests.append(request)
        }
    }

    func viewForZooming(in scrollView: UIScrollView) -> UIView? {
        return imageView
    }
}

// MARK: - 通用多维筛选半屏面板（支持动态 facetDefs / 目录 / 月份 / 标签搜索 / 独立记忆，iOS 12+ 全兼容）

final class OnlineFilterSheetViewController: UIViewController {
    // 通用在线模式数据
    private let isGenericMode: Bool
    private let categoryKey: String
    private let categoryWorks: [OnlineWorkEntry]
    private let filterOptions: OnlineFilterOptionsResult?
    private var draft: OnlineCategoryFilterState
    var onApplyState: ((OnlineCategoryFilterState) -> Void)?

    // 本地模式兼容数据
    private let seasonOptions: [String]
    private let flowTypeOptions: [String]
    private let seasonCounts: [String: Int]
    private let flowCounts: [String: Int]
    private var selectedSeasons: Set<String>
    private var selectedFlowTypes: Set<String>
    var onApply: ((Set<String>, Set<String>) -> Void)?

    private let cardView = UIView()
    private let tagSearchField = UITextField()
    private let sectionsScroll = UIScrollView()
    private let sectionsStack = UIStackView()
    private let autoMemorySwitch = UISwitch()
    private let confirmButton = UIButton(type: .system)
    private var tagSearchQuery: String = ""
    private var singleSelectDims: Set<String> = []

    private var seasonButtons: [String: UIButton] = [:]
    private var flowButtons: [String: UIButton] = [:]

    private var primaryGreen: UIColor { AppColors.brandLightText }
    private var lightGreenBg: UIColor { AppColors.brandLightBg }

    init(
        categoryKey: String,
        categoryWorks: [OnlineWorkEntry],
        filterOptions: OnlineFilterOptionsResult?,
        initialState: OnlineCategoryFilterState
    ) {
        self.isGenericMode = true
        self.categoryKey = categoryKey.isEmpty ? "全部" : categoryKey
        self.categoryWorks = categoryWorks
        self.filterOptions = filterOptions
        self.draft = initialState
        self.seasonOptions = []
        self.flowTypeOptions = []
        self.seasonCounts = [:]
        self.flowCounts = [:]
        self.selectedSeasons = []
        self.selectedFlowTypes = []
        super.init(nibName: nil, bundle: nil)
    }

    init(
        seasonOptions: [String],
        flowTypeOptions: [String],
        seasonCounts: [String: Int],
        flowCounts: [String: Int],
        selectedSeasons: Set<String>,
        selectedFlowTypes: Set<String>
    ) {
        self.isGenericMode = false
        self.categoryKey = "本地作品"
        self.categoryWorks = []
        self.filterOptions = nil
        self.draft = OnlineCategoryFilterState()
        self.seasonOptions = seasonOptions
        self.flowTypeOptions = flowTypeOptions
        self.seasonCounts = seasonCounts
        self.flowCounts = flowCounts
        self.selectedSeasons = selectedSeasons
        self.selectedFlowTypes = selectedFlowTypes
        super.init(nibName: nil, bundle: nil)
    }

    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = UIColor.black.withAlphaComponent(0.45)

        let bgTap = UITapGestureRecognizer(target: self, action: #selector(dismissCancel))
        let backdrop = UIView()
        backdrop.translatesAutoresizingMaskIntoConstraints = false
        backdrop.addGestureRecognizer(bgTap)
        view.addSubview(backdrop)

        cardView.translatesAutoresizingMaskIntoConstraints = false
        cardView.backgroundColor = AppColors.background
        cardView.layer.cornerRadius = 18
        if #available(iOS 11.0, *) {
            cardView.layer.maskedCorners = [.layerMinXMinYCorner, .layerMaxXMinYCorner]
        }
        view.addSubview(cardView)

        if isGenericMode {
            buildGenericLayout(backdrop: backdrop)
        } else {
            buildLegacyLocalLayout(backdrop: backdrop)
        }
    }

    private func buildGenericLayout(backdrop: UIView) {
        let dragHandle = UIView()
        dragHandle.translatesAutoresizingMaskIntoConstraints = false
        dragHandle.backgroundColor = AppColors.secondaryText.withAlphaComponent(0.30)
        dragHandle.layer.cornerRadius = 2
        cardView.addSubview(dragHandle)

        let resetBtn = UIButton(type: .system)
        resetBtn.translatesAutoresizingMaskIntoConstraints = false
        resetBtn.setTitle("重置", for: .normal)
        resetBtn.titleLabel?.font = UIFont.systemFont(ofSize: 14, weight: .medium)
        resetBtn.setTitleColor(.systemRed, for: .normal)
        resetBtn.addTarget(self, action: #selector(resetTapped), for: .touchUpInside)

        let titleLabel = UILabel()
        titleLabel.translatesAutoresizingMaskIntoConstraints = false
        titleLabel.text = "筛选 · \(categoryKey)"
        titleLabel.font = UIFont.boldSystemFont(ofSize: 16)
        titleLabel.textColor = AppColors.text
        titleLabel.textAlignment = .center

        let closeBtn = UIButton(type: .system)
        closeBtn.translatesAutoresizingMaskIntoConstraints = false
        closeBtn.setTitle("关闭", for: .normal)
        closeBtn.titleLabel?.font = UIFont.systemFont(ofSize: 14)
        closeBtn.setTitleColor(AppColors.secondaryText, for: .normal)
        closeBtn.addTarget(self, action: #selector(dismissCancel), for: .touchUpInside)

        let headerRow = UIStackView(arrangedSubviews: [resetBtn, titleLabel, closeBtn])
        headerRow.translatesAutoresizingMaskIntoConstraints = false
        headerRow.axis = .horizontal
        headerRow.alignment = .center
        headerRow.distribution = .equalCentering
        cardView.addSubview(headerRow)

        tagSearchField.translatesAutoresizingMaskIntoConstraints = false
        tagSearchField.placeholder = "搜索目录、月份或标签…"
        tagSearchField.font = UIFont.systemFont(ofSize: 13.5)
        tagSearchField.textColor = AppColors.text
        tagSearchField.backgroundColor = AppColors.secondaryBackground
        tagSearchField.layer.cornerRadius = 10
        tagSearchField.clearButtonMode = .whileEditing
        tagSearchField.returnKeyType = .done
        let leftPad = UIView(frame: CGRect(x: 0, y: 0, width: 10, height: 1))
        tagSearchField.leftView = leftPad
        tagSearchField.leftViewMode = .always
        tagSearchField.addTarget(self, action: #selector(tagSearchChanged(_:)), for: .editingChanged)
        tagSearchField.addTarget(self, action: #selector(dismissKeyboard), for: .editingDidEndOnExit)
        cardView.addSubview(tagSearchField)

        sectionsScroll.translatesAutoresizingMaskIntoConstraints = false
        sectionsScroll.alwaysBounceVertical = true
        sectionsScroll.keyboardDismissMode = .onDrag
        cardView.addSubview(sectionsScroll)

        sectionsStack.translatesAutoresizingMaskIntoConstraints = false
        sectionsStack.axis = .vertical
        sectionsStack.spacing = 14
        sectionsScroll.addSubview(sectionsStack)

        let footerContainer = UIView()
        footerContainer.translatesAutoresizingMaskIntoConstraints = false
        footerContainer.backgroundColor = AppColors.background
        cardView.addSubview(footerContainer)

        let divider = UIView()
        divider.translatesAutoresizingMaskIntoConstraints = false
        divider.backgroundColor = AppColors.secondaryText.withAlphaComponent(0.18)
        footerContainer.addSubview(divider)

        let memLabel = UILabel()
        memLabel.translatesAutoresizingMaskIntoConstraints = false
        memLabel.text = "自动记忆当前一级分类的筛选条件"
        memLabel.font = UIFont.systemFont(ofSize: 12.5)
        memLabel.textColor = AppColors.secondaryText

        autoMemorySwitch.translatesAutoresizingMaskIntoConstraints = false
        autoMemorySwitch.isOn = draft.autoMemory
        autoMemorySwitch.onTintColor = AppColors.brandSolidBg
        autoMemorySwitch.transform = CGAffineTransform(scaleX: 0.85, y: 0.85)
        autoMemorySwitch.addTarget(self, action: #selector(autoMemoryChanged(_:)), for: .valueChanged)

        let memRow = UIStackView(arrangedSubviews: [memLabel, autoMemorySwitch])
        memRow.translatesAutoresizingMaskIntoConstraints = false
        memRow.axis = .horizontal
        memRow.alignment = .center
        memRow.distribution = .equalSpacing
        footerContainer.addSubview(memRow)

        let clearBtn = UIButton(type: .system)
        clearBtn.translatesAutoresizingMaskIntoConstraints = false
        clearBtn.setTitle("清空条件", for: .normal)
        clearBtn.setTitleColor(UIColor.labelCompatible, for: .normal)
        clearBtn.backgroundColor = AppColors.neutralChipBg
        clearBtn.titleLabel?.font = UIFont.systemFont(ofSize: 14, weight: .semibold)
        clearBtn.layer.cornerRadius = 11
        clearBtn.addTarget(self, action: #selector(resetTapped), for: .touchUpInside)

        confirmButton.translatesAutoresizingMaskIntoConstraints = false
        confirmButton.backgroundColor = AppColors.brandSolidBg
        confirmButton.setTitleColor(.white, for: .normal)
        confirmButton.titleLabel?.font = UIFont.boldSystemFont(ofSize: 15)
        confirmButton.layer.cornerRadius = 11
        confirmButton.addTarget(self, action: #selector(confirmTapped), for: .touchUpInside)

        let btnRow = UIStackView(arrangedSubviews: [clearBtn, confirmButton])
        btnRow.translatesAutoresizingMaskIntoConstraints = false
        btnRow.axis = .horizontal
        btnRow.spacing = 10
        footerContainer.addSubview(btnRow)

        let maxSheetH = min(max(view.bounds.height * 0.82, 360), 660)
        let cardHeightConstraint = cardView.heightAnchor.constraint(equalToConstant: maxSheetH)
        cardHeightConstraint.priority = .defaultHigh

        NSLayoutConstraint.activate([
            backdrop.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            backdrop.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            backdrop.topAnchor.constraint(equalTo: view.topAnchor),
            backdrop.bottomAnchor.constraint(equalTo: cardView.topAnchor),

            cardView.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            cardView.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            cardView.bottomAnchor.constraint(equalTo: view.bottomAnchor),
            cardView.heightAnchor.constraint(greaterThanOrEqualToConstant: 360),
            cardView.heightAnchor.constraint(lessThanOrEqualTo: view.heightAnchor, multiplier: 0.86),
            cardHeightConstraint,

            dragHandle.centerXAnchor.constraint(equalTo: cardView.centerXAnchor),
            dragHandle.topAnchor.constraint(equalTo: cardView.topAnchor, constant: 8),
            dragHandle.widthAnchor.constraint(equalToConstant: 38),
            dragHandle.heightAnchor.constraint(equalToConstant: 4),

            headerRow.leadingAnchor.constraint(equalTo: cardView.leadingAnchor, constant: 18),
            headerRow.trailingAnchor.constraint(equalTo: cardView.trailingAnchor, constant: -18),
            headerRow.topAnchor.constraint(equalTo: dragHandle.bottomAnchor, constant: 8),
            headerRow.heightAnchor.constraint(equalToConstant: 32),

            tagSearchField.leadingAnchor.constraint(equalTo: cardView.leadingAnchor, constant: 16),
            tagSearchField.trailingAnchor.constraint(equalTo: cardView.trailingAnchor, constant: -16),
            tagSearchField.topAnchor.constraint(equalTo: headerRow.bottomAnchor, constant: 8),
            tagSearchField.heightAnchor.constraint(equalToConstant: 36),

            sectionsScroll.leadingAnchor.constraint(equalTo: cardView.leadingAnchor),
            sectionsScroll.trailingAnchor.constraint(equalTo: cardView.trailingAnchor),
            sectionsScroll.topAnchor.constraint(equalTo: tagSearchField.bottomAnchor, constant: 10),
            sectionsScroll.bottomAnchor.constraint(equalTo: footerContainer.topAnchor),

            sectionsStack.leadingAnchor.constraint(equalTo: sectionsScroll.leadingAnchor, constant: 16),
            sectionsStack.trailingAnchor.constraint(equalTo: sectionsScroll.trailingAnchor, constant: -16),
            sectionsStack.topAnchor.constraint(equalTo: sectionsScroll.topAnchor, constant: 2),
            sectionsStack.bottomAnchor.constraint(equalTo: sectionsScroll.bottomAnchor, constant: -16),
            sectionsStack.widthAnchor.constraint(equalTo: sectionsScroll.widthAnchor, constant: -32),

            footerContainer.leadingAnchor.constraint(equalTo: cardView.leadingAnchor),
            footerContainer.trailingAnchor.constraint(equalTo: cardView.trailingAnchor),
            footerContainer.bottomAnchor.constraint(equalTo: cardView.bottomAnchor),

            divider.leadingAnchor.constraint(equalTo: footerContainer.leadingAnchor),
            divider.trailingAnchor.constraint(equalTo: footerContainer.trailingAnchor),
            divider.topAnchor.constraint(equalTo: footerContainer.topAnchor),
            divider.heightAnchor.constraint(equalToConstant: 0.5),

            memRow.leadingAnchor.constraint(equalTo: footerContainer.leadingAnchor, constant: 16),
            memRow.trailingAnchor.constraint(equalTo: footerContainer.trailingAnchor, constant: -16),
            memRow.topAnchor.constraint(equalTo: divider.bottomAnchor, constant: 8),

            btnRow.leadingAnchor.constraint(equalTo: footerContainer.leadingAnchor, constant: 16),
            btnRow.trailingAnchor.constraint(equalTo: footerContainer.trailingAnchor, constant: -16),
            btnRow.topAnchor.constraint(equalTo: memRow.bottomAnchor, constant: 8),
            btnRow.bottomAnchor.constraint(equalTo: view.safeAreaLayoutGuide.bottomAnchor, constant: -12),
            btnRow.heightAnchor.constraint(equalToConstant: 44),
            clearBtn.widthAnchor.constraint(equalToConstant: 92)
        ])

        rebuildGenericSections()
    }

    private func rebuildGenericSections() {
        singleSelectDims.removeAll()
        for sub in sectionsStack.arrangedSubviews {
            sectionsStack.removeArrangedSubview(sub)
            sub.removeFromSuperview()
        }
        let q = tagSearchQuery.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()

        // 1. 快捷筛选
        let quickItems: [(String, String)] = [
            ("this_month", "本月作品"),
            ("recent_two_months", "近两个月"),
            ("unpub", "未发布"),
            ("clear", "清空全部")
        ]
        if q.isEmpty || quickItems.contains(where: { $0.1.lowercased().contains(q) }) {
            let filteredQuick = q.isEmpty ? quickItems : quickItems.filter { $0.1.lowercased().contains(q) }
            addSectionHeader(title: "快捷筛选", selectedCount: 0, showBadge: false)
            let wrap = makeWrapContainer()
            for item in filteredQuick {
                let btn = makeFacetPill(title: item.1, isSelected: false)
                if item.0 != "clear" {
                    btn.backgroundColor = AppColors.brandLightBg
                    btn.setTitleColor(AppColors.brandLightText, for: .normal)
                    btn.layer.borderColor = UIColor.clear.cgColor
                }
                btn.accessibilityIdentifier = "quick|\(item.0)"
                btn.addTarget(self, action: #selector(quickPresetTapped(_:)), for: .touchUpInside)
                wrap.addSubview(btn)
            }
            sectionsStack.addArrangedSubview(wrap)
        }

        var renderedAny = !q.isEmpty && quickItems.contains(where: { $0.1.lowercased().contains(q) })

        // 2. 二级目录
        let subs = OnlineFilterHelper.distinctOptions(works: categoryWorks, dim: OnlineCategoryFilterState.dimSub)
        if !subs.isEmpty {
            if addFacetSection(title: "二级目录", dim: OnlineCategoryFilterState.dimSub, options: subs, includeAll: true, query: q) {
                renderedAny = true
            }
        }

        // 3. 三级目录
        let thirds = OnlineFilterHelper.distinctOptions(works: categoryWorks, dim: OnlineCategoryFilterState.dimThird)
        if !thirds.isEmpty {
            if addFacetSection(title: "三级目录", dim: OnlineCategoryFilterState.dimThird, options: thirds, includeAll: true, query: q) {
                renderedAny = true
            }
        }

        // 4. 月份（01月–12月 + 未标注）
        var monthOpts = OnlineCategoryFilterState.allMonths
        let hasUnlabeledMonth = categoryWorks.contains { OnlineFilterHelper.resolveMonth($0).isEmpty }
        if hasUnlabeledMonth {
            monthOpts.append(OnlineCategoryFilterState.unlabeled)
        }
        if addFacetSection(title: "月份", dim: OnlineCategoryFilterState.dimMonth, options: monthOpts, includeAll: true, query: q) {
            renderedAny = true
        }

        // 5. 动态 facetDefs（来自 _gallery_filter_rules.json）；无则回退季节/流量
        let facetDefs = filterOptions?.facetDefs ?? []
        if !facetDefs.isEmpty {
            for def in facetDefs {
                let dim = OnlineCategoryFilterState.dimFacetPrefix + def.key
                if !def.multi { singleSelectDims.insert(dim) }
                var merged: [String] = []
                var seen = Set<String>()
                for o in def.options {
                    let n = o.name.trimmingCharacters(in: .whitespacesAndNewlines)
                    if !n.isEmpty && seen.insert(n).inserted { merged.append(n) }
                }
                for o in OnlineFilterHelper.distinctOptions(works: categoryWorks, dim: dim) {
                    if seen.insert(o).inserted { merged.append(o) }
                }
                if !merged.isEmpty {
                    if addFacetSection(title: def.label, dim: dim, options: merged, includeAll: false, query: q) {
                        renderedAny = true
                    }
                }
            }
        } else {
            let seasons = Array(Set(categoryWorks.map { $0.season }.filter { !$0.isEmpty })).sorted()
            if !seasons.isEmpty {
                if addFacetSection(title: "季节", dim: OnlineCategoryFilterState.dimSeason, options: seasons, includeAll: false, query: q) {
                    renderedAny = true
                }
            }
            let flows = Array(Set(categoryWorks.map { $0.flowType }.filter { !$0.isEmpty })).sorted()
            if !flows.isEmpty {
                if addFacetSection(title: "流量", dim: OnlineCategoryFilterState.dimFlow, options: flows, includeAll: false, query: q) {
                    renderedAny = true
                }
            }
        }

        // 6. 发布状态
        let pubOpts = [OnlineCategoryFilterState.pubUnpublished, OnlineCategoryFilterState.pubPublished]
        if addFacetSection(title: "发布状态", dim: OnlineCategoryFilterState.dimPub, options: pubOpts, includeAll: true, query: q) {
            renderedAny = true
        }

        if !q.isEmpty && !renderedAny {
            let empty = UILabel()
            empty.text = "未找到匹配标签"
            empty.font = UIFont.systemFont(ofSize: 13)
            empty.textColor = AppColors.secondaryText
            empty.textAlignment = .center
            sectionsStack.addArrangedSubview(empty)
        }

        let hitCount = categoryWorks.filter { draft.matches(work: $0) }.count
        confirmButton.setTitle("确认筛选（命中 \(hitCount) 套）", for: .normal)
    }

    private func addSectionHeader(title: String, selectedCount: Int, allowMulti: Bool = true, showBadge: Bool = true) {
        let row = UIStackView()
        row.axis = .horizontal
        row.alignment = .center
        row.distribution = .equalSpacing

        let label = UILabel()
        label.text = title
        label.font = UIFont.systemFont(ofSize: 13, weight: .semibold)
        label.textColor = AppColors.text
        row.addArrangedSubview(label)

        if showBadge {
            let badge = UILabel()
            badge.text = selectedCount > 0 ? "已选 \(selectedCount) 项" : (allowMulti ? "可多选" : "单选")
            badge.font = UIFont.systemFont(ofSize: 11.5)
            badge.textColor = selectedCount > 0 ? AppColors.brandLightText : AppColors.secondaryText
            row.addArrangedSubview(badge)
        }
        sectionsStack.addArrangedSubview(row)
    }

    @discardableResult
    private func addFacetSection(title: String, dim: String, options: [String], includeAll: Bool, query: String) -> Bool {
        let sel = draft.selectedSet(for: dim)
        let titleMatches = !query.isEmpty && title.lowercased().contains(query)
        let matchedOpts = (query.isEmpty || titleMatches)
            ? options
            : options.filter { $0.lowercased().contains(query) }
        if !query.isEmpty && matchedOpts.isEmpty {
            return false
        }

        // 保持原始稳定顺序（点击后不跳到首位），无搜索时自动隐藏 0 计数未选项，「未标注」置末
        var countMap: [String: Int] = [:]
        var visibleOpts: [String] = []
        for opt in matchedOpts {
            let cnt = OnlineFilterHelper.countFacet(works: categoryWorks, draft: draft, dim: dim, value: opt)
            let isSel = sel.contains(opt)
            countMap[opt] = cnt
            if !query.isEmpty || cnt > 0 || isSel {
                visibleOpts.append(opt)
            }
        }
        if visibleOpts.isEmpty && sel.isEmpty {
            return false
        }
        var ordered: [String] = []
        var hasUnlabeled = false
        for opt in visibleOpts {
            if opt == OnlineCategoryFilterState.unlabeled {
                hasUnlabeled = true
            } else {
                ordered.append(opt)
            }
        }
        if hasUnlabeled { ordered.append(OnlineCategoryFilterState.unlabeled) }

        addSectionHeader(title: title, selectedCount: sel.count, allowMulti: !singleSelectDims.contains(dim))
        let wrap = makeWrapContainer()
        if includeAll && query.isEmpty {
            let allBtn = makeFacetPill(title: "全部", isSelected: sel.isEmpty)
            allBtn.accessibilityIdentifier = "all|\(dim)"
            allBtn.addTarget(self, action: #selector(facetAllTapped(_:)), for: .touchUpInside)
            wrap.addSubview(allBtn)
        }
        for opt in ordered {
            let cnt = countMap[opt] ?? 0
            let isSel = sel.contains(opt)
            let btn = makeFacetPill(title: opt, count: cnt, isSelected: isSel, isUnlabeled: opt == OnlineCategoryFilterState.unlabeled)
            btn.accessibilityIdentifier = "opt|\(dim)|\(opt)"
            btn.addTarget(self, action: #selector(facetOptionTapped(_:)), for: .touchUpInside)
            if cnt == 0 && !isSel {
                btn.alpha = 0.45
            }
            wrap.addSubview(btn)
        }
        sectionsStack.addArrangedSubview(wrap)
        return true
    }

    private func makeWrapContainer() -> WrapChipView {
        let v = WrapChipView()
        v.translatesAutoresizingMaskIntoConstraints = false
        return v
    }

    private func makeFacetPill(title: String, count: Int? = nil, isSelected: Bool, isUnlabeled: Bool = false) -> UIButton {
        let btn = UIButton(type: .system)
        if let count = count {
            let full = "\(title)  \(count)"
            let attr = NSMutableAttributedString(string: full)
            let countRange = (full as NSString).range(of: "\(count)", options: .backwards)
            let titleColor: UIColor = isSelected ? .white : (isUnlabeled ? AppColors.secondaryText : UIColor.labelCompatible)
            let countColor: UIColor = isSelected ? UIColor.white.withAlphaComponent(0.84) : AppColors.secondaryText
            attr.addAttributes([.font: UIFont.systemFont(ofSize: 12.5, weight: isSelected ? .semibold : .regular), .foregroundColor: titleColor], range: NSRange(location: 0, length: (full as NSString).length))
            attr.addAttributes([.font: UIFont.systemFont(ofSize: 11, weight: .regular), .foregroundColor: countColor], range: countRange)
            btn.setAttributedTitle(attr, for: .normal)
        } else {
            btn.setTitle(title, for: .normal)
            btn.titleLabel?.font = UIFont.systemFont(ofSize: 12.5, weight: isSelected ? .semibold : .medium)
            btn.setTitleColor(isSelected ? .white : UIColor.labelCompatible, for: .normal)
        }
        btn.layer.cornerRadius = 16
        btn.layer.borderWidth = 1
        btn.contentEdgeInsets = UIEdgeInsets(top: 6, left: 12, bottom: 6, right: 12)
        if isSelected {
            btn.backgroundColor = AppColors.brandSolidBg
            if #available(iOS 13.0, *) {
                btn.layer.borderColor = AppColors.brandSolidBg.resolvedColor(with: traitCollection).cgColor
            } else {
                btn.layer.borderColor = AppColors.brandSolidBg.cgColor
            }
        } else {
            btn.backgroundColor = AppColors.secondaryBackground
            let border = AppColors.secondaryText.withAlphaComponent(isUnlabeled ? 0.18 : 0.24)
            if #available(iOS 13.0, *) {
                btn.layer.borderColor = border.resolvedColor(with: traitCollection).cgColor
            } else {
                btn.layer.borderColor = border.cgColor
            }
        }
        return btn
    }

    @objc private func tagSearchChanged(_ sender: UITextField) {
        tagSearchQuery = sender.text ?? ""
        rebuildGenericSections()
    }

    @objc private func dismissKeyboard() {
        tagSearchField.resignFirstResponder()
    }

    @objc private func autoMemoryChanged(_ sender: UISwitch) {
        draft.autoMemory = sender.isOn
    }

    @objc private func quickPresetTapped(_ sender: UIButton) {
        guard let raw = sender.accessibilityIdentifier, raw.hasPrefix("quick|") else { return }
        let presetId = String(raw.dropFirst(6))
        let month = Calendar.current.component(.month, from: Date())
        draft.applyQuickPreset(presetId, currentMonth: month)
        rebuildGenericSections()
    }

    @objc private func facetAllTapped(_ sender: UIButton) {
        guard let raw = sender.accessibilityIdentifier, raw.hasPrefix("all|") else { return }
        let dim = String(raw.dropFirst(4))
        draft.clear(dim: dim)
        rebuildGenericSections()
    }

    @objc private func facetOptionTapped(_ sender: UIButton) {
        guard let raw = sender.accessibilityIdentifier, raw.hasPrefix("opt|") else { return }
        let rest = raw.dropFirst(4)
        guard let sep = rest.firstIndex(of: "|") else { return }
        let dim = String(rest[..<sep])
        let opt = String(rest[rest.index(after: sep)...])
        if singleSelectDims.contains(dim) && !draft.selectedSet(for: dim).contains(opt) {
            draft.clear(dim: dim)
        }
        draft.toggle(dim: dim, value: opt)
        rebuildGenericSections()
    }

    private func buildLegacyLocalLayout(backdrop: UIView) {
        let resetBtn = UIButton(type: .system)
        resetBtn.translatesAutoresizingMaskIntoConstraints = false
        resetBtn.setTitle("重置清空", for: .normal)
        resetBtn.titleLabel?.font = UIFont.systemFont(ofSize: 14, weight: .medium)
        resetBtn.setTitleColor(.systemRed, for: .normal)
        resetBtn.addTarget(self, action: #selector(resetTapped), for: .touchUpInside)

        let titleLabel = UILabel()
        titleLabel.translatesAutoresizingMaskIntoConstraints = false
        titleLabel.text = "作品标签筛选（支持多选）"
        titleLabel.font = UIFont.boldSystemFont(ofSize: 16)
        titleLabel.textColor = AppColors.text
        titleLabel.textAlignment = .center

        let closeBtn = UIButton(type: .system)
        closeBtn.translatesAutoresizingMaskIntoConstraints = false
        closeBtn.setTitle("取消", for: .normal)
        closeBtn.titleLabel?.font = UIFont.systemFont(ofSize: 14)
        closeBtn.setTitleColor(AppColors.secondaryText, for: .normal)
        closeBtn.addTarget(self, action: #selector(dismissCancel), for: .touchUpInside)

        let headerRow = UIStackView(arrangedSubviews: [resetBtn, titleLabel, closeBtn])
        headerRow.translatesAutoresizingMaskIntoConstraints = false
        headerRow.axis = .horizontal
        headerRow.alignment = .center
        headerRow.distribution = .equalCentering
        cardView.addSubview(headerRow)

        let seasonTitle = UILabel()
        seasonTitle.translatesAutoresizingMaskIntoConstraints = false
        seasonTitle.text = "1. 季节标签（可多选，不选默认显示全部季节）"
        seasonTitle.font = UIFont.systemFont(ofSize: 13, weight: .semibold)
        seasonTitle.textColor = AppColors.secondaryText

        let seasonRow1 = UIStackView()
        seasonRow1.axis = .horizontal
        seasonRow1.spacing = 8
        seasonRow1.distribution = .fillEqually

        let seasonRow2 = UIStackView()
        seasonRow2.axis = .horizontal
        seasonRow2.spacing = 8
        seasonRow2.distribution = .fillEqually

        for (idx, opt) in seasonOptions.enumerated() {
            let count = seasonCounts[opt] ?? 0
            let btn = makePillButton(title: "\(opt) (\(count))", key: opt, action: #selector(seasonOptionTapped(_:)))
            seasonButtons[opt] = btn
            if idx < 3 {
                seasonRow1.addArrangedSubview(btn)
            } else {
                seasonRow2.addArrangedSubview(btn)
            }
        }

        let flowTitle = UILabel()
        flowTitle.translatesAutoresizingMaskIntoConstraints = false
        flowTitle.text = "2. 流量标签（可多选，不选默认显示全部类型）"
        flowTitle.font = UIFont.systemFont(ofSize: 13, weight: .semibold)
        flowTitle.textColor = AppColors.secondaryText

        let flowRow = UIStackView()
        flowRow.axis = .horizontal
        flowRow.spacing = 10
        flowRow.distribution = .fillEqually
        for opt in flowTypeOptions {
            let count = flowCounts[opt] ?? 0
            let btn = makePillButton(title: "\(opt) (\(count))", key: opt, action: #selector(flowOptionTapped(_:)))
            flowButtons[opt] = btn
            flowRow.addArrangedSubview(btn)
        }

        confirmButton.translatesAutoresizingMaskIntoConstraints = false
        confirmButton.backgroundColor = AppColors.brandSolidBg
        confirmButton.setTitleColor(.white, for: .normal)
        confirmButton.titleLabel?.font = UIFont.boldSystemFont(ofSize: 16)
        confirmButton.layer.cornerRadius = 12
        confirmButton.addTarget(self, action: #selector(confirmTapped), for: .touchUpInside)

        let bodyStack = UIStackView(arrangedSubviews: [
            seasonTitle,
            seasonRow1,
            seasonRow2,
            flowTitle,
            flowRow,
            confirmButton
        ])
        bodyStack.translatesAutoresizingMaskIntoConstraints = false
        bodyStack.axis = .vertical
        bodyStack.spacing = 12
        cardView.addSubview(bodyStack)

        NSLayoutConstraint.activate([
            backdrop.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            backdrop.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            backdrop.topAnchor.constraint(equalTo: view.topAnchor),
            backdrop.bottomAnchor.constraint(equalTo: cardView.topAnchor),

            cardView.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            cardView.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            cardView.bottomAnchor.constraint(equalTo: view.bottomAnchor),

            headerRow.leadingAnchor.constraint(equalTo: cardView.leadingAnchor, constant: 16),
            headerRow.trailingAnchor.constraint(equalTo: cardView.trailingAnchor, constant: -16),
            headerRow.topAnchor.constraint(equalTo: cardView.topAnchor, constant: 14),
            headerRow.heightAnchor.constraint(equalToConstant: 32),

            bodyStack.leadingAnchor.constraint(equalTo: cardView.leadingAnchor, constant: 16),
            bodyStack.trailingAnchor.constraint(equalTo: cardView.trailingAnchor, constant: -16),
            bodyStack.topAnchor.constraint(equalTo: headerRow.bottomAnchor, constant: 12),
            bodyStack.bottomAnchor.constraint(equalTo: view.safeAreaLayoutGuide.bottomAnchor, constant: -16),

            seasonRow1.heightAnchor.constraint(equalToConstant: 38),
            seasonRow2.heightAnchor.constraint(equalToConstant: 38),
            flowRow.heightAnchor.constraint(equalToConstant: 40),
            confirmButton.heightAnchor.constraint(equalToConstant: 46)
        ])

        refreshAllPillStyles()
    }

    private func makePillButton(title: String, key: String, action: Selector) -> UIButton {
        let btn = UIButton(type: .system)
        btn.translatesAutoresizingMaskIntoConstraints = false
        btn.accessibilityIdentifier = key
        btn.setTitle(title, for: .normal)
        btn.titleLabel?.font = UIFont.systemFont(ofSize: 13, weight: .medium)
        btn.titleLabel?.adjustsFontSizeToFitWidth = true
        btn.layer.cornerRadius = 10
        btn.layer.borderWidth = 1
        btn.addTarget(self, action: action, for: .touchUpInside)
        return btn
    }

    private func refreshAllPillStyles() {
        for (opt, btn) in seasonButtons {
            let count = seasonCounts[opt] ?? 0
            let isSel = selectedSeasons.contains(opt)
            applyPillStyle(btn, title: (isSel ? "✓ " : "") + "\(opt) (\(count))", isSelected: isSel)
        }
        for (opt, btn) in flowButtons {
            let count = flowCounts[opt] ?? 0
            let isSel = selectedFlowTypes.contains(opt)
            applyPillStyle(btn, title: (isSel ? "✓ " : "") + "\(opt) (\(count))", isSelected: isSel)
        }
        let totalSel = selectedSeasons.count + selectedFlowTypes.count
        if totalSel == 0 {
            confirmButton.setTitle("确定（显示全部作品）", for: .normal)
        } else {
            confirmButton.setTitle("确定应用（已选 \(totalSel) 项标签）", for: .normal)
        }
    }

    override func traitCollectionDidChange(_ previousTraitCollection: UITraitCollection?) {
        super.traitCollectionDidChange(previousTraitCollection)
        if #available(iOS 13.0, *), traitCollection.hasDifferentColorAppearance(comparedTo: previousTraitCollection) {
            if isGenericMode {
                rebuildGenericSections()
            } else {
                refreshAllPillStyles()
            }
        }
    }

    private func applyPillStyle(_ btn: UIButton, title: String, isSelected: Bool) {
        btn.setTitle(title, for: .normal)
        if isSelected {
            btn.backgroundColor = AppColors.brandSolidBg
            btn.setTitleColor(.white, for: .normal)
            if #available(iOS 13.0, *) {
                btn.layer.borderColor = AppColors.brandSolidBg.resolvedColor(with: traitCollection).cgColor
            } else {
                btn.layer.borderColor = AppColors.brandSolidBg.cgColor
            }
        } else {
            btn.backgroundColor = AppColors.secondaryBackground
            btn.setTitleColor(UIColor.labelCompatible, for: .normal)
            let border = AppColors.secondaryText.withAlphaComponent(0.32)
            if #available(iOS 13.0, *) {
                btn.layer.borderColor = border.resolvedColor(with: traitCollection).cgColor
            } else {
                btn.layer.borderColor = border.cgColor
            }
        }
    }

    @objc private func seasonOptionTapped(_ sender: UIButton) {
        guard let key = sender.accessibilityIdentifier else { return }
        if selectedSeasons.contains(key) { selectedSeasons.remove(key) } else { selectedSeasons.insert(key) }
        refreshAllPillStyles()
    }

    @objc private func flowOptionTapped(_ sender: UIButton) {
        guard let key = sender.accessibilityIdentifier else { return }
        if selectedFlowTypes.contains(key) { selectedFlowTypes.remove(key) } else { selectedFlowTypes.insert(key) }
        refreshAllPillStyles()
    }

    @objc private func resetTapped() {
        if isGenericMode {
            draft.clearFilters()
            rebuildGenericSections()
        } else {
            selectedSeasons.removeAll()
            selectedFlowTypes.removeAll()
            refreshAllPillStyles()
        }
    }

    @objc private func confirmTapped() {
        if isGenericMode {
            let finalState = draft
            dismiss(animated: true) { [weak self] in
                self?.onApplyState?(finalState)
            }
        } else {
            let s = selectedSeasons
            let f = selectedFlowTypes
            dismiss(animated: true) { [weak self] in
                self?.onApply?(s, f)
            }
        }
    }

    @objc private func dismissCancel() {
        dismiss(animated: true)
    }
}

/// 简单自动换行胶囊容器（iOS 12+ UIKit，支持 Auto Layout intrinsicContentSize）。
private final class WrapChipView: UIView {
    private let hSpacing: CGFloat = 8
    private let vSpacing: CGFloat = 8
    private var lastLayoutWidth: CGFloat = 0

    override func layoutSubviews() {
        super.layoutSubviews()
        let w = bounds.width
        guard w > 0 else { return }
        if abs(w - lastLayoutWidth) > 0.5 {
            lastLayoutWidth = w
            invalidateIntrinsicContentSize()
        }
        var x: CGFloat = 0
        var y: CGFloat = 0
        var rowH: CGFloat = 0
        for sub in subviews {
            let fit = sub.sizeThatFits(CGSize(width: w, height: 40))
            let cw = min(fit.width, w)
            let ch = max(fit.height, 30)
            if x > 0 && x + cw > w {
                x = 0
                y += rowH + vSpacing
                rowH = 0
            }
            sub.frame = CGRect(x: x, y: y, width: cw, height: ch)
            x += cw + hSpacing
            rowH = max(rowH, ch)
        }
    }

    override var intrinsicContentSize: CGSize {
        let w = bounds.width > 0 ? bounds.width : (superview?.bounds.width ?? 320)
        var x: CGFloat = 0
        var y: CGFloat = 0
        var rowH: CGFloat = 0
        for sub in subviews {
            let fit = sub.sizeThatFits(CGSize(width: w, height: 40))
            let cw = min(fit.width, w)
            let ch = max(fit.height, 30)
            if x > 0 && x + cw > w {
                x = 0
                y += rowH + vSpacing
                rowH = 0
            }
            x += cw + hSpacing
            rowH = max(rowH, ch)
        }
        let totalH = subviews.isEmpty ? 0 : (y + rowH)
        return CGSize(width: UIView.noIntrinsicMetric, height: totalH)
    }
}

private extension UIColor {
    static var labelCompatible: UIColor {
        if #available(iOS 13.0, *) {
            return .label
        }
        return .darkText
    }
}

// MARK: - 全屏原素材 vs AI 成品同框对比预览控制器（支持左右/上下同框切换、逐页翻页）

final class OnlineComparePreviewController: UIViewController, UIScrollViewDelegate {
    private var entry: OnlineWorkEntry
    private var currentIndex: Int
    var onImageReplaced: ((String, [String]) -> Void)?

    private let topBar = UIView()
    private let titleLabel = UILabel()
    private let pageLabel = UILabel()
    private let hintLabel = UILabel()
    private let similarityBadge = UILabel()
    private var similarityWidthConstraint: NSLayoutConstraint?
    private var compareSimPages: [Int: [String: Any]] = [:]
    private var compareSimSummary: [String: Any]?
    private let layoutModeButton = UIButton(type: .system)
    private let closeButton = UIButton(type: .system)

    private let containerStack = UIStackView()
    private let leftContainer = UIView()
    private let rightContainer = UIView()
    private let leftImageView = UIImageView()
    private let rightImageView = UIImageView()
    private let leftBadge = UILabel()
    private let rightBadge = UILabel()
    private let leftProgressLabel = UILabel()
    private let rightProgressLabel = UILabel()
    private let emptyLeftLabel = UILabel()

    private let bottomBar = UIView()
    private let prevButton = UIButton(type: .system)
    private let nextButton = UIButton(type: .system)
    private var horizontalContainerHeightConstraints: [NSLayoutConstraint] = []
    private var pageLoadGeneration = 0
    private var activePageRequests: [ImageLoadRequest] = []
    private var pageLoadsRemaining = 0
    private var comparePrefetchQueue: [String] = []
    private var comparePrefetchIndex = 0
    private var activeComparePrefetchRequest: ImageLoadRequest?

    /// 对比排布模式：水平左右并排 vs 垂直上下堆叠
    private var isHorizontalLayout: Bool = false

    init(entry: OnlineWorkEntry, initialIndex: Int = 0) {
        self.entry = entry
        self.currentIndex = max(0, min(initialIndex, max(0, entry.images.count - 1)))
        super.init(nibName: nil, bundle: nil)
    }

    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    override var preferredStatusBarStyle: UIStatusBarStyle { .lightContent }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = .black
        setupUI()
        setupGestures()
        loadPage(currentIndex)
        fetchOfflineCompareSimilarity()
    }

    override func viewDidLayoutSubviews() {
        super.viewDidLayoutSubviews()
        updateProgressLabelPositions()
    }

    private func setupUI() {
        let hasSimilarity = entry.maxSimilarity > 0
        let moduleBackground = UIColor(white: 0.22, alpha: 0.8)
        let moduleCornerRadius: CGFloat = 8
        let moduleFont = UIFont.systemFont(ofSize: 12, weight: .semibold)
        // Keep the title and mode chip equal while leaving room for the status badge and close control.
        let topBarWidth = view.bounds.width > 0 ? view.bounds.width : UIScreen.main.bounds.width
        let fixedTopBarWidth: CGFloat = 80 // side insets + close button + three gaps
        let minimumModuleWidth: CGFloat = 64
        let similarityWidth = hasSimilarity
            ? min(92, max(60, topBarWidth - fixedTopBarWidth - 2 * minimumModuleWidth))
            : 0
        let moduleWidth = min(92, max(minimumModuleWidth, (topBarWidth - fixedTopBarWidth - similarityWidth) / 2))
        // 顶部导航栏
        topBar.translatesAutoresizingMaskIntoConstraints = false
        topBar.backgroundColor = UIColor.black.withAlphaComponent(0.65)
        view.addSubview(topBar)

        titleLabel.translatesAutoresizingMaskIntoConstraints = false
        titleLabel.text = "对比视图"
        titleLabel.textColor = .white
        titleLabel.font = moduleFont
        titleLabel.textAlignment = .center
        titleLabel.backgroundColor = moduleBackground
        titleLabel.layer.cornerRadius = moduleCornerRadius
        titleLabel.clipsToBounds = true
        topBar.addSubview(titleLabel)

        similarityBadge.translatesAutoresizingMaskIntoConstraints = false
        if hasSimilarity {
            let pct = Int(round(entry.maxSimilarity * 100))
            similarityBadge.text = "相似度 \(pct)%"
        } else {
            similarityBadge.text = nil
        }
        similarityBadge.isHidden = !hasSimilarity
        similarityBadge.font = .systemFont(ofSize: 12, weight: .semibold)
        similarityBadge.textColor = UIColor(red: 0.35, green: 0.95, blue: 0.55, alpha: 1.0)
        similarityBadge.backgroundColor = UIColor(red: 0.06, green: 0.35, blue: 0.18, alpha: 0.8)
        similarityBadge.textAlignment = .center
        similarityBadge.layer.cornerRadius = 8
        similarityBadge.clipsToBounds = true
        similarityBadge.isUserInteractionEnabled = true
        similarityBadge.addGestureRecognizer(UITapGestureRecognizer(target: self, action: #selector(similarityBadgeTapped)))
        topBar.addSubview(similarityBadge)

        layoutModeButton.translatesAutoresizingMaskIntoConstraints = false
        layoutModeButton.setTitle("上下同框", for: .normal)
        layoutModeButton.titleLabel?.font = moduleFont
        layoutModeButton.setTitleColor(.white, for: .normal)
        layoutModeButton.backgroundColor = moduleBackground
        layoutModeButton.layer.cornerRadius = moduleCornerRadius
        layoutModeButton.contentHorizontalAlignment = .center
        layoutModeButton.contentVerticalAlignment = .center
        layoutModeButton.contentEdgeInsets = UIEdgeInsets(top: 0, left: 10, bottom: 0, right: 10)
        layoutModeButton.addTarget(self, action: #selector(toggleLayoutMode), for: .touchUpInside)
        topBar.addSubview(layoutModeButton)

        closeButton.translatesAutoresizingMaskIntoConstraints = false
        closeButton.setTitle("×", for: .normal)
        closeButton.setTitleColor(.white, for: .normal)
        closeButton.titleLabel?.font = .systemFont(ofSize: 16, weight: .bold)
        closeButton.backgroundColor = UIColor(white: 0.22, alpha: 0.8)
        closeButton.layer.cornerRadius = 16
        closeButton.contentEdgeInsets = .zero
        closeButton.contentHorizontalAlignment = .center
        closeButton.contentVerticalAlignment = .center
        closeButton.titleLabel?.textAlignment = .center
        closeButton.addTarget(self, action: #selector(closeTapped), for: .touchUpInside)
        topBar.addSubview(closeButton)

        // 底部控制栏
        bottomBar.translatesAutoresizingMaskIntoConstraints = false
        bottomBar.backgroundColor = UIColor.black.withAlphaComponent(0.65)
        view.addSubview(bottomBar)

        pageLabel.translatesAutoresizingMaskIntoConstraints = false
        pageLabel.textAlignment = .center
        pageLabel.textColor = .white
        pageLabel.font = .systemFont(ofSize: 13, weight: .bold)
        bottomBar.addSubview(pageLabel)

        prevButton.translatesAutoresizingMaskIntoConstraints = false
        prevButton.setTitle("‹", for: .normal)
        prevButton.setTitleColor(.white, for: .normal)
        prevButton.titleLabel?.font = .systemFont(ofSize: 22, weight: .bold)
        prevButton.backgroundColor = UIColor(white: 0.22, alpha: 0.8)
        prevButton.layer.cornerRadius = 16
        prevButton.addTarget(self, action: #selector(prevPage), for: .touchUpInside)
        bottomBar.addSubview(prevButton)

        nextButton.translatesAutoresizingMaskIntoConstraints = false
        nextButton.setTitle("›", for: .normal)
        nextButton.setTitleColor(.white, for: .normal)
        nextButton.titleLabel?.font = .systemFont(ofSize: 22, weight: .bold)
        nextButton.backgroundColor = UIColor(white: 0.22, alpha: 0.8)
        nextButton.layer.cornerRadius = 16
        nextButton.addTarget(self, action: #selector(nextPage), for: .touchUpInside)
        bottomBar.addSubview(nextButton)

        // 中间主对比区域
        containerStack.translatesAutoresizingMaskIntoConstraints = false
        containerStack.axis = .vertical
        containerStack.spacing = 8
        containerStack.distribution = .fillEqually
        containerStack.alignment = .fill
        view.addSubview(containerStack)

        setupImageViewContainer(
            container: leftContainer, imageView: leftImageView,
            badge: leftBadge, badgeText: "素材", badgeBg: UIColor.black.withAlphaComponent(0.72),
            progressLabel: leftProgressLabel
        )
        emptyLeftLabel.text = "该页未关联素材\n或原图已删除"
        emptyLeftLabel.textColor = .lightGray
        emptyLeftLabel.font = .systemFont(ofSize: 13)
        emptyLeftLabel.textAlignment = .center
        emptyLeftLabel.numberOfLines = 2
        emptyLeftLabel.translatesAutoresizingMaskIntoConstraints = false
        leftContainer.addSubview(emptyLeftLabel)
        NSLayoutConstraint.activate([
            emptyLeftLabel.centerXAnchor.constraint(equalTo: leftContainer.centerXAnchor),
            emptyLeftLabel.centerYAnchor.constraint(equalTo: leftContainer.centerYAnchor)
        ])

        setupImageViewContainer(
            container: rightContainer, imageView: rightImageView,
            badge: rightBadge, badgeText: "成品", badgeBg: UIColor(red: 0.06, green: 0.52, blue: 0.34, alpha: 0.88),
            progressLabel: rightProgressLabel
        )

        containerStack.addArrangedSubview(leftContainer)
        containerStack.addArrangedSubview(rightContainer)
        // 横向模式下 UIStackView 的 arrangedSubview 没有固有高度，旧实现只改 axis，
        // 结果两个容器会被压到顶部。给每个容器一个稳定的纵横比，切换后居中显示。
        horizontalContainerHeightConstraints = [
            leftContainer.heightAnchor.constraint(equalTo: leftContainer.widthAnchor, multiplier: 1.18),
            rightContainer.heightAnchor.constraint(equalTo: rightContainer.widthAnchor, multiplier: 1.18)
        ]

        let simWidthConstraint = similarityBadge.widthAnchor.constraint(equalToConstant: similarityWidth)
        self.similarityWidthConstraint = simWidthConstraint

        NSLayoutConstraint.activate([
            topBar.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor),
            topBar.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            topBar.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            topBar.heightAnchor.constraint(equalToConstant: 44),

            closeButton.trailingAnchor.constraint(equalTo: topBar.trailingAnchor, constant: -12),
            closeButton.centerYAnchor.constraint(equalTo: topBar.centerYAnchor),
            closeButton.widthAnchor.constraint(equalToConstant: 32),
            closeButton.heightAnchor.constraint(equalToConstant: 32),

            layoutModeButton.trailingAnchor.constraint(equalTo: closeButton.leadingAnchor, constant: -8),
            layoutModeButton.centerYAnchor.constraint(equalTo: topBar.centerYAnchor),
            layoutModeButton.widthAnchor.constraint(equalToConstant: moduleWidth),
            layoutModeButton.heightAnchor.constraint(equalToConstant: 32),

            similarityBadge.trailingAnchor.constraint(equalTo: layoutModeButton.leadingAnchor, constant: -8),
            similarityBadge.centerYAnchor.constraint(equalTo: topBar.centerYAnchor),
            simWidthConstraint,
            similarityBadge.heightAnchor.constraint(equalToConstant: 32),

            titleLabel.leadingAnchor.constraint(equalTo: topBar.leadingAnchor, constant: 12),
            titleLabel.centerYAnchor.constraint(equalTo: topBar.centerYAnchor),
            titleLabel.widthAnchor.constraint(equalToConstant: moduleWidth),
            titleLabel.heightAnchor.constraint(equalToConstant: 32),

            bottomBar.bottomAnchor.constraint(equalTo: view.safeAreaLayoutGuide.bottomAnchor),
            bottomBar.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            bottomBar.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            bottomBar.heightAnchor.constraint(equalToConstant: 52),

            pageLabel.centerXAnchor.constraint(equalTo: bottomBar.centerXAnchor),
            pageLabel.topAnchor.constraint(equalTo: bottomBar.topAnchor, constant: 5),

            prevButton.trailingAnchor.constraint(equalTo: pageLabel.leadingAnchor, constant: -16),
            prevButton.centerYAnchor.constraint(equalTo: pageLabel.centerYAnchor),
            prevButton.widthAnchor.constraint(equalToConstant: 32),
            prevButton.heightAnchor.constraint(equalToConstant: 32),

            nextButton.leadingAnchor.constraint(equalTo: pageLabel.trailingAnchor, constant: 16),
            nextButton.centerYAnchor.constraint(equalTo: pageLabel.centerYAnchor),
            nextButton.widthAnchor.constraint(equalToConstant: 32),
            nextButton.heightAnchor.constraint(equalToConstant: 32),

            containerStack.topAnchor.constraint(equalTo: topBar.bottomAnchor, constant: 6),
            containerStack.leadingAnchor.constraint(equalTo: view.leadingAnchor, constant: 8),
            containerStack.trailingAnchor.constraint(equalTo: view.trailingAnchor, constant: -8),
            containerStack.bottomAnchor.constraint(equalTo: bottomBar.topAnchor, constant: -6)
        ])
    }

    private func setupImageViewContainer(
        container: UIView, imageView: UIImageView,
        badge: UILabel, badgeText: String, badgeBg: UIColor,
        progressLabel: UILabel
    ) {
        container.translatesAutoresizingMaskIntoConstraints = false
        container.backgroundColor = .black
        container.layer.cornerRadius = 0
        container.layer.borderWidth = 0
        container.clipsToBounds = true

        imageView.translatesAutoresizingMaskIntoConstraints = false
        imageView.contentMode = .scaleAspectFit
        imageView.clipsToBounds = true
        container.addSubview(imageView)

        badge.translatesAutoresizingMaskIntoConstraints = true
        badge.text = badgeText
        badge.font = .systemFont(ofSize: 10.5, weight: .bold)
        badge.textColor = badgeText == "成品"
            ? UIColor(red: 0.35, green: 0.95, blue: 0.55, alpha: 1)
            : UIColor(white: 0.82, alpha: 1)
        badge.backgroundColor = .clear
        badge.textAlignment = .center
        badge.layer.cornerRadius = 4
        badge.clipsToBounds = true
        badge.isHidden = true
        container.addSubview(badge)

        progressLabel.translatesAutoresizingMaskIntoConstraints = true
        progressLabel.font = .systemFont(ofSize: 10, weight: .medium)
        progressLabel.textColor = UIColor(white: 0.9, alpha: 1)
        progressLabel.backgroundColor = UIColor.black.withAlphaComponent(0.68)
        progressLabel.textAlignment = .center
        progressLabel.numberOfLines = 1
        progressLabel.lineBreakMode = .byTruncatingTail
        progressLabel.adjustsFontSizeToFitWidth = true
        progressLabel.minimumScaleFactor = 0.65
        progressLabel.layer.cornerRadius = 4
        progressLabel.clipsToBounds = true
        progressLabel.isHidden = true
        container.addSubview(progressLabel)

        NSLayoutConstraint.activate([
            imageView.topAnchor.constraint(equalTo: container.topAnchor),
            imageView.leadingAnchor.constraint(equalTo: container.leadingAnchor),
            imageView.trailingAnchor.constraint(equalTo: container.trailingAnchor),
            imageView.bottomAnchor.constraint(equalTo: container.bottomAnchor)
        ])
    }

    private func updateProgressLabelPositions() {
        positionProgressLabel(leftProgressLabel, over: leftImageView)
        positionProgressLabel(rightProgressLabel, over: rightImageView)
        positionBadgeLabel(leftBadge, over: leftImageView)
        positionBadgeLabel(rightBadge, over: rightImageView)
    }

    private func positionProgressLabel(_ label: UILabel, over imageView: UIImageView) {
        positionOverlayLabel(label, over: imageView, minimumWidth: 58, height: 20, horizontalPadding: 12)
    }

    private func positionBadgeLabel(_ label: UILabel, over imageView: UIImageView) {
        positionOverlayLabel(label, over: imageView, minimumWidth: 38, height: 22, horizontalPadding: 0)
    }

    private func positionOverlayLabel(
        _ label: UILabel, over imageView: UIImageView,
        minimumWidth: CGFloat, height: CGFloat, horizontalPadding: CGFloat
    ) {
        guard !label.isHidden else { return }
        let bounds = imageView.bounds
        guard bounds.width > 0, bounds.height > 0 else { return }

        var visibleImageRect = bounds
        if let image = imageView.image, image.size.width > 0, image.size.height > 0 {
            let imageAspect = image.size.width / image.size.height
            let paneAspect = bounds.width / bounds.height
            if imageAspect > paneAspect {
                let fittedHeight = bounds.width / imageAspect
                visibleImageRect = CGRect(
                    x: bounds.minX,
                    y: bounds.midY - fittedHeight / 2,
                    width: bounds.width,
                    height: fittedHeight
                )
            } else {
                let fittedWidth = bounds.height * imageAspect
                visibleImageRect = CGRect(
                    x: bounds.midX - fittedWidth / 2,
                    y: bounds.minY,
                    width: fittedWidth,
                    height: bounds.height
                )
            }
        }

        let inset: CGFloat = 4
        let availableWidth = max(0, visibleImageRect.width - inset * 2)
        let fittingSize = label.sizeThatFits(CGSize(width: availableWidth, height: height))
        let labelWidth = min(max(minimumWidth, fittingSize.width + horizontalPadding), availableWidth)
        let labelHeight = min(height, max(0, visibleImageRect.height - inset * 2))
        guard labelWidth > 0, labelHeight > 0 else { return }
        let imageRectInContainer = visibleImageRect.offsetBy(dx: imageView.frame.minX, dy: imageView.frame.minY)
        label.frame = CGRect(
            x: imageRectInContainer.maxX - labelWidth - inset,
            y: imageRectInContainer.maxY - labelHeight - inset,
            width: labelWidth,
            height: labelHeight
        )
    }

    private func setupGestures() {
        let swipeLeft = UISwipeGestureRecognizer(target: self, action: #selector(nextPage))
        swipeLeft.direction = .left
        view.addGestureRecognizer(swipeLeft)

        let swipeRight = UISwipeGestureRecognizer(target: self, action: #selector(prevPage))
        swipeRight.direction = .right
        view.addGestureRecognizer(swipeRight)

        // 2026-10-22 / T14 对比视图点图进各自对应整套大图模式：
        // 点左/上素材进原素材整套大图，点右/下成品进成品整套大图；关闭后回到当前对比页与排布状态
        let tapLeft = UITapGestureRecognizer(target: self, action: #selector(openSourceBigImageMode))
        leftContainer.addGestureRecognizer(tapLeft)
        let tapRight = UITapGestureRecognizer(target: self, action: #selector(openOutputBigImageMode))
        rightContainer.addGestureRecognizer(tapRight)
    }

    /// 打开原素材整套全屏大图（只读浏览，从当前页对应素材开始左右滑动）；无素材则提示
    @objc private func openSourceBigImageMode() {
        var validSources: [String] = []
        var mappedIndex = 0
        for (idx, src) in entry.sourceImages.enumerated() {
            let trimmed = src.trimmingCharacters(in: .whitespacesAndNewlines)
            if trimmed.isEmpty { continue }
            if idx == currentIndex {
                mappedIndex = validSources.count
            }
            validSources.append(trimmed)
        }
        guard !validSources.isEmpty else {
            let alert = UIAlertController(title: "暂无原素材", message: "该作品暂无可放大浏览的原素材", preferredStyle: .alert)
            alert.addAction(UIAlertAction(title: "知道了", style: .default))
            present(alert, animated: true)
            return
        }
        let vc = OnlineImagePreviewController(
            entry: entry,
            initialIndex: mappedIndex,
            initialImage: leftImageView.image,
            customImages: validSources,
            isSourceMode: true
        )
        vc.modalPresentationStyle = .fullScreen
        vc.modalTransitionStyle = .crossDissolve
        present(vc, animated: true)
    }

    /// 在当前页打开成品整套全屏大图，右图当前画面做 0ms 占位；关闭大图即回到对比模式
    @objc private func openOutputBigImageMode() {
        let vc = OnlineImagePreviewController(entry: entry, initialIndex: currentIndex, initialImage: rightImageView.image)
        vc.modalPresentationStyle = .fullScreen
        vc.modalTransitionStyle = .crossDissolve
        vc.onImageReplaced = { [weak self] wid, updatedImages in
            guard let self = self else { return }
            self.entry = OnlineWorkEntry(
                id: self.entry.id,
                title: self.entry.title,
                destination: self.entry.destination,
                stage: self.entry.stage,
                useCount: self.entry.useCount,
                maxUses: self.entry.maxUses,
                used: self.entry.used,
                remainingUses: self.entry.remainingUses,
                statusLabel: self.entry.statusLabel,
                images: updatedImages,
                imageCount: updatedImages.count,
                copyText: self.entry.copyText,
                hasCopyText: self.entry.hasCopyText,
                dispatchedTo: self.entry.dispatchedTo,
                updatedAt: self.entry.updatedAt,
                garbage: self.entry.garbage,
                garbageRemark: self.entry.garbageRemark,
                path: self.entry.path,
                firstSharedAtMs: self.entry.firstSharedAtMs,
                expireAtMs: self.entry.expireAtMs,
                lastUsedAtMs: self.entry.lastUsedAtMs,
                originDevice: self.entry.originDevice,
                dispatchedVersions: self.entry.dispatchedVersions,
                season: self.entry.season,
                flowType: self.entry.flowType,
                tags: self.entry.tags, workLabels: self.entry.workLabels,
                sourceImages: self.entry.sourceImages,
                sourceNames: self.entry.sourceNames,
                hasSourceCompare: self.entry.hasSourceCompare,
                maxSimilarity: self.entry.maxSimilarity,
                similarityTag: self.entry.similarityTag,
                videoFilename: self.entry.videoFilename,
                livePhotos: self.entry.livePhotos
            )
            self.loadPage(self.currentIndex)
            self.onImageReplaced?(wid, updatedImages)
        }
        present(vc, animated: true)
    }

    deinit {
        activePageRequests.forEach { $0.cancel() }
        activeComparePrefetchRequest?.cancel()
    }

    private func loadPage(_ pageIndex: Int) {
        guard pageIndex >= 0 && pageIndex < entry.images.count else { return }
        pageLoadGeneration += 1
        let generation = pageLoadGeneration
        activePageRequests.forEach { $0.cancel() }
        activePageRequests.removeAll()
        cancelComparePrefetch()
        pageLoadsRemaining = 0

        currentIndex = pageIndex
        pageLabel.text = "P\(pageIndex + 1) / \(entry.images.count)"
        updateSimilarityBadgeForCurrentPage()
        prevButton.isEnabled = (currentIndex > 0)
        prevButton.alpha = (currentIndex > 0) ? 1.0 : 0.35
        nextButton.isEnabled = (currentIndex < entry.images.count - 1)
        nextButton.alpha = (currentIndex < entry.images.count - 1) ? 1.0 : 0.35

        let outputPath = entry.images[pageIndex]
        let sourcePath = pageIndex < entry.sourceImages.count ? entry.sourceImages[pageIndex] : ""
        let client = OnlineGalleryClient.shared
        rightImageView.image = nil
        leftImageView.image = nil
        leftBadge.isHidden = true
        rightBadge.isHidden = true
        emptyLeftLabel.isHidden = !sourcePath.isEmpty
        rightProgressLabel.isHidden = false
        rightProgressLabel.text = "高清原图加载中 0%"
        leftProgressLabel.isHidden = sourcePath.isEmpty
        leftProgressLabel.text = sourcePath.isEmpty ? nil : "高清原图加载中 0%"

        // 只读取已缓存缩略图作为占位，不发起冷缩略图网络请求，避免与当前页原图争抢连接。
        if let fastCachedOut = client.getFastCachedImage(path: outputPath, workId: entry.id, isThumbnail: true) {
            rightImageView.image = fastCachedOut
        }

        if !sourcePath.isEmpty,
           let fastCachedSrc = client.getFastCachedImage(path: sourcePath, workId: entry.id, isThumbnail: true) {
            leftImageView.image = fastCachedSrc
        }
        updateProgressLabelPositions()

        pageLoadsRemaining = sourcePath.isEmpty ? 1 : 2
        let outputRequest = client.loadImageWithProgress(
            path: outputPath, workId: entry.id, isThumbnail: false,
            onProgress: { [weak self] pct in
                guard let self = self, self.pageLoadGeneration == generation else { return }
                self.rightProgressLabel.isHidden = false
                self.rightProgressLabel.text = "高清原图加载中 \(pct)%"
                self.updateProgressLabelPositions()
            },
            completion: { [weak self] img in
                guard let self = self, self.pageLoadGeneration == generation else { return }
                if let img = img {
                    self.rightImageView.image = img
                    self.rightBadge.isHidden = false
                    self.rightProgressLabel.isHidden = true
                } else {
                    self.rightProgressLabel.text = "原图加载失败"
                }
                self.updateProgressLabelPositions()
                self.finishVisiblePageLoad(generation: generation)
            }
        )
        activePageRequests.append(outputRequest)

        if !sourcePath.isEmpty {
            let sourceRequest = client.loadImageWithProgress(
                path: sourcePath, workId: entry.id, isThumbnail: false,
                onProgress: { [weak self] pct in
                    guard let self = self, self.pageLoadGeneration == generation else { return }
                    self.leftProgressLabel.isHidden = false
                    self.leftProgressLabel.text = "高清原图加载中 \(pct)%"
                    self.updateProgressLabelPositions()
                },
                completion: { [weak self] img in
                    guard let self = self, self.pageLoadGeneration == generation else { return }
                    if let img = img {
                        self.leftImageView.image = img
                        self.emptyLeftLabel.isHidden = true
                        self.leftBadge.isHidden = false
                        self.leftProgressLabel.isHidden = true
                    } else {
                        self.leftProgressLabel.text = "素材原图加载失败"
                        if self.leftImageView.image == nil {
                            self.emptyLeftLabel.isHidden = false
                        }
                    }
                    self.updateProgressLabelPositions()
                    self.finishVisiblePageLoad(generation: generation)
                }
            )
            activePageRequests.append(sourceRequest)
        }
    }

    private func finishVisiblePageLoad(generation: Int) {
        guard generation == pageLoadGeneration else { return }
        pageLoadsRemaining = max(0, pageLoadsRemaining - 1)
        guard pageLoadsRemaining == 0 else { return }
        prepareComparePrefetch(generation: generation)
    }

    private func prepareComparePrefetch(generation: Int) {
        guard generation == pageLoadGeneration else { return }
        cancelComparePrefetch()
        var paths: [String] = []
        for pageIndex in [currentIndex + 1, currentIndex - 1] where entry.images.indices.contains(pageIndex) {
            paths.append(entry.images[pageIndex])
            if pageIndex < entry.sourceImages.count {
                let sourcePath = entry.sourceImages[pageIndex]
                if !sourcePath.isEmpty { paths.append(sourcePath) }
            }
        }
        comparePrefetchQueue = paths
        comparePrefetchIndex = 0
        startNextComparePrefetch(generation: generation)
    }

    private func cancelComparePrefetch() {
        activeComparePrefetchRequest?.cancel()
        activeComparePrefetchRequest = nil
        comparePrefetchQueue.removeAll()
        comparePrefetchIndex = 0
    }

    private func startNextComparePrefetch(generation: Int) {
        guard generation == pageLoadGeneration,
              activeComparePrefetchRequest == nil,
              comparePrefetchIndex < comparePrefetchQueue.count else { return }
        let path = comparePrefetchQueue[comparePrefetchIndex]
        comparePrefetchIndex += 1
        let request = OnlineGalleryClient.shared.loadImage(path: path, workId: entry.id, isThumbnail: true) { [weak self] _ in
            DispatchQueue.main.async {
                guard let self = self, self.pageLoadGeneration == generation else { return }
                self.activeComparePrefetchRequest = nil
                self.startNextComparePrefetch(generation: generation)
            }
        }
        activeComparePrefetchRequest = request
    }

    @objc private func toggleLayoutMode() {
        isHorizontalLayout.toggle()
        containerStack.axis = isHorizontalLayout ? .horizontal : .vertical
        containerStack.alignment = isHorizontalLayout ? .center : .fill
        horizontalContainerHeightConstraints.forEach { $0.isActive = isHorizontalLayout }
        layoutModeButton.setTitle(isHorizontalLayout ? "左右并排" : "上下同框", for: .normal)
        UIView.animate(withDuration: 0.2) { [weak self] in
            self?.view.layoutIfNeeded()
        }
    }

    @objc private func prevPage() {
        if currentIndex > 0 {
            loadPage(currentIndex - 1)
        }
    }

    @objc private func nextPage() {
        if currentIndex < entry.images.count - 1 {
            loadPage(currentIndex + 1)
        }
    }

    private func fetchOfflineCompareSimilarity() {
        OnlineGalleryClient.shared.fetchCompareSimilarity(workId: entry.id) { [weak self] json in
            guard let self = self, let json = json else { return }
            self.compareSimSummary = json
            var mapped: [Int: [String: Any]] = [:]
            if let pages = json["pages"] as? [[String: Any]] {
                for item in pages {
                    if let p = item["page"] as? Int {
                        mapped[p] = item
                    }
                }
            }
            self.compareSimPages = mapped
            self.updateSimilarityBadgeForCurrentPage()
        }
    }

    private func updateSimilarityBadgeForCurrentPage() {
        let pno = currentIndex + 1
        if let pageInfo = compareSimPages[pno] {
            let status = (pageInfo["status"] as? String) ?? ""
            if status == "ok" {
                let bm = (pageInfo["blockMaxSim"] as? Double) ?? 0
                let dh = (pageInfo["dhashSim"] as? Double) ?? 0
                let best = max(bm, dh)
                let pct = Int(round(best * 100))
                let isHigh = (dh >= 0.78 || bm >= 0.85)
                similarityBadge.text = "参考 \(pct)%"
                similarityBadge.textColor = isHigh
                    ? UIColor(red: 1.0, green: 0.78, blue: 0.35, alpha: 1.0)
                    : UIColor(red: 0.35, green: 0.95, blue: 0.55, alpha: 1.0)
                similarityBadge.backgroundColor = isHigh
                    ? UIColor(red: 0.36, green: 0.24, blue: 0.05, alpha: 0.85)
                    : UIColor(red: 0.06, green: 0.35, blue: 0.18, alpha: 0.8)
                similarityBadge.isHidden = false
                similarityWidthConstraint?.constant = 78
                return
            } else if status == "no_source" {
                similarityBadge.text = "无原图"
                similarityBadge.textColor = UIColor(white: 0.8, alpha: 1.0)
                similarityBadge.backgroundColor = UIColor(white: 0.22, alpha: 0.8)
                similarityBadge.isHidden = false
                similarityWidthConstraint?.constant = 64
                return
            }
        }
        if entry.maxSimilarity > 0 {
            let pct = Int(round(entry.maxSimilarity * 100))
            similarityBadge.text = "参考 \(pct)%"
            similarityBadge.isHidden = false
            similarityWidthConstraint?.constant = 78
        }
    }

    @objc private func similarityBadgeTapped() {
        let pno = currentIndex + 1
        var msg = "仅作参考提示，不拦截对比查看、改图或导出。"
        if let item = compareSimPages[pno], (item["status"] as? String) == "ok" {
            let dh = Int(round(((item["dhashSim"] as? Double) ?? 0) * 100))
            let bm = Int(round(((item["blockMaxSim"] as? Double) ?? 0) * 100))
            let hs = Int(round(((item["histSim"] as? Double) ?? 0) * 100))
            let lbl = (item["advisoryLabel"] as? String) ?? "仅作参考"
            msg = "P\(pno) 离线感知参考：\(lbl)\n• 局部块最高相似度：\(bm)%\n• 整体结构相似度：\(dh)%\n• 色彩分布相似度：\(hs)%\n\n注：仅供审阅参考，不替代授权核验。"
        } else if let note = compareSimSummary?["advisoryNote"] as? String, !note.isEmpty {
            msg = note
        }
        let alert = UIAlertController(title: "素材与成品相似度参考", message: msg, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "知道了", style: .default))
        present(alert, animated: true)
    }

    @objc private func closeTapped() {
        dismiss(animated: true)
    }
}

// MARK: - T16 Level-2: AI 修改图片快捷输入与预设面板

final class OnlineAiEditSheetController: UIViewController, UITextViewDelegate {
    private let workId: String
    private let workTitle: String
    private let pageIndex: Int
    private let activeImageToken: String
    private let previewImage: UIImage?
    var onImageReplaced: ((String) -> Void)?
    var onConfirmedImage: ((UIImage) -> Void)?

    private let dimArea = UIControl()
    private let previewView = UIImageView()
    private let sheetCard = UIView()
    private let routeLabel = UILabel()
    private let retryConnectButton = UIButton(type: .system)
    private let chipsStack = UIStackView()
    private let promptTextView = UITextView()
    private let placeholderLabel = UILabel()
    private let instantButton = UIButton(type: .system)
    private let sendButton = UIButton(type: .system)
    private var sheetBottomConstraint: NSLayoutConstraint?

    private var presets: [[String: Any]] = []
    private var selectedPrompts: [String] = []
    private var instantSend: Bool = false

    init(workId: String, workTitle: String, pageIndex: Int, activeImageToken: String, previewImage: UIImage?) {
        self.workId = workId
        self.workTitle = workTitle
        self.pageIndex = pageIndex
        self.activeImageToken = activeImageToken
        self.previewImage = previewImage
        super.init(nibName: nil, bundle: nil)
    }

    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    deinit {
        NotificationCenter.default.removeObserver(self)
    }

    override var preferredStatusBarStyle: UIStatusBarStyle { .lightContent }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = UIColor(red: 12/255, green: 12/255, blue: 14/255, alpha: 0.96)
        if #available(iOS 13.0, *) { overrideUserInterfaceStyle = .dark }
        setupLayout()
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(handleKeyboardFrame(_:)),
            name: UIResponder.keyboardWillChangeFrameNotification,
            object: nil
        )
        loadPreviewFallbackIfNeeded()
        loadPresets()
    }

    private func loadPreviewFallbackIfNeeded() {
        guard !activeImageToken.isEmpty else { return }
        let hasSharpPreview: Bool = {
            guard let img = previewImage else { return false }
            let maxSide = max(img.size.width * img.scale, img.size.height * img.scale)
            return maxSide >= 800
        }()
        if hasSharpPreview { return }
        if previewView.image == nil,
           let fast = OnlineGalleryClient.shared.getFastCachedImage(path: activeImageToken, workId: workId, isThumbnail: true) {
            previewView.image = fast
        }
        OnlineGalleryClient.shared.loadImage(path: activeImageToken, workId: workId, isThumbnail: false) { [weak self] img in
            if let img = img { self?.previewView.image = img }
        }
    }

    @objc private func handleKeyboardFrame(_ note: Notification) {
        guard let info = note.userInfo,
              let endFrame = info[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect else { return }
        let overlap = max(0, view.bounds.maxY - endFrame.origin.y)
        sheetBottomConstraint?.constant = -overlap
        UIView.animate(withDuration: 0.22) { [weak self] in
            self?.view.layoutIfNeeded()
        }
    }

    private func setupLayout() {
        dimArea.translatesAutoresizingMaskIntoConstraints = false
        dimArea.addTarget(self, action: #selector(dismissTapped), for: .touchUpInside)
        view.addSubview(dimArea)

        previewView.image = previewImage
        previewView.contentMode = .scaleAspectFit
        previewView.layer.cornerRadius = 14
        previewView.clipsToBounds = true
        previewView.translatesAutoresizingMaskIntoConstraints = false
        previewView.isUserInteractionEnabled = false
        dimArea.addSubview(previewView)

        sheetCard.backgroundColor = UIColor(red: 28/255, green: 28/255, blue: 30/255, alpha: 1.0)
        sheetCard.layer.cornerRadius = 22
        if #available(iOS 11.0, *) {
            sheetCard.layer.maskedCorners = [.layerMinXMinYCorner, .layerMaxXMinYCorner]
        }
        sheetCard.clipsToBounds = true
        sheetCard.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(sheetCard)

        let handle = UIView()
        handle.backgroundColor = UIColor(white: 0.45, alpha: 1.0)
        handle.layer.cornerRadius = 2
        handle.translatesAutoresizingMaskIntoConstraints = false
        sheetCard.addSubview(handle)

        let titleLbl = UILabel()
        titleLbl.text = "✦ AI 修改图片"
        titleLbl.font = .systemFont(ofSize: 15, weight: .bold)
        titleLbl.textColor = .white
        titleLbl.translatesAutoresizingMaskIntoConstraints = false
        sheetCard.addSubview(titleLbl)

        let expandBtn = UIButton(type: .system)
        expandBtn.setTitle("↗ 对话", for: .normal)
        expandBtn.setTitleColor(UIColor(red: 141/255, green: 186/255, blue: 255/255, alpha: 1.0), for: .normal)
        expandBtn.titleLabel?.font = .systemFont(ofSize: 12, weight: .semibold)
        expandBtn.backgroundColor = UIColor(red: 44/255, green: 44/255, blue: 48/255, alpha: 1.0)
        expandBtn.layer.cornerRadius = 10
        expandBtn.contentEdgeInsets = UIEdgeInsets(top: 0, left: 10, bottom: 0, right: 10)
        expandBtn.translatesAutoresizingMaskIntoConstraints = false
        expandBtn.addTarget(self, action: #selector(expandChatTapped), for: .touchUpInside)
        sheetCard.addSubview(expandBtn)

        routeLabel.text = "GPT Image · 探测本机路由中… · P\(pageIndex)"
        routeLabel.font = .systemFont(ofSize: 11)
        routeLabel.textColor = UIColor(white: 0.68, alpha: 1.0)
        routeLabel.translatesAutoresizingMaskIntoConstraints = false
        sheetCard.addSubview(routeLabel)

        retryConnectButton.setTitle("重试连接", for: .normal)
        retryConnectButton.setTitleColor(UIColor(red: 141/255, green: 186/255, blue: 255/255, alpha: 1.0), for: .normal)
        retryConnectButton.titleLabel?.font = .systemFont(ofSize: 11, weight: .semibold)
        retryConnectButton.backgroundColor = UIColor(red: 44/255, green: 44/255, blue: 48/255, alpha: 1.0)
        retryConnectButton.layer.cornerRadius = 8
        retryConnectButton.contentEdgeInsets = UIEdgeInsets(top: 2, left: 8, bottom: 2, right: 8)
        retryConnectButton.isHidden = true
        retryConnectButton.translatesAutoresizingMaskIntoConstraints = false
        retryConnectButton.addTarget(self, action: #selector(retryConnectTapped), for: .touchUpInside)
        sheetCard.addSubview(retryConnectButton)

        let chipScroll = UIScrollView()
        chipScroll.showsHorizontalScrollIndicator = false
        chipScroll.translatesAutoresizingMaskIntoConstraints = false
        sheetCard.addSubview(chipScroll)

        chipsStack.axis = .horizontal
        chipsStack.spacing = 8
        chipsStack.alignment = .center
        chipsStack.translatesAutoresizingMaskIntoConstraints = false
        chipScroll.addSubview(chipsStack)

        promptTextView.backgroundColor = UIColor(red: 42/255, green: 42/255, blue: 46/255, alpha: 1.0)
        promptTextView.textColor = .white
        promptTextView.font = .systemFont(ofSize: 14)
        promptTextView.isEditable = true
        promptTextView.isSelectable = true
        promptTextView.layer.cornerRadius = 12
        promptTextView.textContainerInset = UIEdgeInsets(top: 10, left: 10, bottom: 10, right: 10)
        promptTextView.keyboardAppearance = .dark
        promptTextView.delegate = self
        promptTextView.translatesAutoresizingMaskIntoConstraints = false
        let focusTap = UITapGestureRecognizer(target: self, action: #selector(focusPromptInput))
        focusTap.cancelsTouchesInView = false
        promptTextView.addGestureRecognizer(focusTap)
        sheetCard.addSubview(promptTextView)

        placeholderLabel.text = "输入修改要求，或点选上方预设…"
        placeholderLabel.font = .systemFont(ofSize: 14)
        placeholderLabel.textColor = UIColor(white: 0.55, alpha: 1.0)
        placeholderLabel.translatesAutoresizingMaskIntoConstraints = false
        sheetCard.addSubview(placeholderLabel)

        instantButton.setTitle("默认单张 · 点击填入", for: .normal)
        instantButton.setTitleColor(UIColor(red: 227/255, green: 188/255, blue: 121/255, alpha: 1.0), for: .normal)
        instantButton.titleLabel?.font = .systemFont(ofSize: 11, weight: .semibold)
        instantButton.backgroundColor = UIColor(red: 44/255, green: 44/255, blue: 48/255, alpha: 1.0)
        instantButton.layer.cornerRadius = 10
        instantButton.contentEdgeInsets = UIEdgeInsets(top: 0, left: 10, bottom: 0, right: 10)
        instantButton.translatesAutoresizingMaskIntoConstraints = false
        instantButton.addTarget(self, action: #selector(toggleInstantTapped), for: .touchUpInside)
        sheetCard.addSubview(instantButton)

        sendButton.setTitle("发送 ↑", for: .normal)
        sendButton.setTitleColor(.white, for: .normal)
        sendButton.titleLabel?.font = .systemFont(ofSize: 13, weight: .bold)
        sendButton.backgroundColor = UIColor(red: 49/255, green: 123/255, blue: 229/255, alpha: 1.0)
        sendButton.layer.cornerRadius = 12
        sendButton.translatesAutoresizingMaskIntoConstraints = false
        sendButton.addTarget(self, action: #selector(sendTapped), for: .touchUpInside)
        sheetCard.addSubview(sendButton)

        let sheetBottom = sheetCard.bottomAnchor.constraint(equalTo: view.bottomAnchor)
        self.sheetBottomConstraint = sheetBottom

        NSLayoutConstraint.activate([
            dimArea.topAnchor.constraint(equalTo: view.topAnchor),
            dimArea.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            dimArea.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            dimArea.bottomAnchor.constraint(equalTo: sheetCard.topAnchor),

            previewView.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor, constant: 20),
            previewView.leadingAnchor.constraint(equalTo: dimArea.leadingAnchor, constant: 28),
            previewView.trailingAnchor.constraint(equalTo: dimArea.trailingAnchor, constant: -28),
            previewView.bottomAnchor.constraint(equalTo: dimArea.bottomAnchor, constant: -18),
            previewView.heightAnchor.constraint(greaterThanOrEqualToConstant: 80),

            sheetCard.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            sheetCard.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            sheetBottom,

            handle.topAnchor.constraint(equalTo: sheetCard.topAnchor, constant: 10),
            handle.centerXAnchor.constraint(equalTo: sheetCard.centerXAnchor),
            handle.widthAnchor.constraint(equalToConstant: 36),
            handle.heightAnchor.constraint(equalToConstant: 4),

            titleLbl.topAnchor.constraint(equalTo: handle.bottomAnchor, constant: 12),
            titleLbl.leadingAnchor.constraint(equalTo: sheetCard.leadingAnchor, constant: 16),

            expandBtn.centerYAnchor.constraint(equalTo: titleLbl.centerYAnchor),
            expandBtn.trailingAnchor.constraint(equalTo: sheetCard.trailingAnchor, constant: -16),
            expandBtn.heightAnchor.constraint(equalToConstant: 30),

            routeLabel.topAnchor.constraint(equalTo: titleLbl.bottomAnchor, constant: 6),
            routeLabel.leadingAnchor.constraint(equalTo: sheetCard.leadingAnchor, constant: 16),
            routeLabel.trailingAnchor.constraint(lessThanOrEqualTo: retryConnectButton.leadingAnchor, constant: -8),

            retryConnectButton.centerYAnchor.constraint(equalTo: routeLabel.centerYAnchor),
            retryConnectButton.trailingAnchor.constraint(equalTo: sheetCard.trailingAnchor, constant: -16),
            retryConnectButton.heightAnchor.constraint(equalToConstant: 24),

            chipScroll.topAnchor.constraint(equalTo: routeLabel.bottomAnchor, constant: 10),
            chipScroll.leadingAnchor.constraint(equalTo: sheetCard.leadingAnchor, constant: 16),
            chipScroll.trailingAnchor.constraint(equalTo: sheetCard.trailingAnchor, constant: -16),
            chipScroll.heightAnchor.constraint(equalToConstant: 36),

            chipsStack.topAnchor.constraint(equalTo: chipScroll.topAnchor),
            chipsStack.leadingAnchor.constraint(equalTo: chipScroll.leadingAnchor),
            chipsStack.trailingAnchor.constraint(equalTo: chipScroll.trailingAnchor),
            chipsStack.bottomAnchor.constraint(equalTo: chipScroll.bottomAnchor),
            chipsStack.heightAnchor.constraint(equalTo: chipScroll.heightAnchor),

            promptTextView.topAnchor.constraint(equalTo: chipScroll.bottomAnchor, constant: 10),
            promptTextView.leadingAnchor.constraint(equalTo: sheetCard.leadingAnchor, constant: 16),
            promptTextView.trailingAnchor.constraint(equalTo: sheetCard.trailingAnchor, constant: -16),
            promptTextView.heightAnchor.constraint(equalToConstant: 86),

            placeholderLabel.topAnchor.constraint(equalTo: promptTextView.topAnchor, constant: 10),
            placeholderLabel.leadingAnchor.constraint(equalTo: promptTextView.leadingAnchor, constant: 15),

            instantButton.topAnchor.constraint(equalTo: promptTextView.bottomAnchor, constant: 10),
            instantButton.leadingAnchor.constraint(equalTo: sheetCard.leadingAnchor, constant: 16),
            instantButton.heightAnchor.constraint(equalToConstant: 34),
            instantButton.bottomAnchor.constraint(equalTo: sheetCard.safeAreaLayoutGuide.bottomAnchor, constant: -16),

            sendButton.centerYAnchor.constraint(equalTo: instantButton.centerYAnchor),
            sendButton.leadingAnchor.constraint(greaterThanOrEqualTo: instantButton.trailingAnchor, constant: 10),
            sendButton.trailingAnchor.constraint(equalTo: sheetCard.trailingAnchor, constant: -16),
            sendButton.widthAnchor.constraint(equalToConstant: 92),
            sendButton.heightAnchor.constraint(equalToConstant: 36)
        ])
    }

    func textViewDidChange(_ textView: UITextView) {
        placeholderLabel.isHidden = !textView.text.isEmpty
    }

    @objc private func focusPromptInput() {
        promptTextView.becomeFirstResponder()
    }

    @objc private func retryConnectTapped() {
        retryConnectButton.isHidden = true
        routeLabel.text = "正在重新探测电脑改图服务… · P\(pageIndex)"
        loadPresets()
    }

    private func loadPresets() {
        OnlineGalleryClient.shared.fetchAiEditPresetsResult { [weak self] json, err in
            guard let self = self, let json = json else {
                let reason = (err?.isEmpty == false) ? err! : "无法连接电脑改图服务（请确认电脑在同一 Wi-Fi）"
                self?.routeLabel.text = "\(reason) · P\(self?.pageIndex ?? 1)"
                self?.retryConnectButton.isHidden = false
                return
            }
            self.retryConnectButton.isHidden = true
            self.presets = (json["presets"] as? [[String: Any]]) ?? []
            self.instantSend = (json["instantSend"] as? Bool) ?? false
            self.instantButton.setTitle(self.instantSend ? "默认单张 · 单键直发 ✓" : "默认单张 · 点击填入", for: .normal)
            if let gw = json["gateway"] as? [String: Any], (gw["online"] as? Bool) == true {
                let route = (gw["route"] as? String) ?? "Magpie"
                self.routeLabel.text = "GPT Image · \(route) · P\(self.pageIndex)"
            } else {
                self.routeLabel.text = "本机网关离线 · P\(self.pageIndex)"
            }
            self.rebuildChips()
        }
    }

    private func rebuildChips() {
        chipsStack.arrangedSubviews.forEach {
            chipsStack.removeArrangedSubview($0)
            $0.removeFromSuperview()
        }
        for (idx, item) in presets.enumerated() {
            let label = (item["label"] as? String) ?? ""
            let prompt = (item["prompt"] as? String) ?? ""
            let isCustom = (item["custom"] as? Bool) ?? false
            let active = selectedPrompts.contains(prompt)

            let chip = UIButton(type: .system)
            chip.tag = idx
            chip.setTitle(label, for: .normal)
            chip.setTitleColor(active ? UIColor(red: 184/255, green: 213/255, blue: 255/255, alpha: 1.0) : UIColor(white: 0.92, alpha: 1.0), for: .normal)
            chip.titleLabel?.font = .systemFont(ofSize: 12, weight: .medium)
            chip.backgroundColor = active ? UIColor(red: 37/255, green: 74/255, blue: 117/255, alpha: 1.0) : UIColor(red: 48/255, green: 48/255, blue: 52/255, alpha: 1.0)
            chip.layer.cornerRadius = 10
            chip.contentEdgeInsets = UIEdgeInsets(top: 0, left: 12, bottom: 0, right: 12)
            chip.addTarget(self, action: #selector(presetChipTapped(_:)), for: .touchUpInside)
            if isCustom {
                let lp = UILongPressGestureRecognizer(target: self, action: #selector(presetChipLongPressed(_:)))
                chip.addGestureRecognizer(lp)
            }
            chipsStack.addArrangedSubview(chip)
        }
        let addBtn = UIButton(type: .system)
        addBtn.setTitle("+ 自定义", for: .normal)
        addBtn.setTitleColor(UIColor(red: 141/255, green: 186/255, blue: 255/255, alpha: 1.0), for: .normal)
        addBtn.titleLabel?.font = .systemFont(ofSize: 12, weight: .semibold)
        addBtn.backgroundColor = UIColor(red: 38/255, green: 42/255, blue: 52/255, alpha: 1.0)
        addBtn.layer.cornerRadius = 10
        addBtn.contentEdgeInsets = UIEdgeInsets(top: 0, left: 12, bottom: 0, right: 12)
        addBtn.addTarget(self, action: #selector(addCustomPresetTapped), for: .touchUpInside)
        chipsStack.addArrangedSubview(addBtn)
    }

    @objc private func presetChipTapped(_ sender: UIButton) {
        let idx = sender.tag
        guard idx >= 0, idx < presets.count else { return }
        let pText = (presets[idx]["prompt"] as? String) ?? ""
        if let existing = selectedPrompts.firstIndex(of: pText) {
            selectedPrompts.remove(at: existing)
        } else {
            selectedPrompts.append(pText)
        }
        promptTextView.text = selectedPrompts.joined(separator: "\n")
        placeholderLabel.isHidden = !promptTextView.text.isEmpty
        rebuildChips()
        if instantSend && !selectedPrompts.isEmpty {
            openLevel3(initialPrompt: promptTextView.text)
        }
    }

    @objc private func presetChipLongPressed(_ gesture: UILongPressGestureRecognizer) {
        guard gesture.state == .began, let btn = gesture.view as? UIButton else { return }
        let idx = btn.tag
        guard idx >= 0, idx < presets.count else { return }
        let pid = (presets[idx]["id"] as? String) ?? ""
        let label = (presets[idx]["label"] as? String) ?? ""
        let alert = UIAlertController(title: "删除自定义预设「\(label)」？", message: nil, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "取消", style: .cancel))
        alert.addAction(UIAlertAction(title: "删除", style: .destructive) { [weak self] _ in
            OnlineGalleryClient.shared.saveAiEditPresets(payload: ["deleteId": pid]) { json, err in
                guard let self = self else { return }
                if let json = json {
                    self.presets = (json["presets"] as? [[String: Any]]) ?? self.presets
                    self.rebuildChips()
                } else if let err = err {
                    self.showAlert("删除失败", err)
                }
            }
        })
        present(alert, animated: true)
    }

    @objc private func addCustomPresetTapped() {
        let alert = UIAlertController(title: "新建自定义预设", message: nil, preferredStyle: .alert)
        alert.addTextField { $0.placeholder = "预设名称（如：去路人）" }
        alert.addTextField { $0.placeholder = "完整修改指令" }
        alert.addAction(UIAlertAction(title: "取消", style: .cancel))
        alert.addAction(UIAlertAction(title: "保存", style: .default) { [weak self] _ in
            guard let self = self else { return }
            let label = (alert.textFields?.first?.text ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
            let prompt = (alert.textFields?.last?.text ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
            guard !label.isEmpty, !prompt.isEmpty else { return }
            OnlineGalleryClient.shared.saveAiEditPresets(payload: ["label": label, "prompt": prompt]) { json, err in
                if let json = json {
                    self.presets = (json["presets"] as? [[String: Any]]) ?? self.presets
                    self.rebuildChips()
                } else if let err = err {
                    self.showAlert("保存失败", err)
                }
            }
        })
        present(alert, animated: true)
    }

    @objc private func toggleInstantTapped() {
        instantSend.toggle()
        instantButton.setTitle(instantSend ? "默认单张 · 单键直发 ✓" : "默认单张 · 点击填入", for: .normal)
        OnlineGalleryClient.shared.saveAiEditPresets(payload: ["instantSend": instantSend]) { _, _ in }
    }

    @objc private func sendTapped() {
        let txt = promptTextView.text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !txt.isEmpty else {
            showAlert("提示", "请先输入修改要求或点选上方预设")
            return
        }
        openLevel3(initialPrompt: txt)
    }

    @objc private func expandChatTapped() {
        let txt = promptTextView.text.trimmingCharacters(in: .whitespacesAndNewlines)
        openLevel3(initialPrompt: txt.isEmpty ? nil : txt)
    }

    private func openLevel3(initialPrompt: String?) {
        let presenter = presentingViewController
        let chat = OnlineAiEditChatController(
            workId: workId,
            workTitle: workTitle,
            pageIndex: pageIndex,
            activeImageToken: activeImageToken,
            initialPrompt: initialPrompt
        )
        chat.modalPresentationStyle = .fullScreen
        chat.onImageReplaced = onImageReplaced
        chat.onConfirmedImage = onConfirmedImage
        dismiss(animated: false) {
            presenter?.present(chat, animated: true)
        }
    }

    @objc private func dismissTapped() {
        dismiss(animated: true)
    }

    private func showAlert(_ title: String, _ message: String) {
        let a = UIAlertController(title: title, message: message, preferredStyle: .alert)
        a.addAction(UIAlertAction(title: "知道了", style: .default))
        present(a, animated: true)
    }
}

// MARK: - T16 Level-3: 单页独立 AI 对话改图与确认替换工作台

final class OnlineAiEditChatController: UIViewController {
    private let workId: String
    private let workTitle: String
    private let pageIndex: Int
    private var activeImageToken: String
    private let initialPrompt: String?
    var onImageReplaced: ((String) -> Void)?
    var onConfirmedImage: ((UIImage) -> Void)?

    private let subtitleLabel = UILabel()
    private let scrollView = UIScrollView()
    private let threadStack = UIStackView()
    private let inputViewBox = UITextView()
    private let taskStatusLabel = UILabel()
    private let sendButton = UIButton(type: .system)
    private let confirmButton = UIButton(type: .system)
    private var footerBottomConstraint: NSLayoutConstraint?

    private var sessionId: String = ""
    private var activeFileName: String = ""
    private var selectedCandidateId: String?
    private var sessionData: [String: Any]?
    private var activeTaskId: String = ""
    private var isPolling: Bool = false
    private var pollGeneration: Int = 0
    private var pollFailCount: Int = 0
    private var pendingPromptText: String = ""
    private var activeElapsedSec: Double = 0.0
    private weak var genStageLabel: UILabel?
    private weak var genTimeLabel: UILabel?
    private weak var genProgressTrack: UIView?
    private weak var genProgressFillWidth: NSLayoutConstraint?

    init(workId: String, workTitle: String, pageIndex: Int, activeImageToken: String, initialPrompt: String?) {
        self.workId = workId
        self.workTitle = workTitle
        self.pageIndex = pageIndex
        self.activeImageToken = activeImageToken
        self.initialPrompt = initialPrompt
        super.init(nibName: nil, bundle: nil)
    }

    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    deinit {
        NotificationCenter.default.removeObserver(self)
        pollGeneration += 1
    }

    override var preferredStatusBarStyle: UIStatusBarStyle { .lightContent }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = UIColor(red: 12/255, green: 12/255, blue: 14/255, alpha: 1.0)
        if #available(iOS 13.0, *) { overrideUserInterfaceStyle = .dark }
        setupUI()
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(handleKeyboardFrame(_:)),
            name: UIResponder.keyboardWillChangeFrameNotification,
            object: nil
        )
        loadSession(runInitialPrompt: true)
    }

    private func setupUI() {
        let topBar = UIView()
        topBar.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(topBar)

        let backBtn = UIButton(type: .system)
        backBtn.setTitle("‹", for: .normal)
        backBtn.setTitleColor(.white, for: .normal)
        backBtn.titleLabel?.font = .systemFont(ofSize: 22, weight: .bold)
        backBtn.backgroundColor = UIColor(red: 36/255, green: 36/255, blue: 40/255, alpha: 1.0)
        backBtn.layer.cornerRadius = 10
        backBtn.translatesAutoresizingMaskIntoConstraints = false
        backBtn.addTarget(self, action: #selector(closeTapped), for: .touchUpInside)
        topBar.addSubview(backBtn)

        let titleLbl = UILabel()
        titleLbl.text = "AI 图片编辑"
        titleLbl.font = .systemFont(ofSize: 15, weight: .bold)
        titleLbl.textColor = .white
        titleLbl.translatesAutoresizingMaskIntoConstraints = false
        topBar.addSubview(titleLbl)

        subtitleLabel.text = "\(workTitle) · P\(pageIndex) · 加载会话中…"
        subtitleLabel.font = .systemFont(ofSize: 11)
        subtitleLabel.textColor = UIColor(white: 0.65, alpha: 1.0)
        subtitleLabel.translatesAutoresizingMaskIntoConstraints = false
        topBar.addSubview(subtitleLabel)

        let compareBtn = UIButton(type: .system)
        compareBtn.setTitle("对比", for: .normal)
        compareBtn.setTitleColor(.white, for: .normal)
        compareBtn.titleLabel?.font = .systemFont(ofSize: 12, weight: .semibold)
        compareBtn.backgroundColor = UIColor(red: 38/255, green: 38/255, blue: 42/255, alpha: 1.0)
        compareBtn.layer.cornerRadius = 10
        compareBtn.translatesAutoresizingMaskIntoConstraints = false
        compareBtn.addTarget(self, action: #selector(compareSelectedTapped), for: .touchUpInside)
        topBar.addSubview(compareBtn)

        scrollView.translatesAutoresizingMaskIntoConstraints = false
        scrollView.keyboardDismissMode = .interactive
        view.addSubview(scrollView)

        threadStack.axis = .vertical
        threadStack.spacing = 10
        threadStack.translatesAutoresizingMaskIntoConstraints = false
        scrollView.addSubview(threadStack)

        let footer = UIView()
        footer.backgroundColor = UIColor(red: 22/255, green: 22/255, blue: 26/255, alpha: 1.0)
        footer.layer.cornerRadius = 14
        footer.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(footer)

        inputViewBox.backgroundColor = UIColor(red: 40/255, green: 40/255, blue: 44/255, alpha: 1.0)
        inputViewBox.textColor = .white
        inputViewBox.font = .systemFont(ofSize: 14)
        inputViewBox.layer.cornerRadius = 10
        inputViewBox.textContainerInset = UIEdgeInsets(top: 8, left: 8, bottom: 8, right: 8)
        inputViewBox.keyboardAppearance = .dark
        inputViewBox.translatesAutoresizingMaskIntoConstraints = false
        footer.addSubview(inputViewBox)

        taskStatusLabel.text = "单图 · 独立对话"
        taskStatusLabel.font = .systemFont(ofSize: 11)
        taskStatusLabel.textColor = UIColor(red: 227/255, green: 188/255, blue: 121/255, alpha: 1.0)
        taskStatusLabel.numberOfLines = 2
        taskStatusLabel.translatesAutoresizingMaskIntoConstraints = false
        footer.addSubview(taskStatusLabel)

        sendButton.setTitle("发送 ↑", for: .normal)
        sendButton.setTitleColor(.white, for: .normal)
        sendButton.titleLabel?.font = .systemFont(ofSize: 13, weight: .bold)
        sendButton.backgroundColor = UIColor(red: 49/255, green: 123/255, blue: 229/255, alpha: 1.0)
        sendButton.layer.cornerRadius = 10
        sendButton.translatesAutoresizingMaskIntoConstraints = false
        sendButton.addTarget(self, action: #selector(sendTapped), for: .touchUpInside)
        footer.addSubview(sendButton)

        confirmButton.setTitle(workId.hasPrefix("__local_ai__:") ? "确认替换 · 保存本地新版" : "确认替换 · 同步电脑与手机", for: .normal)
        confirmButton.setTitleColor(.white, for: .normal)
        confirmButton.titleLabel?.font = .systemFont(ofSize: 13, weight: .bold)
        confirmButton.backgroundColor = UIColor(red: 49/255, green: 123/255, blue: 229/255, alpha: 1.0)
        confirmButton.layer.cornerRadius = 10
        confirmButton.isEnabled = false
        confirmButton.alpha = 0.45
        confirmButton.translatesAutoresizingMaskIntoConstraints = false
        confirmButton.addTarget(self, action: #selector(confirmReplaceTapped), for: .touchUpInside)
        footer.addSubview(confirmButton)

        let bottomConst = footer.bottomAnchor.constraint(equalTo: view.safeAreaLayoutGuide.bottomAnchor, constant: -10)
        self.footerBottomConstraint = bottomConst

        NSLayoutConstraint.activate([
            topBar.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor, constant: 8),
            topBar.leadingAnchor.constraint(equalTo: view.leadingAnchor, constant: 12),
            topBar.trailingAnchor.constraint(equalTo: view.trailingAnchor, constant: -12),
            topBar.heightAnchor.constraint(equalToConstant: 44),

            backBtn.leadingAnchor.constraint(equalTo: topBar.leadingAnchor),
            backBtn.centerYAnchor.constraint(equalTo: topBar.centerYAnchor),
            backBtn.widthAnchor.constraint(equalToConstant: 40),
            backBtn.heightAnchor.constraint(equalToConstant: 36),

            compareBtn.trailingAnchor.constraint(equalTo: topBar.trailingAnchor),
            compareBtn.centerYAnchor.constraint(equalTo: topBar.centerYAnchor),
            compareBtn.widthAnchor.constraint(equalToConstant: 58),
            compareBtn.heightAnchor.constraint(equalToConstant: 34),

            titleLbl.topAnchor.constraint(equalTo: topBar.topAnchor, constant: 2),
            titleLbl.leadingAnchor.constraint(equalTo: backBtn.trailingAnchor, constant: 10),
            titleLbl.trailingAnchor.constraint(equalTo: compareBtn.leadingAnchor, constant: -8),

            subtitleLabel.topAnchor.constraint(equalTo: titleLbl.bottomAnchor, constant: 2),
            subtitleLabel.leadingAnchor.constraint(equalTo: titleLbl.leadingAnchor),
            subtitleLabel.trailingAnchor.constraint(equalTo: titleLbl.trailingAnchor),

            scrollView.topAnchor.constraint(equalTo: topBar.bottomAnchor, constant: 8),
            scrollView.leadingAnchor.constraint(equalTo: view.leadingAnchor, constant: 12),
            scrollView.trailingAnchor.constraint(equalTo: view.trailingAnchor, constant: -12),
            scrollView.bottomAnchor.constraint(equalTo: footer.topAnchor, constant: -8),

            threadStack.topAnchor.constraint(equalTo: scrollView.topAnchor, constant: 6),
            threadStack.leadingAnchor.constraint(equalTo: scrollView.leadingAnchor),
            threadStack.trailingAnchor.constraint(equalTo: scrollView.trailingAnchor),
            threadStack.bottomAnchor.constraint(equalTo: scrollView.bottomAnchor, constant: -10),
            threadStack.widthAnchor.constraint(equalTo: scrollView.widthAnchor),

            footer.leadingAnchor.constraint(equalTo: view.leadingAnchor, constant: 12),
            footer.trailingAnchor.constraint(equalTo: view.trailingAnchor, constant: -12),
            bottomConst,

            inputViewBox.topAnchor.constraint(equalTo: footer.topAnchor, constant: 10),
            inputViewBox.leadingAnchor.constraint(equalTo: footer.leadingAnchor, constant: 10),
            inputViewBox.trailingAnchor.constraint(equalTo: footer.trailingAnchor, constant: -10),
            inputViewBox.heightAnchor.constraint(equalToConstant: 56),

            taskStatusLabel.topAnchor.constraint(equalTo: inputViewBox.bottomAnchor, constant: 8),
            taskStatusLabel.leadingAnchor.constraint(equalTo: footer.leadingAnchor, constant: 10),
            taskStatusLabel.trailingAnchor.constraint(equalTo: sendButton.leadingAnchor, constant: -10),
            taskStatusLabel.centerYAnchor.constraint(equalTo: sendButton.centerYAnchor),

            sendButton.topAnchor.constraint(equalTo: inputViewBox.bottomAnchor, constant: 8),
            sendButton.trailingAnchor.constraint(equalTo: footer.trailingAnchor, constant: -10),
            sendButton.widthAnchor.constraint(equalToConstant: 86),
            sendButton.heightAnchor.constraint(equalToConstant: 36),

            confirmButton.topAnchor.constraint(equalTo: sendButton.bottomAnchor, constant: 8),
            confirmButton.leadingAnchor.constraint(equalTo: footer.leadingAnchor, constant: 10),
            confirmButton.trailingAnchor.constraint(equalTo: footer.trailingAnchor, constant: -10),
            confirmButton.bottomAnchor.constraint(equalTo: footer.bottomAnchor, constant: -10),
            confirmButton.heightAnchor.constraint(equalToConstant: 42)
        ])
    }

    @objc private func handleKeyboardFrame(_ note: Notification) {
        guard let info = note.userInfo,
              let endFrame = info[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect else { return }
        let overlap = max(0, view.bounds.maxY - view.safeAreaInsets.bottom - endFrame.origin.y)
        footerBottomConstraint?.constant = -(overlap + 10)
        UIView.animate(withDuration: 0.22) { [weak self] in
            self?.view.layoutIfNeeded()
        }
    }

    private func loadSession(runInitialPrompt: Bool) {
        OnlineGalleryClient.shared.fetchAiEditSession(workId: workId, pageIndex: pageIndex) { [weak self] s in
            guard let self = self else { return }
            guard let s = s else {
                self.subtitleLabel.text = "会话加载失败"
                return
            }
            self.sessionData = s
            self.sessionId = (s["sessionId"] as? String) ?? ""
            self.activeFileName = (s["activeFile"] as? String) ?? ""
            let revLbl = (s["revisionLabel"] as? String) ?? "正式原版"
            self.subtitleLabel.text = "\(self.workTitle) · P\(self.pageIndex) · \(revLbl)"
            if self.selectedCandidateId == nil, let sel = s["selectedCandidateId"] as? String, !sel.isEmpty {
                self.selectedCandidateId = sel
            }
            let runningTask = (s["activeTaskId"] as? String) ?? ""
            if !runningTask.isEmpty {
                self.activeTaskId = runningTask
                self.activeElapsedSec = 0.0
                self.isPolling = true
                self.sendButton.isEnabled = false
                self.renderThread()
                self.schedulePoll(delay: 0.6)
            } else {
                self.renderThread()
                if runInitialPrompt, let p = self.initialPrompt, !p.isEmpty {
                    self.dispatchGenerate(prompt: p)
                }
            }
        }
    }

    private func aiEditStageText(_ sec: Double) -> String {
        if sec < 4.0 { return "正在理解修改要求…" }
        if sec < 14.0 { return "AI 正在重绘画面…" }
        if sec < 26.0 { return "正在雕琢光影细节…" }
        return "即将完成，正在精修…"
    }

    private func updateGeneratingProgressUI() {
        let sec = max(0.0, activeElapsedSec)
        genStageLabel?.text = aiEditStageText(sec)
        genTimeLabel?.text = String(format: "生成中 · 已用时 %.1fs", sec)
        let ratio = min(0.92, 0.12 + 0.80 * (1.0 - exp(-sec / 18.0)))
        if let track = genProgressTrack, let widthConstraint = genProgressFillWidth {
            let applyWidth = { [weak track, weak widthConstraint] in
                guard let track = track, let widthConstraint = widthConstraint else { return }
                let w = track.bounds.width
                if w > 0 {
                    widthConstraint.constant = max(12, w * CGFloat(ratio))
                    track.layoutIfNeeded()
                }
            }
            if track.bounds.width > 0 {
                applyWidth()
            } else {
                DispatchQueue.main.async(execute: applyWidth)
            }
        }
    }

    private func buildGeneratingCardView() -> UIView {
        let card = UIView()
        card.backgroundColor = UIColor(red: 26/255, green: 31/255, blue: 42/255, alpha: 1.0)
        card.layer.cornerRadius = 12
        card.translatesAutoresizingMaskIntoConstraints = false

        let previewBox = UIView()
        previewBox.backgroundColor = UIColor(red: 18/255, green: 22/255, blue: 30/255, alpha: 1.0)
        previewBox.layer.cornerRadius = 10
        previewBox.clipsToBounds = true
        previewBox.translatesAutoresizingMaskIntoConstraints = false

        let blurIv = UIImageView()
        blurIv.contentMode = .scaleAspectFill
        blurIv.translatesAutoresizingMaskIntoConstraints = false
        previewBox.addSubview(blurIv)

        if let cid = selectedCandidateId, !cid.isEmpty, !sessionId.isEmpty {
            OnlineGalleryClient.shared.loadAiEditCandidateImage(sessionId: sessionId, candidateId: cid) { [weak blurIv] img in
                if let img = img { blurIv?.image = img }
            }
        } else if !activeImageToken.isEmpty {
            if let fast = OnlineGalleryClient.shared.getFastCachedImage(path: activeImageToken, workId: workId, isThumbnail: true) {
                blurIv.image = fast
            } else {
                OnlineGalleryClient.shared.loadImage(path: activeImageToken, workId: workId, isThumbnail: true) { [weak blurIv] img in
                    if let img = img { blurIv?.image = img }
                }
            }
        }

        let blurEffect: UIBlurEffect
        if #available(iOS 13.0, *) {
            blurEffect = UIBlurEffect(style: .systemUltraThinMaterialDark)
        } else {
            blurEffect = UIBlurEffect(style: .dark)
        }
        let blurOverlay = UIVisualEffectView(effect: blurEffect)
        blurOverlay.translatesAutoresizingMaskIntoConstraints = false
        previewBox.addSubview(blurOverlay)

        let shimmerHost = UIView()
        shimmerHost.backgroundColor = .clear
        shimmerHost.isUserInteractionEnabled = false
        shimmerHost.translatesAutoresizingMaskIntoConstraints = false
        previewBox.addSubview(shimmerHost)

        let grad = CAGradientLayer()
        grad.colors = [
            UIColor.white.withAlphaComponent(0.0).cgColor,
            UIColor.white.withAlphaComponent(0.28).cgColor,
            UIColor.white.withAlphaComponent(0.0).cgColor
        ]
        grad.startPoint = CGPoint(x: 0.0, y: 0.5)
        grad.endPoint = CGPoint(x: 1.0, y: 0.5)
        grad.locations = [-1.0, -0.5, 0.0]
        grad.frame = CGRect(x: 0, y: 0, width: 68, height: 88)
        shimmerHost.layer.addSublayer(grad)
        let shimmerAnim = CABasicAnimation(keyPath: "locations")
        shimmerAnim.fromValue = [-1.0, -0.5, 0.0]
        shimmerAnim.toValue = [1.0, 1.5, 2.0]
        shimmerAnim.duration = 1.4
        shimmerAnim.repeatCount = .infinity
        grad.add(shimmerAnim, forKey: "shimmerSweep")

        let spinner: UIActivityIndicatorView
        if #available(iOS 13.0, *) {
            spinner = UIActivityIndicatorView(style: .medium)
        } else {
            spinner = UIActivityIndicatorView(style: .white)
        }
        spinner.color = .white
        spinner.translatesAutoresizingMaskIntoConstraints = false
        spinner.startAnimating()
        previewBox.addSubview(spinner)

        let stageLbl = UILabel()
        stageLbl.font = .systemFont(ofSize: 13, weight: .semibold)
        stageLbl.textColor = .white
        self.genStageLabel = stageLbl

        let timeLbl = UILabel()
        timeLbl.font = .systemFont(ofSize: 11)
        timeLbl.textColor = UIColor(red: 156/255, green: 168/255, blue: 188/255, alpha: 1.0)
        self.genTimeLabel = timeLbl

        let hintLbl = UILabel()
        hintLbl.text = "完成后自动展示高清预览，未确认前原图不变"
        hintLbl.font = .systemFont(ofSize: 10.5)
        hintLbl.textColor = UIColor(red: 122/255, green: 134/255, blue: 152/255, alpha: 1.0)
        hintLbl.numberOfLines = 2

        let track = UIView()
        track.backgroundColor = UIColor(red: 42/255, green: 52/255, blue: 70/255, alpha: 1.0)
        track.layer.cornerRadius = 2
        track.clipsToBounds = true
        track.translatesAutoresizingMaskIntoConstraints = false
        self.genProgressTrack = track

        let fill = UIView()
        fill.backgroundColor = UIColor(red: 59/255, green: 130/255, blue: 246/255, alpha: 1.0)
        fill.layer.cornerRadius = 2
        fill.translatesAutoresizingMaskIntoConstraints = false
        track.addSubview(fill)
        let fillW = fill.widthAnchor.constraint(equalToConstant: 16)
        self.genProgressFillWidth = fillW

        let infoStack = UIStackView(arrangedSubviews: [stageLbl, timeLbl, hintLbl, track])
        infoStack.axis = .vertical
        infoStack.spacing = 3
        infoStack.setCustomSpacing(8, after: hintLbl)
        infoStack.translatesAutoresizingMaskIntoConstraints = false

        card.addSubview(previewBox)
        card.addSubview(infoStack)

        NSLayoutConstraint.activate([
            previewBox.topAnchor.constraint(equalTo: card.topAnchor, constant: 10),
            previewBox.leadingAnchor.constraint(equalTo: card.leadingAnchor, constant: 10),
            previewBox.bottomAnchor.constraint(equalTo: card.bottomAnchor, constant: -10),
            previewBox.widthAnchor.constraint(equalToConstant: 68),
            previewBox.heightAnchor.constraint(equalToConstant: 88),

            blurIv.topAnchor.constraint(equalTo: previewBox.topAnchor),
            blurIv.leadingAnchor.constraint(equalTo: previewBox.leadingAnchor),
            blurIv.trailingAnchor.constraint(equalTo: previewBox.trailingAnchor),
            blurIv.bottomAnchor.constraint(equalTo: previewBox.bottomAnchor),

            blurOverlay.topAnchor.constraint(equalTo: previewBox.topAnchor),
            blurOverlay.leadingAnchor.constraint(equalTo: previewBox.leadingAnchor),
            blurOverlay.trailingAnchor.constraint(equalTo: previewBox.trailingAnchor),
            blurOverlay.bottomAnchor.constraint(equalTo: previewBox.bottomAnchor),

            shimmerHost.topAnchor.constraint(equalTo: previewBox.topAnchor),
            shimmerHost.leadingAnchor.constraint(equalTo: previewBox.leadingAnchor),
            shimmerHost.trailingAnchor.constraint(equalTo: previewBox.trailingAnchor),
            shimmerHost.bottomAnchor.constraint(equalTo: previewBox.bottomAnchor),

            spinner.centerXAnchor.constraint(equalTo: previewBox.centerXAnchor),
            spinner.centerYAnchor.constraint(equalTo: previewBox.centerYAnchor),

            infoStack.leadingAnchor.constraint(equalTo: previewBox.trailingAnchor, constant: 12),
            infoStack.trailingAnchor.constraint(equalTo: card.trailingAnchor, constant: -12),
            infoStack.centerYAnchor.constraint(equalTo: previewBox.centerYAnchor),

            track.heightAnchor.constraint(equalToConstant: 4),
            fill.topAnchor.constraint(equalTo: track.topAnchor),
            fill.leadingAnchor.constraint(equalTo: track.leadingAnchor),
            fill.bottomAnchor.constraint(equalTo: track.bottomAnchor),
            fillW
        ])

        updateGeneratingProgressUI()
        return card
    }

    private func renderThread() {
        genStageLabel = nil
        genTimeLabel = nil
        genProgressTrack = nil
        genProgressFillWidth = nil
        threadStack.arrangedSubviews.forEach {
            threadStack.removeArrangedSubview($0)
            $0.removeFromSuperview()
        }
        let msgs = (sessionData?["messages"] as? [[String: Any]]) ?? []
        if msgs.isEmpty {
            let revLbl = (sessionData?["revisionLabel"] as? String) ?? "正式原版"
            let baseCard = UIStackView()
            baseCard.axis = .vertical
            baseCard.spacing = 8
            baseCard.layoutMargins = UIEdgeInsets(top: 10, left: 10, bottom: 10, right: 10)
            baseCard.isLayoutMarginsRelativeArrangement = true
            baseCard.backgroundColor = UIColor(red: 28/255, green: 28/255, blue: 32/255, alpha: 1.0)
            baseCard.layer.cornerRadius = 12

            let baseLbl = UILabel()
            baseLbl.text = "当前基准图 · P\(pageIndex)（\(revLbl)）"
            baseLbl.font = .systemFont(ofSize: 12, weight: .semibold)
            baseLbl.textColor = UIColor(white: 0.85, alpha: 1.0)
            baseCard.addArrangedSubview(baseLbl)

            let baseThumb = UIImageView()
            baseThumb.contentMode = .scaleAspectFit
            baseThumb.backgroundColor = UIColor.black.withAlphaComponent(0.3)
            baseThumb.layer.cornerRadius = 8
            baseThumb.clipsToBounds = true
            baseThumb.heightAnchor.constraint(equalToConstant: 200).isActive = true
            baseCard.addArrangedSubview(baseThumb)
            if !activeImageToken.isEmpty {
                if let fast = OnlineGalleryClient.shared.getFastCachedImage(path: activeImageToken, workId: workId, isThumbnail: true) {
                    baseThumb.image = fast
                }
                OnlineGalleryClient.shared.loadImage(path: activeImageToken, workId: workId, isThumbnail: false) { [weak baseThumb] img in
                    if let img = img { baseThumb?.image = img }
                }
            }

            let empty = UILabel()
            empty.text = "输入修改要求后发送，生成候选图后再决定是否替换。"
            empty.font = .systemFont(ofSize: 12)
            empty.textColor = .lightGray
            empty.numberOfLines = 0
            baseCard.addArrangedSubview(empty)
            threadStack.addArrangedSubview(baseCard)
        } else {
            for m in msgs {
                let role = (m["role"] as? String) ?? ""
                let text = (m["text"] as? String) ?? ""
                if role == "user" {
                    let row = UIView()
                    let lbl = UILabel()
                    lbl.text = text
                    lbl.font = .systemFont(ofSize: 13)
                    lbl.textColor = .white
                    lbl.numberOfLines = 0
                    lbl.translatesAutoresizingMaskIntoConstraints = false
                    let pill = UIView()
                    pill.backgroundColor = UIColor(red: 48/255, green: 48/255, blue: 52/255, alpha: 1.0)
                    pill.layer.cornerRadius = 12
                    pill.translatesAutoresizingMaskIntoConstraints = false
                    pill.addSubview(lbl)
                    row.addSubview(pill)
                    NSLayoutConstraint.activate([
                        lbl.topAnchor.constraint(equalTo: pill.topAnchor, constant: 8),
                        lbl.leadingAnchor.constraint(equalTo: pill.leadingAnchor, constant: 12),
                        lbl.trailingAnchor.constraint(equalTo: pill.trailingAnchor, constant: -12),
                        lbl.bottomAnchor.constraint(equalTo: pill.bottomAnchor, constant: -8),
                        pill.topAnchor.constraint(equalTo: row.topAnchor),
                        pill.bottomAnchor.constraint(equalTo: row.bottomAnchor),
                        pill.trailingAnchor.constraint(equalTo: row.trailingAnchor),
                        pill.leadingAnchor.constraint(greaterThanOrEqualTo: row.leadingAnchor, constant: 48)
                    ])
                    threadStack.addArrangedSubview(row)
                } else if role == "assistant" {
                    let cid = (m["candidateId"] as? String) ?? ""
                    let isSel = (cid == selectedCandidateId)
                    let card = UIStackView()
                    card.axis = .vertical
                    card.spacing = 8
                    card.layoutMargins = UIEdgeInsets(top: 10, left: 10, bottom: 10, right: 10)
                    card.isLayoutMarginsRelativeArrangement = true
                    card.backgroundColor = isSel ? UIColor(red: 34/255, green: 52/255, blue: 78/255, alpha: 1.0) : UIColor(red: 32/255, green: 32/255, blue: 36/255, alpha: 1.0)
                    card.layer.cornerRadius = 12

                    let info = UILabel()
                    info.text = text + (isSel ? "（已选中）" : "")
                    info.font = .systemFont(ofSize: 12, weight: .bold)
                    info.textColor = UIColor(red: 220/255, green: 230/255, blue: 245/255, alpha: 1.0)
                    info.numberOfLines = 0
                    card.addArrangedSubview(info)

                    let thumb = UIImageView()
                    thumb.contentMode = .scaleAspectFit
                    thumb.backgroundColor = UIColor.black.withAlphaComponent(0.35)
                    thumb.layer.cornerRadius = 8
                    thumb.clipsToBounds = true
                    thumb.heightAnchor.constraint(equalToConstant: 210).isActive = true
                    card.addArrangedSubview(thumb)
                    OnlineGalleryClient.shared.loadAiEditCandidateImage(sessionId: sessionId, candidateId: cid) { [weak thumb] img in
                        if let img = img { thumb?.image = img }
                    }

                    let actions = UIStackView()
                    actions.axis = .horizontal
                    actions.distribution = .fillEqually
                    actions.spacing = 8

                    let pickBtn = UIButton(type: .system)
                    pickBtn.setTitle(isSel ? "✓ 已选继续改" : "选中继续改", for: .normal)
                    pickBtn.setTitleColor(.white, for: .normal)
                    pickBtn.titleLabel?.font = .systemFont(ofSize: 11, weight: .semibold)
                    pickBtn.backgroundColor = UIColor(red: 55/255, green: 65/255, blue: 82/255, alpha: 1.0)
                    pickBtn.layer.cornerRadius = 8
                    pickBtn.accessibilityIdentifier = cid
                    pickBtn.addTarget(self, action: #selector(pickCandidateTapped(_:)), for: .touchUpInside)

                    let cmpBtn = UIButton(type: .system)
                    cmpBtn.setTitle("与正式版对比", for: .normal)
                    cmpBtn.setTitleColor(.white, for: .normal)
                    cmpBtn.titleLabel?.font = .systemFont(ofSize: 11, weight: .semibold)
                    cmpBtn.backgroundColor = UIColor(red: 52/255, green: 52/255, blue: 58/255, alpha: 1.0)
                    cmpBtn.layer.cornerRadius = 8
                    cmpBtn.accessibilityIdentifier = cid
                    cmpBtn.addTarget(self, action: #selector(compareCandidateTapped(_:)), for: .touchUpInside)

                    actions.addArrangedSubview(pickBtn)
                    actions.addArrangedSubview(cmpBtn)
                    actions.heightAnchor.constraint(equalToConstant: 32).isActive = true
                    card.addArrangedSubview(actions)

                    threadStack.addArrangedSubview(card)
                } else {
                    let sys = UILabel()
                    sys.text = text
                    sys.font = .systemFont(ofSize: 11)
                    sys.textColor = UIColor(red: 175/255, green: 195/255, blue: 175/255, alpha: 1.0)
                    sys.numberOfLines = 0
                    threadStack.addArrangedSubview(sys)
                }
            }
        }
        if isPolling {
            var lastUserText = ""
            if let lastM = msgs.last, (lastM["role"] as? String) == "user" {
                lastUserText = (lastM["text"] as? String) ?? ""
            }
            if !pendingPromptText.isEmpty && pendingPromptText != lastUserText {
                let row = UIView()
                let lbl = UILabel()
                lbl.text = pendingPromptText
                lbl.font = .systemFont(ofSize: 13)
                lbl.textColor = .white
                lbl.numberOfLines = 0
                lbl.translatesAutoresizingMaskIntoConstraints = false
                let pill = UIView()
                pill.backgroundColor = UIColor(red: 48/255, green: 48/255, blue: 52/255, alpha: 1.0)
                pill.layer.cornerRadius = 12
                pill.translatesAutoresizingMaskIntoConstraints = false
                pill.addSubview(lbl)
                row.addSubview(pill)
                NSLayoutConstraint.activate([
                    lbl.topAnchor.constraint(equalTo: pill.topAnchor, constant: 8),
                    lbl.leadingAnchor.constraint(equalTo: pill.leadingAnchor, constant: 12),
                    lbl.trailingAnchor.constraint(equalTo: pill.trailingAnchor, constant: -12),
                    lbl.bottomAnchor.constraint(equalTo: pill.bottomAnchor, constant: -8),
                    pill.topAnchor.constraint(equalTo: row.topAnchor),
                    pill.bottomAnchor.constraint(equalTo: row.bottomAnchor),
                    pill.trailingAnchor.constraint(equalTo: row.trailingAnchor),
                    pill.leadingAnchor.constraint(greaterThanOrEqualTo: row.leadingAnchor, constant: 48)
                ])
                threadStack.addArrangedSubview(row)
            }
            threadStack.addArrangedSubview(buildGeneratingCardView())
        }
        let canConfirm = (selectedCandidateId != nil && !(selectedCandidateId ?? "").isEmpty && !isPolling)
        confirmButton.isEnabled = canConfirm
        confirmButton.alpha = canConfirm ? 1.0 : 0.45
    }

    @objc private func pickCandidateTapped(_ sender: UIButton) {
        if let cid = sender.accessibilityIdentifier, !cid.isEmpty {
            selectedCandidateId = cid
            renderThread()
            inputViewBox.becomeFirstResponder()
        }
    }

    @objc private func compareCandidateTapped(_ sender: UIButton) {
        if let cid = sender.accessibilityIdentifier, !cid.isEmpty {
            selectedCandidateId = cid
            compareSelectedTapped()
        }
    }

    @objc private func compareSelectedTapped() {
        guard let cid = selectedCandidateId, !cid.isEmpty, !sessionId.isEmpty else {
            let a = UIAlertController(title: "提示", message: "请先生成或选中一张候选图", preferredStyle: .alert)
            a.addAction(UIAlertAction(title: "知道了", style: .default))
            present(a, animated: true)
            return
        }
        let cmp = OnlineAiComparePairController(
            workId: workId,
            activeToken: activeImageToken,
            sessionId: sessionId,
            candidateId: cid
        )
        cmp.modalPresentationStyle = .fullScreen
        present(cmp, animated: true)
    }

    @objc private func sendTapped() {
        let ptxt = inputViewBox.text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !ptxt.isEmpty else {
            taskStatusLabel.text = "请输入修改要求后再发送"
            return
        }
        inputViewBox.text = ""
        dispatchGenerate(prompt: ptxt)
    }

    private func dispatchGenerate(prompt: String) {
        pendingPromptText = prompt
        activeElapsedSec = 0.0
        isPolling = true
        pollFailCount = 0
        sendButton.isEnabled = false
        confirmButton.isEnabled = false
        confirmButton.alpha = 0.45
        taskStatusLabel.text = "正在提交修改任务…"
        renderThread()
        OnlineGalleryClient.shared.startAiEditGenerate(
            workId: workId,
            pageIndex: pageIndex,
            prompt: prompt,
            baseCandidateId: selectedCandidateId,
            deviceName: DeviceIdentity.name
        ) { [weak self] t, err in
            guard let self = self else { return }
            if let t = t, let tid = t["taskId"] as? String, !tid.isEmpty {
                self.activeTaskId = tid
                self.taskStatusLabel.text = "Magpie 免费生成中…"
                self.schedulePoll(delay: 0.9)
            } else {
                self.isPolling = false
                self.pendingPromptText = ""
                self.sendButton.isEnabled = true
                let hasCand = (self.selectedCandidateId?.isEmpty == false)
                self.confirmButton.isEnabled = hasCand
                self.confirmButton.alpha = hasCand ? 1.0 : 0.45
                self.taskStatusLabel.text = "提交失败：\(err ?? "未知错误")"
                self.renderThread()
            }
        }
    }

    private func schedulePoll(delay: TimeInterval) {
        pollGeneration += 1
        let gen = pollGeneration
        DispatchQueue.main.asyncAfter(deadline: .now() + delay) { [weak self] in
            guard let self = self, self.pollGeneration == gen, !self.activeTaskId.isEmpty else { return }
            OnlineGalleryClient.shared.pollAiEditTask(taskId: self.activeTaskId) { [weak self] t in
                guard let self = self, self.pollGeneration == gen else { return }
                guard let t = t else {
                    self.pollFailCount += 1
                    if self.pollFailCount <= 3 {
                        self.taskStatusLabel.text = "轮询暂时中断，正在重试 (\(self.pollFailCount)/3)…"
                        self.schedulePoll(delay: 1.5)
                    } else {
                        self.isPolling = false
                        self.pendingPromptText = ""
                        self.sendButton.isEnabled = true
                        let hasCand = (self.selectedCandidateId?.isEmpty == false)
                        self.confirmButton.isEnabled = hasCand
                        self.confirmButton.alpha = hasCand ? 1.0 : 0.45
                        self.taskStatusLabel.text = "轮询超时，请重新发送或关闭后重进恢复"
                        self.renderThread()
                    }
                    return
                }
                self.pollFailCount = 0
                let st = (t["status"] as? String) ?? ""
                let sec = (t["elapsedSec"] as? Double) ?? 0.0
                if st == "queued" || st == "running" {
                    self.activeElapsedSec = sec
                    self.updateGeneratingProgressUI()
                    self.taskStatusLabel.text = String(format: "Magpie 免费生成中… 已用时 %.1fs", sec)
                    self.schedulePoll(delay: 1.2)
                } else {
                    self.isPolling = false
                    self.pendingPromptText = ""
                    self.sendButton.isEnabled = true
                    if st == "done" {
                        if let cid = t["candidateId"] as? String, !cid.isEmpty {
                            self.selectedCandidateId = cid
                        }
                        self.taskStatusLabel.text = String(format: "已生成候选图（%.1fs），未确认前正式图不变", sec)
                    } else {
                        self.taskStatusLabel.text = "生成失败：\((t["error"] as? String) ?? "未知错误")"
                    }
                    self.loadSession(runInitialPrompt: false)
                }
            }
        }
    }

    @objc private func confirmReplaceTapped() {
        guard let cid = selectedCandidateId, !cid.isEmpty else { return }
        let isLocalStaging = workId.hasPrefix("__local_ai__:")
        let alert = UIAlertController(
            title: isLocalStaging ? "确认保存 AI 改图" : "确认替换正式图片",
            message: isLocalStaging
                ? "确认使用当前候选图作为修改后的新版图片并保存回本地吗？"
                : "确认使用当前候选图替换第 \(pageIndex) 页吗？\n\n电脑端将保留历史备份并按「（修改版N）」递增命名，不改变其余页与文案。",
            preferredStyle: .alert
        )
        alert.addAction(UIAlertAction(title: "取消", style: .cancel))
        alert.addAction(UIAlertAction(title: "确认替换", style: .default) { [weak self] _ in
            guard let self = self else { return }
            self.confirmButton.isEnabled = false
            self.taskStatusLabel.text = isLocalStaging ? "正在拉回高清成品…" : "正在同步替换电脑正式版…"
            OnlineGalleryClient.shared.confirmAiEditReplace(
                workId: self.workId,
                pageIndex: self.pageIndex,
                candidateId: cid,
                expectedBaseFile: self.activeFileName,
                deviceName: DeviceIdentity.name
            ) { json, err in
                if let json = json, (json["ok"] as? Bool) == true {
                    let oldToken = self.activeImageToken
                    let newToken = (json["newImageToken"] as? String) ?? ""
                    self.activeImageToken = newToken
                    OnlineGalleryClient.shared.invalidateImageCache(workId: self.workId, imagePath: oldToken)
                    if !newToken.isEmpty {
                        OnlineGalleryClient.shared.invalidateImageCache(workId: self.workId, imagePath: newToken)
                    }
                    OnlineGalleryClient.shared.clearMemoryImageCache()
                    if isLocalStaging, let onImg = self.onConfirmedImage {
                        OnlineGalleryClient.shared.loadAiEditCandidateImage(sessionId: self.sessionId, candidateId: cid) { img in
                            if let img = img {
                                onImg(img)
                                self.onImageReplaced?(newToken)
                                self.dismiss(animated: true)
                            } else {
                                self.confirmButton.isEnabled = true
                                self.taskStatusLabel.text = "拉回成品失败，请重试"
                            }
                        }
                        return
                    }
                    self.onImageReplaced?(newToken)
                    self.dismiss(animated: true)
                } else {
                    self.confirmButton.isEnabled = true
                    self.taskStatusLabel.text = "替换失败：\(err ?? "请刷新重试")"
                }
            }
        })
        present(alert, animated: true)
    }

    @objc private func closeTapped() {
        pollGeneration += 1
        dismiss(animated: true)
    }
}

final class OnlineAiComparePairController: UIViewController {
    private let workId: String
    private let activeToken: String
    private let sessionId: String
    private let candidateId: String

    private let pairStack = UIStackView()
    private let layoutModeButton = UIButton(type: .system)
    private var isHorizontalLayout = false

    init(workId: String, activeToken: String, sessionId: String, candidateId: String) {
        self.workId = workId
        self.activeToken = activeToken
        self.sessionId = sessionId
        self.candidateId = candidateId
        super.init(nibName: nil, bundle: nil)
    }

    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    override var preferredStatusBarStyle: UIStatusBarStyle { .lightContent }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = .black

        let topBar = UIView()
        topBar.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(topBar)

        let titlePill = UILabel()
        titlePill.text = "正式 vs 候选"
        titlePill.font = .systemFont(ofSize: 12, weight: .semibold)
        titlePill.textColor = .white
        titlePill.textAlignment = .center
        titlePill.backgroundColor = UIColor(white: 0.22, alpha: 0.85)
        titlePill.layer.cornerRadius = 8
        titlePill.clipsToBounds = true
        titlePill.translatesAutoresizingMaskIntoConstraints = false
        topBar.addSubview(titlePill)

        layoutModeButton.setTitle("上下同框", for: .normal)
        layoutModeButton.setTitleColor(.white, for: .normal)
        layoutModeButton.titleLabel?.font = .systemFont(ofSize: 12, weight: .semibold)
        layoutModeButton.backgroundColor = UIColor(white: 0.22, alpha: 0.85)
        layoutModeButton.layer.cornerRadius = 8
        layoutModeButton.contentEdgeInsets = UIEdgeInsets(top: 0, left: 10, bottom: 0, right: 10)
        layoutModeButton.translatesAutoresizingMaskIntoConstraints = false
        layoutModeButton.addTarget(self, action: #selector(toggleLayoutMode), for: .touchUpInside)
        topBar.addSubview(layoutModeButton)

        let closeBtn = UIButton(type: .system)
        closeBtn.setTitle("×", for: .normal)
        closeBtn.setTitleColor(.white, for: .normal)
        closeBtn.titleLabel?.font = .systemFont(ofSize: 16, weight: .bold)
        closeBtn.backgroundColor = UIColor(white: 0.22, alpha: 0.85)
        closeBtn.layer.cornerRadius = 16
        closeBtn.translatesAutoresizingMaskIntoConstraints = false
        closeBtn.addTarget(self, action: #selector(closeTapped), for: .touchUpInside)
        topBar.addSubview(closeBtn)

        pairStack.axis = .vertical
        pairStack.spacing = 8
        pairStack.distribution = .fillEqually
        pairStack.alignment = .fill
        pairStack.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(pairStack)

        let formalBox = UIView()
        formalBox.backgroundColor = UIColor(white: 0.08, alpha: 1.0)
        formalBox.layer.cornerRadius = 10
        formalBox.clipsToBounds = true
        let topImg = UIImageView()
        topImg.contentMode = .scaleAspectFit
        topImg.translatesAutoresizingMaskIntoConstraints = false
        formalBox.addSubview(topImg)
        let formalBadge = UILabel()
        formalBadge.text = " 正式原图 "
        formalBadge.font = .systemFont(ofSize: 11, weight: .bold)
        formalBadge.textColor = .white
        formalBadge.backgroundColor = UIColor.black.withAlphaComponent(0.75)
        formalBadge.layer.cornerRadius = 6
        formalBadge.clipsToBounds = true
        formalBadge.translatesAutoresizingMaskIntoConstraints = false
        formalBox.addSubview(formalBadge)

        let candBox = UIView()
        candBox.backgroundColor = UIColor(white: 0.08, alpha: 1.0)
        candBox.layer.cornerRadius = 10
        candBox.clipsToBounds = true
        let botImg = UIImageView()
        botImg.contentMode = .scaleAspectFit
        botImg.translatesAutoresizingMaskIntoConstraints = false
        candBox.addSubview(botImg)
        let candBadge = UILabel()
        candBadge.text = " 候选图 "
        candBadge.font = .systemFont(ofSize: 11, weight: .bold)
        candBadge.textColor = .white
        candBadge.backgroundColor = UIColor(red: 15/255, green: 133/255, blue: 87/255, alpha: 0.9)
        candBadge.layer.cornerRadius = 6
        candBadge.clipsToBounds = true
        candBadge.translatesAutoresizingMaskIntoConstraints = false
        candBox.addSubview(candBadge)

        pairStack.addArrangedSubview(formalBox)
        pairStack.addArrangedSubview(candBox)

        NSLayoutConstraint.activate([
            topBar.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor, constant: 6),
            topBar.leadingAnchor.constraint(equalTo: view.leadingAnchor, constant: 12),
            topBar.trailingAnchor.constraint(equalTo: view.trailingAnchor, constant: -12),
            topBar.heightAnchor.constraint(equalToConstant: 40),

            titlePill.leadingAnchor.constraint(equalTo: topBar.leadingAnchor),
            titlePill.centerYAnchor.constraint(equalTo: topBar.centerYAnchor),
            titlePill.widthAnchor.constraint(equalToConstant: 96),
            titlePill.heightAnchor.constraint(equalToConstant: 32),

            closeBtn.trailingAnchor.constraint(equalTo: topBar.trailingAnchor),
            closeBtn.centerYAnchor.constraint(equalTo: topBar.centerYAnchor),
            closeBtn.widthAnchor.constraint(equalToConstant: 32),
            closeBtn.heightAnchor.constraint(equalToConstant: 32),

            layoutModeButton.trailingAnchor.constraint(equalTo: closeBtn.leadingAnchor, constant: -8),
            layoutModeButton.centerYAnchor.constraint(equalTo: topBar.centerYAnchor),
            layoutModeButton.heightAnchor.constraint(equalToConstant: 32),

            pairStack.topAnchor.constraint(equalTo: topBar.bottomAnchor, constant: 8),
            pairStack.leadingAnchor.constraint(equalTo: view.leadingAnchor, constant: 12),
            pairStack.trailingAnchor.constraint(equalTo: view.trailingAnchor, constant: -12),
            pairStack.bottomAnchor.constraint(equalTo: view.safeAreaLayoutGuide.bottomAnchor, constant: -12),

            topImg.topAnchor.constraint(equalTo: formalBox.topAnchor),
            topImg.leadingAnchor.constraint(equalTo: formalBox.leadingAnchor),
            topImg.trailingAnchor.constraint(equalTo: formalBox.trailingAnchor),
            topImg.bottomAnchor.constraint(equalTo: formalBox.bottomAnchor),
            formalBadge.leadingAnchor.constraint(equalTo: formalBox.leadingAnchor, constant: 8),
            formalBadge.bottomAnchor.constraint(equalTo: formalBox.bottomAnchor, constant: -8),
            formalBadge.heightAnchor.constraint(equalToConstant: 22),

            botImg.topAnchor.constraint(equalTo: candBox.topAnchor),
            botImg.leadingAnchor.constraint(equalTo: candBox.leadingAnchor),
            botImg.trailingAnchor.constraint(equalTo: candBox.trailingAnchor),
            botImg.bottomAnchor.constraint(equalTo: candBox.bottomAnchor),
            candBadge.leadingAnchor.constraint(equalTo: candBox.leadingAnchor, constant: 8),
            candBadge.bottomAnchor.constraint(equalTo: candBox.bottomAnchor, constant: -8),
            candBadge.heightAnchor.constraint(equalToConstant: 22)
        ])

        OnlineGalleryClient.shared.loadImage(path: activeToken, workId: workId, isThumbnail: false) { [weak topImg] img in
            if let img = img { topImg?.image = img }
        }
        OnlineGalleryClient.shared.loadAiEditCandidateImage(sessionId: sessionId, candidateId: candidateId) { [weak botImg] img in
            if let img = img { botImg?.image = img }
        }
    }

    @objc private func toggleLayoutMode() {
        isHorizontalLayout.toggle()
        pairStack.axis = isHorizontalLayout ? .horizontal : .vertical
        layoutModeButton.setTitle(isHorizontalLayout ? "左右并排" : "上下同框", for: .normal)
        UIView.animate(withDuration: 0.2) { [weak self] in
            self?.view.layoutIfNeeded()
        }
    }

    @objc private func closeTapped() {
        dismiss(animated: true)
    }
}

final class ServerAddressSettingsViewController: UIViewController, UITextFieldDelegate {
    var onSavedAndRefresh: (() -> Void)?

    private let scrollView = UIScrollView()
    private let contentStack = UIStackView()
    private let switcherHintLabel = UILabel()
    private let hostsStack = UIStackView()
    private let unlockButton = UIButton(type: .system)
    private var displayedHosts: [OnlineGalleryClient.SavedPcHost] = []

    private let addressField = UITextField()
    private let statusLabel = UILabel()
    private let probeButton = UIButton(type: .system)
    private let discoverButton = UIButton(type: .system)
    private let saveButton = UIButton(type: .system)
    private let autoButton = UIButton(type: .system)

    override func viewDidLoad() {
        super.viewDidLoad()
        title = "切换电脑 / 在线相册设置"
        view.backgroundColor = AppColors.background
        navigationItem.leftBarButtonItem = UIBarButtonItem(title: "取消", style: .plain, target: self, action: #selector(cancelTapped))

        scrollView.translatesAutoresizingMaskIntoConstraints = false
        scrollView.keyboardDismissMode = .interactive
        view.addSubview(scrollView)

        contentStack.axis = .vertical
        contentStack.spacing = 14
        contentStack.translatesAutoresizingMaskIntoConstraints = false
        scrollView.addSubview(contentStack)

        let switcherCard = UIView()
        switcherCard.backgroundColor = AppColors.secondaryBackground
        switcherCard.layer.cornerRadius = 14
        switcherCard.translatesAutoresizingMaskIntoConstraints = false
        contentStack.addArrangedSubview(switcherCard)

        let switcherTitle = UILabel()
        switcherTitle.text = "局域网电脑（自动发现）"
        switcherTitle.font = .systemFont(ofSize: 15, weight: .semibold)
        switcherTitle.textColor = AppColors.text
        switcherTitle.numberOfLines = 1
        switcherTitle.translatesAutoresizingMaskIntoConstraints = false
        switcherCard.addSubview(switcherTitle)

        let rescanHostsBtn = UIButton(type: .system)
        rescanHostsBtn.setTitle("刷新", for: .normal)
        rescanHostsBtn.setTitleColor(AppColors.brandLightText, for: .normal)
        rescanHostsBtn.backgroundColor = AppColors.brandLightBg
        rescanHostsBtn.titleLabel?.font = .systemFont(ofSize: 12, weight: .semibold)
        rescanHostsBtn.layer.cornerRadius = 8
        rescanHostsBtn.translatesAutoresizingMaskIntoConstraints = false
        rescanHostsBtn.addTarget(self, action: #selector(rescanHostsTapped), for: .touchUpInside)
        switcherCard.addSubview(rescanHostsBtn)

        switcherHintLabel.text = "正在自动搜索同一 Wi-Fi 下的在线电脑…"
        switcherHintLabel.font = .systemFont(ofSize: 12)
        switcherHintLabel.textColor = AppColors.secondaryText
        switcherHintLabel.numberOfLines = 0
        switcherHintLabel.translatesAutoresizingMaskIntoConstraints = false
        switcherCard.addSubview(switcherHintLabel)

        hostsStack.axis = .vertical
        hostsStack.spacing = 8
        hostsStack.translatesAutoresizingMaskIntoConstraints = false
        switcherCard.addSubview(hostsStack)

        styleAction(unlockButton, title: "重新自动发现", bg: AppColors.sharedBackground, fg: AppColors.text)
        unlockButton.translatesAutoresizingMaskIntoConstraints = false
        unlockButton.addTarget(self, action: #selector(unlockHostTapped), for: .touchUpInside)
        switcherCard.addSubview(unlockButton)

        NSLayoutConstraint.activate([
            switcherTitle.topAnchor.constraint(equalTo: switcherCard.topAnchor, constant: 14),
            switcherTitle.leadingAnchor.constraint(equalTo: switcherCard.leadingAnchor, constant: 14),
            switcherTitle.trailingAnchor.constraint(lessThanOrEqualTo: rescanHostsBtn.leadingAnchor, constant: -8),

            rescanHostsBtn.centerYAnchor.constraint(equalTo: switcherTitle.centerYAnchor),
            rescanHostsBtn.trailingAnchor.constraint(equalTo: switcherCard.trailingAnchor, constant: -14),
            rescanHostsBtn.widthAnchor.constraint(greaterThanOrEqualToConstant: 48),
            rescanHostsBtn.heightAnchor.constraint(equalToConstant: 28),

            switcherHintLabel.topAnchor.constraint(equalTo: switcherTitle.bottomAnchor, constant: 4),
            switcherHintLabel.leadingAnchor.constraint(equalTo: switcherTitle.leadingAnchor),
            switcherHintLabel.trailingAnchor.constraint(equalTo: switcherCard.trailingAnchor, constant: -14),

            hostsStack.topAnchor.constraint(equalTo: switcherHintLabel.bottomAnchor, constant: 10),
            hostsStack.leadingAnchor.constraint(equalTo: switcherTitle.leadingAnchor),
            hostsStack.trailingAnchor.constraint(equalTo: switcherTitle.trailingAnchor),

            unlockButton.topAnchor.constraint(equalTo: hostsStack.bottomAnchor, constant: 12),
            unlockButton.leadingAnchor.constraint(equalTo: switcherTitle.leadingAnchor),
            unlockButton.trailingAnchor.constraint(equalTo: switcherTitle.trailingAnchor),
            unlockButton.heightAnchor.constraint(equalToConstant: 38),
            unlockButton.bottomAnchor.constraint(equalTo: switcherCard.bottomAnchor, constant: -14)
        ])

        let card = UIView()
        card.backgroundColor = AppColors.secondaryBackground
        card.layer.cornerRadius = 14
        card.translatesAutoresizingMaskIntoConstraints = false
        contentStack.addArrangedSubview(card)

        let hint = UILabel()
        hint.text = "手动指定电脑地址（兜底）：若要临时连接指定 IP（如 192.168.1.27:45835），可在下方输入保存。"
        hint.font = .systemFont(ofSize: 13)
        hint.textColor = AppColors.secondaryText
        hint.numberOfLines = 0
        hint.translatesAutoresizingMaskIntoConstraints = false
        card.addSubview(hint)

        addressField.borderStyle = .roundedRect
        addressField.placeholder = "如: http://192.168.1.27:45835"
        addressField.text = OnlineGalleryClient.shared.resolveBaseUrl()
        addressField.clearButtonMode = .whileEditing
        // Keep .default keyboardType so third-party IMEs (e.g. WeChat Keyboard) and system keyboard both appear.
        addressField.keyboardType = .default
        addressField.autocorrectionType = .no
        addressField.autocapitalizationType = .none
        addressField.spellCheckingType = .no
        addressField.returnKeyType = .done
        addressField.delegate = self
        addressField.translatesAutoresizingMaskIntoConstraints = false
        card.addSubview(addressField)

        statusLabel.text = "当前地址：" + (addressField.text?.isEmpty == false ? addressField.text! : "未设置")
        statusLabel.font = .systemFont(ofSize: 12)
        statusLabel.textColor = AppColors.secondaryText
        statusLabel.numberOfLines = 0
        statusLabel.translatesAutoresizingMaskIntoConstraints = false
        card.addSubview(statusLabel)

        let row1 = UIStackView(arrangedSubviews: [discoverButton, probeButton])
        row1.axis = .horizontal
        row1.spacing = 10
        row1.distribution = .fillEqually
        row1.translatesAutoresizingMaskIntoConstraints = false
        card.addSubview(row1)

        styleAction(discoverButton, title: "自动发现电脑", bg: AppColors.sharedBackground, fg: AppColors.text)
        styleAction(probeButton, title: "探测测试", bg: AppColors.brandLightBg, fg: AppColors.brandLightText)
        discoverButton.addTarget(self, action: #selector(discoverTapped), for: .touchUpInside)
        probeButton.addTarget(self, action: #selector(probeTapped), for: .touchUpInside)

        styleAction(saveButton, title: "保存并刷新", bg: view.tintColor, fg: .white)
        saveButton.translatesAutoresizingMaskIntoConstraints = false
        saveButton.addTarget(self, action: #selector(saveTapped), for: .touchUpInside)
        card.addSubview(saveButton)

        styleAction(autoButton, title: "清除手动地址 · 恢复自动发现", bg: .clear, fg: AppColors.secondaryText)
        autoButton.translatesAutoresizingMaskIntoConstraints = false
        autoButton.addTarget(self, action: #selector(restoreAutoTapped), for: .touchUpInside)
        card.addSubview(autoButton)

        let safe = view.safeAreaLayoutGuide
        NSLayoutConstraint.activate([
            scrollView.topAnchor.constraint(equalTo: safe.topAnchor),
            scrollView.leadingAnchor.constraint(equalTo: safe.leadingAnchor),
            scrollView.trailingAnchor.constraint(equalTo: safe.trailingAnchor),
            scrollView.bottomAnchor.constraint(equalTo: safe.bottomAnchor),

            contentStack.topAnchor.constraint(equalTo: scrollView.topAnchor, constant: 14),
            contentStack.leadingAnchor.constraint(equalTo: scrollView.leadingAnchor, constant: 16),
            contentStack.trailingAnchor.constraint(equalTo: scrollView.trailingAnchor, constant: -16),
            contentStack.bottomAnchor.constraint(equalTo: scrollView.bottomAnchor, constant: -20),
            contentStack.widthAnchor.constraint(equalTo: scrollView.widthAnchor, constant: -32),

            hint.topAnchor.constraint(equalTo: card.topAnchor, constant: 16),
            hint.leadingAnchor.constraint(equalTo: card.leadingAnchor, constant: 14),
            hint.trailingAnchor.constraint(equalTo: card.trailingAnchor, constant: -14),

            addressField.topAnchor.constraint(equalTo: hint.bottomAnchor, constant: 12),
            addressField.leadingAnchor.constraint(equalTo: hint.leadingAnchor),
            addressField.trailingAnchor.constraint(equalTo: hint.trailingAnchor),
            addressField.heightAnchor.constraint(equalToConstant: 42),

            statusLabel.topAnchor.constraint(equalTo: addressField.bottomAnchor, constant: 10),
            statusLabel.leadingAnchor.constraint(equalTo: hint.leadingAnchor),
            statusLabel.trailingAnchor.constraint(equalTo: hint.trailingAnchor),

            row1.topAnchor.constraint(equalTo: statusLabel.bottomAnchor, constant: 14),
            row1.leadingAnchor.constraint(equalTo: hint.leadingAnchor),
            row1.trailingAnchor.constraint(equalTo: hint.trailingAnchor),
            row1.heightAnchor.constraint(equalToConstant: 40),

            saveButton.topAnchor.constraint(equalTo: row1.bottomAnchor, constant: 10),
            saveButton.leadingAnchor.constraint(equalTo: hint.leadingAnchor),
            saveButton.trailingAnchor.constraint(equalTo: hint.trailingAnchor),
            saveButton.heightAnchor.constraint(equalToConstant: 44),

            autoButton.topAnchor.constraint(equalTo: saveButton.bottomAnchor, constant: 8),
            autoButton.leadingAnchor.constraint(equalTo: hint.leadingAnchor),
            autoButton.trailingAnchor.constraint(equalTo: hint.trailingAnchor),
            autoButton.bottomAnchor.constraint(equalTo: card.bottomAnchor, constant: -12),
            autoButton.heightAnchor.constraint(equalToConstant: 36)
        ])

        refreshHostRows()
        LanDiscovery.shared.probeAllBeacons(timeout: 1.2) { [weak self] _ in
            guard let self = self else { return }
            let list = OnlineGalleryClient.shared.knownHosts()
            self.switcherHintLabel.text = "共发现 \(list.count) 台电脑记录（点击切换，每台电脑权限独立）"
            self.refreshHostRows()
        }
    }

    override func viewDidAppear(_ animated: Bool) {
        super.viewDidAppear(animated)
        if displayedHosts.isEmpty {
            addressField.becomeFirstResponder()
        }
    }

    private func refreshHostRows() {
        hostsStack.arrangedSubviews.forEach {
            hostsStack.removeArrangedSubview($0)
            $0.removeFromSuperview()
        }
        displayedHosts = OnlineGalleryClient.shared.knownHosts()
        let pairedId = OnlineGalleryClient.shared.pairedHostId
        let activeUrl = OnlineGalleryClient.shared.resolveBaseUrl()
        if displayedHosts.isEmpty {
            let empty = UILabel()
            empty.text = "暂未发现其他电脑记录，可确认同一 Wi-Fi 后点下方「自动发现电脑」。"
            empty.font = .systemFont(ofSize: 12)
            empty.textColor = AppColors.secondaryText
            empty.numberOfLines = 0
            hostsStack.addArrangedSubview(empty)
            return
        }
        let nowMs = Date().timeIntervalSince1970 * 1000
        for (idx, host) in displayedHosts.enumerated() {
            let isCurrent = (!pairedId.isEmpty && pairedId == host.hostId)
                || (pairedId.isEmpty && activeUrl == host.url)
            let row = UIView()
            row.backgroundColor = isCurrent ? AppColors.brandLightBg : AppColors.sharedBackground
            row.layer.cornerRadius = 10

            let btn = UIButton(type: .system)
            btn.tag = idx
            btn.contentHorizontalAlignment = .left
            btn.titleLabel?.numberOfLines = 2
            let name = host.hostName.isEmpty ? "在线相册电脑" : host.hostName
            let stateBadge = (isCurrent ? "[当前]" : "") + (host.isOnline(at: nowMs) ? " · 在线" : " · 离线")
            btn.setTitle("💻 \(name)  \(stateBadge)\n\(host.url)", for: .normal)
            btn.setTitleColor(isCurrent ? AppColors.brandLightText : AppColors.text, for: .normal)
            btn.titleLabel?.font = .systemFont(ofSize: 13, weight: isCurrent ? .semibold : .regular)
            btn.addTarget(self, action: #selector(hostRowTapped(_:)), for: .touchUpInside)
            btn.translatesAutoresizingMaskIntoConstraints = false
            row.addSubview(btn)

            if !isCurrent {
                let rm = UIButton(type: .system)
                rm.tag = idx
                rm.setTitle("移除", for: .normal)
                rm.setTitleColor(AppColors.secondaryText, for: .normal)
                rm.titleLabel?.font = .systemFont(ofSize: 12)
                rm.addTarget(self, action: #selector(removeHostTapped(_:)), for: .touchUpInside)
                rm.translatesAutoresizingMaskIntoConstraints = false
                row.addSubview(rm)
                NSLayoutConstraint.activate([
                    btn.topAnchor.constraint(equalTo: row.topAnchor, constant: 8),
                    btn.bottomAnchor.constraint(equalTo: row.bottomAnchor, constant: -8),
                    btn.leadingAnchor.constraint(equalTo: row.leadingAnchor, constant: 10),
                    btn.trailingAnchor.constraint(equalTo: rm.leadingAnchor, constant: -8),
                    rm.trailingAnchor.constraint(equalTo: row.trailingAnchor, constant: -10),
                    rm.centerYAnchor.constraint(equalTo: row.centerYAnchor),
                    rm.widthAnchor.constraint(greaterThanOrEqualToConstant: 36)
                ])
            } else {
                NSLayoutConstraint.activate([
                    btn.topAnchor.constraint(equalTo: row.topAnchor, constant: 8),
                    btn.bottomAnchor.constraint(equalTo: row.bottomAnchor, constant: -8),
                    btn.leadingAnchor.constraint(equalTo: row.leadingAnchor, constant: 10),
                    btn.trailingAnchor.constraint(equalTo: row.trailingAnchor, constant: -10)
                ])
            }
            hostsStack.addArrangedSubview(row)
        }
    }

    @objc private func rescanHostsTapped() {
        UIImpactFeedbackGenerator(style: .light).impactOccurred()
        switcherHintLabel.text = "正在扫描同一 Wi-Fi 下的在线电脑…"
        LanDiscovery.shared.probeAllBeacons(timeout: 1.2) { [weak self] _ in
            guard let self = self else { return }
            let list = OnlineGalleryClient.shared.knownHosts()
            self.switcherHintLabel.text = "共发现 \(list.count) 台电脑（权限各自独立，点击即切）"
            self.refreshHostRows()
        }
    }

    @objc private func hostRowTapped(_ sender: UIButton) {
        let idx = sender.tag
        guard idx >= 0, idx < displayedHosts.count else { return }
        UIImpactFeedbackGenerator(style: .light).impactOccurred()
        let host = displayedHosts[idx]
        OnlineGalleryClient.shared.switchToHost(host)
        onSavedAndRefresh?()
        closeSelf()
    }

    @objc private func removeHostTapped(_ sender: UIButton) {
        let idx = sender.tag
        guard idx >= 0, idx < displayedHosts.count else { return }
        let host = displayedHosts[idx]
        OnlineGalleryClient.shared.removeSavedHost(host.hostId.isEmpty ? host.url : host.hostId)
        refreshHostRows()
        switcherHintLabel.text = "共发现 \(displayedHosts.count) 台电脑（权限各自独立，点击即切）"
    }

    @objc private func unlockHostTapped() {
        OnlineGalleryClient.shared.unlockPairedHost()
        onSavedAndRefresh?()
        closeSelf()
    }

    private func closeSelf() {
        if let nav = navigationController, nav.viewControllers.first !== self {
            nav.popViewController(animated: true)
        } else {
            dismiss(animated: true)
        }
    }

    private func styleAction(_ btn: UIButton, title: String, bg: UIColor, fg: UIColor) {
        btn.setTitle(title, for: .normal)
        btn.setTitleColor(fg, for: .normal)
        btn.backgroundColor = bg
        btn.titleLabel?.font = .systemFont(ofSize: 14, weight: .semibold)
        btn.layer.cornerRadius = 10
    }

    func textFieldShouldReturn(_ textField: UITextField) -> Bool {
        textField.resignFirstResponder()
        return true
    }

    @objc private func discoverTapped() {
        addressField.resignFirstResponder()
        statusLabel.text = "正在扫描局域网电脑服务…"
        statusLabel.textColor = AppColors.secondaryText
        LanDiscovery.shared.probeBeacon(timeout: 2.5) { [weak self] found in
            guard let self = self else { return }
            if let found = found {
                self.addressField.text = found
                self.statusLabel.text = "✅ 已自动发现电脑：\(found)"
                self.statusLabel.textColor = .systemGreen
            } else {
                LanDiscovery.shared.discover { [weak self] scanned in
                    guard let self = self else { return }
                    if let scanned = scanned {
                        self.addressField.text = scanned
                        self.statusLabel.text = "✅ 网段扫描找到电脑：\(scanned)"
                        self.statusLabel.textColor = .systemGreen
                    } else {
                        self.statusLabel.text = "⚠️ 未自动搜索到电脑，请确认手机与电脑在同一 Wi-Fi，或手动输入 IP:45835"
                        self.statusLabel.textColor = .systemOrange
                    }
                }
            }
        }
    }

    @objc private func probeTapped() {
        addressField.resignFirstResponder()
        let raw = addressField.text ?? ""
        let normalized = OnlineGalleryClient.normalizeServerUrlInput(raw)
        guard !normalized.isEmpty else {
            statusLabel.text = "❌ 地址格式无效，请输入如 192.168.1.2:45835"
            statusLabel.textColor = .systemRed
            return
        }
        addressField.text = normalized
        statusLabel.text = "正在探测 \(normalized)…"
        statusLabel.textColor = AppColors.secondaryText
        OnlineGalleryClient.shared.probeSpecificBaseUrl(normalized) { [weak self] ok, detail in
            guard let self = self else { return }
            self.statusLabel.text = (ok ? "✅ " : "❌ ") + detail
            self.statusLabel.textColor = ok ? .systemGreen : .systemRed
        }
    }

    @objc private func saveTapped() {
        addressField.resignFirstResponder()
        let raw = addressField.text ?? ""
        let normalized = OnlineGalleryClient.normalizeServerUrlInput(raw)
        guard !normalized.isEmpty else {
            statusLabel.text = "❌ 地址格式无效，请输入如 192.168.1.2:45835"
            statusLabel.textColor = .systemRed
            return
        }
        OnlineGalleryClient.shared.setManualBaseUrl(normalized)
        OnlineGalleryClient.shared.probeSpecificBaseUrl(normalized) { [weak self] _, _ in
            guard let self = self else { return }
            self.onSavedAndRefresh?()
            if let nav = self.navigationController, nav.viewControllers.first !== self {
                nav.popViewController(animated: true)
            } else {
                self.dismiss(animated: true)
            }
        }
    }

    @objc private func restoreAutoTapped() {
        OnlineGalleryClient.shared.clearManualBaseUrl()
        addressField.text = OnlineGalleryClient.shared.resolveBaseUrl()
        statusLabel.text = "已恢复自动发现，正在重连…"
        statusLabel.textColor = AppColors.secondaryText
        discoverTapped()
    }

    @objc private func cancelTapped() {
        if let nav = navigationController, nav.viewControllers.first !== self {
            nav.popViewController(animated: true)
        } else {
            dismiss(animated: true)
        }
    }
}
