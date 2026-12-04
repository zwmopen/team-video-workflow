import UIKit
import AudioToolbox

final class SettingsViewController: UITableViewController {
    private let library: WorkLibrary
    private let liveQuickMenu = LiveQuickMenu()
    private var engineStatus: OnlineGalleryClient.LiveEngineStatusSnapshot = .offline
    private var pcTransferStats: [String: Any]?

    init(library: WorkLibrary) {
        self.library = library
        super.init(style: AppColors.groupedTableStyle)
        title = "设置"
    }

    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    override func viewDidLoad() {
        super.viewDidLoad()
        tableView.register(UITableViewCell.self, forCellReuseIdentifier: "Cell")
        tableView.rowHeight = UITableView.automaticDimension
        tableView.estimatedRowHeight = 56
        refreshLiveEngineStatus(force: false)
        refreshPcTransferStats()
    }

    override func viewWillAppear(_ animated: Bool) {
        super.viewWillAppear(animated)
        refreshLiveEngineStatus(force: false)
        refreshPcTransferStats()
    }

    private func refreshPcTransferStats() {
        OnlineGalleryClient.shared.fetchPcTransferStats { [weak self] stats in
            self?.pcTransferStats = stats
            if self?.originalName == nil { self?.tableView.reloadData() }
        }
    }

    private func refreshLiveEngineStatus(force: Bool) {
        OnlineGalleryClient.shared.fetchLiveEngineStatus(forceRefresh: force) { [weak self] snap in
            self?.engineStatus = snap
            if self?.originalName == nil { self?.tableView.reloadData() }
        }
    }

    private func formattedEngineSummary() -> String {
        switch LiveEnginePreference.preferred {
        case .localOnly:
            return "仅本地硬件无损渲染"
        case .flowFirst:
            guard engineStatus.reachable else { return "Google Flow · 电脑离线将自动切本地" }
            return engineStatus.flowReady ? "Google Flow · 已就绪（\(engineStatus.flowCredits) 积分）" : "Google Flow · 暂不可用（将走本地）"
        case .zhipuFirst:
            guard engineStatus.reachable else { return "智谱免费优先 · 电脑离线将自动切本地" }
            return engineStatus.zhipuReady ? "智谱 CogVideoX-Flash · 已就绪" : "智谱优先 · 待配置免费 Key"
        }
    }

    private enum Row: String {
        case name = "iphone", folder = "folder", receiver = "antenna.radiowaves.left.and.right", clipboard = "doc.on.clipboard", connection = "link", usage = "chart.bar", autoLive = "livephoto", engine = "cpu", processing = "slider.horizontal.3", modules = "puzzlepiece.extension", recycle = "trash", delete = "trash.slash", sound = "speaker.wave.2", vibration = "waveform", style = "paintbrush", mode = "circle.lefthalf.fill", update = "arrow.down.circle", about = "info.circle", diagnostics = "doc.on.doc"
    }
    private let groups: [(String, [Row])] = [
        ("本机设置", [.name, .folder]), ("接收与连接", [.receiver, .clipboard, .connection, .usage]),
        ("实况与图片加工", [.autoLive, .engine, .processing, .modules]), ("自动整理", [.recycle, .delete]),
        ("消息提醒", [.sound, .vibration]), ("外观", [.style, .mode]), ("软件与更新", [.update, .about, .diagnostics])
    ]
    private func row(at path: IndexPath) -> Row { groups[path.section].1[path.row] }
    override func numberOfSections(in tableView: UITableView) -> Int { groups.count }
    override func tableView(_ tableView: UITableView, numberOfRowsInSection section: Int) -> Int { groups[section].1.count }
    override func tableView(_ tableView: UITableView, titleForHeaderInSection section: Int) -> String? { groups[section].0 }
    override func tableView(_ tableView: UITableView, titleForFooterInSection section: Int) -> String? {
        if section == 1 { return "电脑复制文案时自动同步至手机剪贴板；默认180秒自动清空。" }
        if section == 6 { return "相册 · \(Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "—")" }
        return nil
    }
    override func tableView(_ tableView: UITableView, cellForRowAt indexPath: IndexPath) -> UITableViewCell {
        let item = row(at: indexPath)
        let useSubtitleStyle = item == .clipboard || item == .autoLive || item == .processing
            || item == .modules || item == .sound || item == .vibration || item == .usage || item == .engine
        let cell = UITableViewCell(style: useSubtitleStyle ? .subtitle : .value1, reuseIdentifier: nil)
        cell.textLabel?.numberOfLines = 0
        cell.textLabel?.lineBreakMode = .byWordWrapping
        cell.textLabel?.setContentCompressionResistancePriority(.required, for: .horizontal)
        cell.detailTextLabel?.numberOfLines = 0
        cell.detailTextLabel?.lineBreakMode = .byWordWrapping
        cell.detailTextLabel?.font = .systemFont(ofSize: 12)
        cell.detailTextLabel?.textColor = AppColors.secondaryText
        cell.selectionStyle = .none
        switch item {
        case .name:
            cell.textLabel?.text = "手机名称"
            cell.detailTextLabel?.text = DeviceIdentity.name
            configureNameCell(cell)
        case .receiver:
            cell.textLabel?.text = "局域网接收"
            cell.detailTextLabel?.text = library.networkStatus
        case .clipboard:
            cell.textLabel?.text = "跨设备剪贴板同步"
            cell.detailTextLabel?.text = "电脑复制文案自动同步至手机剪切板，长按粘贴；阅后即焚防残留"
            let toggle = UISwitch()
            toggle.isOn = ClipboardSyncPreferences.isEnabled
            toggle.addTarget(self, action: #selector(clipboardSyncSwitchChanged(_:)), for: .valueChanged)
            cell.accessoryView = toggle
        case .autoLive:
            cell.textLabel?.text = "分享时静图自动转实况"
            cell.detailTextLabel?.text = "当前效果：\(AutoLivePreferences.motionMode.title) · 点文字切换效果"
            cell.selectionStyle = .default
            let toggle = UISwitch()
            toggle.isOn = AutoLivePreferences.isEnabled
            toggle.addTarget(self, action: #selector(autoLiveSwitchChanged(_:)), for: .valueChanged)
            cell.accessoryView = toggle
        case .connection:
            cell.textLabel?.text = "连接方式"
            cell.detailTextLabel?.text = RemoteRelayProfile.transportStrategy.title
            cell.selectionStyle = .default
        case .usage:
            cell.textLabel?.text = "传输用量"
            let alert80 = (pcTransferStats?["quotaAlert80"] as? Bool) == true
            let devCount = (pcTransferStats?["devices"] as? [[String: Any]])?.count ?? 0
            if alert80 {
                cell.detailTextLabel?.text = "⚠️ R2 免费额度已达 80%！点击查看"
                cell.detailTextLabel?.textColor = .systemOrange
            } else if devCount > 0 {
                cell.detailTextLabel?.text = "已记录 \(devCount) 台设备 · 点击查看各设备与 R2 额度"
            } else {
                cell.detailTextLabel?.text = "查看本机记录、团队云端和当前连接"
            }
            cell.selectionStyle = .default
        case .engine:
            cell.textLabel?.text = "实况生成方式"
            cell.detailTextLabel?.text = formattedEngineSummary()
            cell.selectionStyle = .default
        case .processing:
            cell.textLabel?.text = "图片加工"
            cell.detailTextLabel?.text = "设置分享加工、强度和效果预览"
            cell.selectionStyle = .default
            cell.accessoryType = .disclosureIndicator
        case .modules:
            cell.textLabel?.text = "增强组件与按需加载"
            cell.detailTextLabel?.text = "轻量运行 · 实况与跨网组件按需启用"
            cell.selectionStyle = .default
            cell.accessoryType = .disclosureIndicator
        case .folder:
            cell.textLabel?.text = "作品文件夹"
            cell.detailTextLabel?.text = library.folderName ?? library.rootDescription
        case .recycle:
            cell.textLabel?.text = "自动移入回收站"
            cell.detailTextLabel?.text = cleanupTimingText(CleanupPreferences.moveHours)
            cell.textLabel?.textColor = view.tintColor
            cell.selectionStyle = .default
        case .delete:
            cell.textLabel?.text = "自动彻底删除"
            cell.detailTextLabel?.text = cleanupTimingText(CleanupPreferences.deleteHours)
            cell.textLabel?.textColor = view.tintColor
            cell.selectionStyle = .default
        case .sound:
            cell.textLabel?.text = "声音通知"
            cell.detailTextLabel?.text = "收到文件时显示通知并响铃"
            let toggle = UISwitch()
            toggle.isOn = NotificationPreferences.notificationsEnabled
            toggle.addTarget(self, action: #selector(notificationSwitchChanged(_:)), for: .valueChanged)
            cell.accessoryView = toggle
        case .vibration:
            cell.textLabel?.text = "震动提醒"
            cell.detailTextLabel?.text = "开始、完成或失败时震动"
            let toggle = UISwitch()
            toggle.isOn = NotificationPreferences.vibrationEnabled
            toggle.addTarget(self, action: #selector(vibrationSwitchChanged(_:)), for: .valueChanged)
            cell.accessoryView = toggle
        case .style:
            cell.textLabel?.text = "界面风格"
            cell.detailTextLabel?.text = AppThemePreferences.currentStyle == .classic ? "拟态" : "玻璃"
            cell.textLabel?.textColor = view.tintColor
            cell.selectionStyle = .default
        case .mode:
            cell.textLabel?.text = "显示模式"
            cell.detailTextLabel?.text = AppThemePreferences.currentMode.title
            cell.textLabel?.textColor = view.tintColor
            cell.selectionStyle = .default
        case .update:
            cell.textLabel?.text = "检查更新"
            cell.detailTextLabel?.text = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String
            cell.textLabel?.textColor = view.tintColor
            cell.selectionStyle = .default
        case .about:
            cell.textLabel?.text = "软件说明"
            cell.textLabel?.textColor = view.tintColor
            cell.selectionStyle = .default
        default:
            cell.textLabel?.text = "复制诊断信息"
            cell.textLabel?.textColor = view.tintColor
            cell.selectionStyle = .default
        }
        if #available(iOS 13.0, *) { cell.imageView?.image = UIImage(systemName: item.rawValue) }
        cell.imageView?.tintColor = AppColors.secondaryText
        if item == .style { cell.addGestureRecognizer(UILongPressGestureRecognizer(target: self, action: #selector(toggleTheme(_:)))) }
        if item != .receiver && cell.accessoryView == nil && item != .name { cell.accessoryType = .disclosureIndicator }
        return cell
    }

    override func tableView(_ tableView: UITableView, didSelectRowAt indexPath: IndexPath) {
        tableView.deselectRow(at: indexPath, animated: true)
        if indexPath == namePath { promptForDeviceName(); return }
        if originalName != nil {
            leaveName { self.tableView(tableView, didSelectRowAt: indexPath) }
            return
        }
        if row(at: indexPath) == .name {
            promptForDeviceName()
        } else if row(at: indexPath) == .autoLive {
            if let cell = tableView.cellForRow(at: indexPath) { showAutoLiveModeChoices(anchor: cell) }
        } else if row(at: indexPath) == .connection {
            presentSettingsPanel(TransferChannelSettingsView())
        } else if row(at: indexPath) == .usage {
            presentSettingsPanel(TransferUsageView())
        } else if row(at: indexPath) == .engine {
            if let cell = tableView.cellForRow(at: indexPath) {
                showLiveEngineChoices(anchor: cell)
            }
        } else if row(at: indexPath) == .processing {
            presentSettingsPanel(ProcessingSettingsView())
        } else if row(at: indexPath) == .modules {
            showOptionalModulesInfo()
        } else if row(at: indexPath) == .folder {
            if library.supportsExternalFolderSelection {
                guard #available(iOS 13.0, *) else { return }
                let picker = FolderPickerController()
                picker.onPick = { [weak self] url in
                    self?.library.selectFolder(url)
                    if self?.originalName == nil { self?.tableView.reloadData() }
                }
                present(picker, animated: true)
            } else {
                let picker = ManagedFolderPickerViewController(library: library)
                picker.onPick = { [weak self] in if self?.originalName == nil { self?.tableView.reloadData() } }
                present(UINavigationController(rootViewController: picker), animated: true)
            }
        } else if row(at: indexPath) == .recycle || row(at: indexPath) == .delete {
            let anchor = tableView.cellForRow(at: indexPath) ?? tableView
            showCleanupChoices(editingMove: row(at: indexPath) == .recycle, anchor: anchor)
        } else if row(at: indexPath) == .style {
            let anchor = tableView.cellForRow(at: indexPath) ?? tableView
            showThemeStyleChoices(anchor: anchor)
        } else if row(at: indexPath) == .mode {
            let anchor = tableView.cellForRow(at: indexPath) ?? tableView
            showThemeModeChoices(anchor: anchor)
        } else if row(at: indexPath) == .update {
            AlbumUpdateChecker.check(from: self)
        } else if row(at: indexPath) == .about {
            showAbout()
        } else if row(at: indexPath) == .diagnostics {
            library.copyDiagnostics()
            let alert = UIAlertController(title: nil, message: "诊断信息已复制", preferredStyle: .alert)
            present(alert, animated: true)
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.2) { alert.dismiss(animated: true) }
        }
    }

    private func showOptionalModulesInfo() {
        let msg = "当前已采用轻量化架构：\n\n"
            + "• 实况动效与图片加工：默认走本机轻量引擎或按需连接电脑端生成，免重装即可使用，不额外臃肿手机存储。\n"
            + "• 跨网中转与 P2P：仅在你开启远程通道且不在家时激活；连着家里 Wi-Fi 时自动 0 请求休眠，不浪费 Cloudflare 免费额度。"
        let alert = UIAlertController(title: "增强组件与按需加载", message: msg, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "知道了", style: .default))
        present(alert, animated: true)
    }

    private func showTransportStrategyChoices(anchor: UIView) {
        let strategies = RemoteTransportStrategy.allCases
        let current = RemoteRelayProfile.transportStrategy
        liveQuickMenu.show(
            anchor: anchor,
            labels: strategies.map { $0.title },
            selected: strategies.firstIndex(of: current) ?? 0
        ) { [weak self] idx in
            RemoteRelayProfile.transportStrategy = strategies[idx]
            OnlineGalleryClient.shared.invalidateBaseUrl()
            if self?.originalName == nil { self?.tableView.reloadData() }
        }
    }

    private func showLiveEngineChoices(anchor: UIView) {
        let st = engineStatus
        let zhipuLabel = st.reachable
            ? (st.zhipuReady ? "智谱 CogVideoX-Flash（免费 AI · 已就绪）" : "智谱 CogVideoX-Flash（免费 AI · 待配 Key）")
            : "智谱 CogVideoX-Flash（免费 AI · 连电脑可用）"
        let localLabel = "仅手机本地无损渲染（0 流量 · 极速）"
        let flowLabel = st.reachable
            ? (st.flowReady ? "Google Flow 电脑联动（已就绪 · \(st.flowCredits) 积分）" : "Google Flow 电脑联动（未就绪）")
            : "Google Flow 电脑联动（连电脑可用）"
        let labels = [zhipuLabel, localLabel, flowLabel, "配置电脑端智谱免费 API Key…"]
        let options: [LiveEnginePreference] = [.zhipuFirst, .localOnly, .flowFirst]
        let selected = options.firstIndex(of: LiveEnginePreference.preferred) ?? 0
        liveQuickMenu.show(anchor: anchor, labels: labels, selected: selected) { [weak self] idx in
            guard let self = self else { return }
            if idx == 3 {
                self.promptForZhipuApiKey()
                return
            }
            LiveEnginePreference.preferred = options[idx]
            self.tableView.reloadData()
            self.refreshLiveEngineStatus(force: true)
        }
    }

    private func promptForZhipuApiKey() {
        let alert = UIAlertController(
            title: "配置电脑端智谱免费 API Key",
            message: engineStatus.zhipuReady
                ? "当前电脑已配置 Key（\(engineStatus.zhipuMasked)）；留空保存可清除。"
                : "前往 bigmodel.cn 免费注册并创建 API Key，保存后直接写入电脑本机，手机端无需重装。",
            preferredStyle: .alert
        )
        alert.addTextField { field in
            field.placeholder = "粘贴智谱 API Key（cogvideox-flash 免费）"
            field.clearButtonMode = .whileEditing
        }
        alert.addAction(UIAlertAction(title: "取消", style: .cancel))
        alert.addAction(UIAlertAction(title: "保存到电脑", style: .default) { [weak self, weak alert] _ in
            let key = alert?.textFields?.first?.text ?? ""
            OnlineGalleryClient.shared.saveZhipuApiKey(key) { [weak self] res in
                guard let self = self else { return }
                switch res {
                case .success(let snap):
                    self.engineStatus = snap
                    self.tableView.reloadData()
                case .failure(let err):
                    let errAlert = UIAlertController(title: "保存失败", message: "请先确认手机与电脑已连通（\(err.localizedDescription)）", preferredStyle: .alert)
                    errAlert.addAction(UIAlertAction(title: "知道了", style: .default))
                    self.present(errAlert, animated: true)
                }
            }
        })
        present(alert, animated: true)
    }

    private func presentSettingsPanel(_ screen: UIViewController) {
        let panel = UINavigationController(rootViewController: screen)
        panel.modalPresentationStyle = .formSheet
        if #available(iOS 15.0, *) {
            panel.sheetPresentationController?.prefersGrabberVisible = true
        }
        present(panel, animated: true)
    }

    @objc private func toggleTheme(_ gesture: UILongPressGestureRecognizer) {
        guard gesture.state == .began else { return }
        leaveName { [weak self] in self?.applyAlternateTheme() }
    }

    private func applyAlternateTheme() {
        AppThemePreferences.currentStyle = AppThemePreferences.currentStyle == .classic ? .flclashGlass : .classic
        tableView.reloadData()
    }

    private func showThemeStyleChoices(anchor: UIView) {
        let options: [(AppThemeStyle, String)] = [
            (.classic, "拟态"),
            (.flclashGlass, "玻璃")
        ]
        let selected = options.firstIndex { $0.0 == AppThemePreferences.currentStyle } ?? 1
        liveQuickMenu.show(anchor: anchor, labels: options.map { $0.1 }, selected: selected) { [weak self] idx in
            AppThemePreferences.currentStyle = options[idx].0
            if self?.originalName == nil { self?.tableView.reloadData() }
        }
    }

    private func showThemeModeChoices(anchor: UIView) {
        let options: [(AppThemeMode, String)] = [
            (.system, "跟随系统"),
            (.light, "浅色模式"),
            (.dark, "深色模式")
        ]
        let selected = options.firstIndex { $0.0 == AppThemePreferences.currentMode } ?? 0
        liveQuickMenu.show(anchor: anchor, labels: options.map { $0.1 }, selected: selected) { [weak self] idx in
            AppThemePreferences.currentMode = options[idx].0
            if self?.originalName == nil { self?.tableView.reloadData() }
        }
    }

    override func viewWillDisappear(_ animated: Bool) {
        liveQuickMenu.dismiss()
        super.viewWillDisappear(animated)
    }

    private func showAutoLiveModeChoices(anchor: UIView) {
        let modes = AutoLiveMotionMode.allCases
        let labels = modes.map { $0.title } + ["动态视频画质…", "微动幅度与时长…", "跳过已有实况："+(AutoLivePreferences.skipExistingLive ? "开" : "关")]
        liveQuickMenu.show(anchor: anchor, labels: labels, selected: modes.firstIndex(of: AutoLivePreferences.motionMode) ?? 0) { [weak self] which in
            guard let self = self else { return }
            if which < modes.count {
                AutoLivePreferences.motionMode = modes[which]
                OnlineGalleryClient.shared.syncLiveMotionMode(modes[which].rawValue)
                self.tableView.reloadData()
            } else if which == modes.count {
                self.showAutoLiveQualityTierChoices(anchor: anchor)
            } else if which == modes.count + 1 {
                self.showAutoLiveStrengthChoices(anchor: anchor)
            } else {
                AutoLivePreferences.skipExistingLive.toggle()
                self.tableView.reloadData()
            }
        }
    }

    private func showAutoLiveQualityTierChoices(anchor: UIView) {
        let tiers = LiveQualityTier.allCases
        let cur = AutoLivePreferences.qualityTier
        liveQuickMenu.show(
            anchor: anchor,
            labels: tiers.map { "\($0.title)（\($0.shortLabel)）" },
            selected: tiers.firstIndex(of: cur) ?? 0
        ) { [weak self] idx in
            AutoLivePreferences.qualityTier = tiers[idx]
            if self?.originalName == nil { self?.tableView.reloadData() }
        }
    }

    private func showAutoLiveStrengthChoices(anchor: UIView) {
        let options: [(String, Double, Double)] = AutoLivePreferences.motionMode == .pushDrift ? [
            ("柔和（5.8% · 2.0秒）", 1.058, 2.0),
            ("参考原版（11.6% · 2.0秒）", 1.116, 2.0),
            ("明显（12.0% · 2.2秒）", 1.120, 2.2)
        ] : [
            ("极微自然（1.0% · 1.3秒）", 1.010, 1.3),
            ("标准推荐（1.8% · 1.6秒）", 1.018, 1.6),
            ("轻柔明显（3.2% · 2.2秒）", 1.032, 2.2)
        ]
        let selected = options.firstIndex { abs(AutoLivePreferences.motionRatio - $0.1) < 0.002 } ?? 1
        liveQuickMenu.show(anchor: anchor, labels: options.map { $0.0 }, selected: selected) { [weak self] idx in
            AutoLivePreferences.motionRatio = options[idx].1
            AutoLivePreferences.motionDuration = options[idx].2
            if self?.originalName == nil { self?.tableView.reloadData() }
        }
    }

    @objc private func clipboardSyncSwitchChanged(_ sender: UISwitch) {
        if deferNameSwitch(sender) { return }
        ClipboardSyncPreferences.isEnabled = sender.isOn
    }

    @objc private func autoLiveSwitchChanged(_ sender: UISwitch) {
        if deferNameSwitch(sender) { return }
        AutoLivePreferences.isEnabled = sender.isOn
    }

    @objc private func notificationSwitchChanged(_ sender: UISwitch) {
        if deferNameSwitch(sender) { return }
        TransferNotifications.shared.setNotificationsEnabled(sender.isOn) { [weak self, weak sender] granted in
            guard !granted else { return }
            sender?.setOn(false, animated: true)
            let alert = UIAlertController(title: "通知没有打开",
                                          message: "系统没有允许通知。需要时可到 iPhone 设置中为“相册”打开通知。",
                                          preferredStyle: .alert)
            alert.addAction(UIAlertAction(title: "知道了", style: .default))
            self?.present(alert, animated: true)
        }
    }

    @objc private func vibrationSwitchChanged(_ sender: UISwitch) {
        if deferNameSwitch(sender) { return }
        NotificationPreferences.vibrationEnabled = sender.isOn
        if sender.isOn { AudioServicesPlaySystemSound(kSystemSoundID_Vibrate) }
    }

    private func showAbout() {
        let message = "把分散在电脑和手机里的素材，整理成随手可用的作品库。\n\n核心场景\n从电脑拖入文件、ZIP 或整个文件夹，手机自动接收并保留原目录结构；含图片和 TXT 的目录会被识别为作品，普通文件也可继续传送、预览和分享。\n\n作品工作流\n点一次“复制并分享”会立即记录一次，文案只在这次主动操作中交给系统剪切板，图片交给系统分享面板。自动移入回收站和彻底删除默认均为手动，可在设置中选择处理时间。\n\n跨设备传送\nWindows、Android 和 iPhone 在同一 Wi-Fi 下自动发现，传送过程显示进度并核对完整性。\n\n系统分享\n其他应用可从系统分享面板选择“相册”并发送给在线设备。普通文件按真实文件夹存放。\n\n设计思路\n内容优先、操作尽量少、状态一眼可见。目录授权、作品记录、分享次数和回收站保存在本机；坚果云只属于电脑端。"
        let alert = UIAlertController(title: "相册 · 作品与文件中控", message: message, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "知道了", style: .default))
        present(alert, animated: true)
    }

    private func showCleanupChoices(editingMove: Bool, anchor: UIView) {
        let current = editingMove ? CleanupPreferences.moveHours : CleanupPreferences.deleteHours
        let presets: [(Int, String)] = [
            (CleanupPreferences.manual, "手动"),
            (0, "立刻"),
            (1, "1 小时后"),
            (3, "3 小时后"),
            (6, "6 小时后"),
            (24, "24 小时后")
        ]
        let labels = presets.map { $0.1 } + ["自定义…"]
        let selected = presets.firstIndex { $0.0 == current } ?? -1
        liveQuickMenu.show(anchor: anchor, labels: labels, selected: selected) { [weak self] idx in
            guard let self = self else { return }
            if idx == presets.count {
                self.showCustomCleanupHours(editingMove: editingMove, current: current)
            } else {
                self.saveCleanupChoice(presets[idx].0, editingMove: editingMove)
            }
        }
    }

    private func showCustomCleanupHours(editingMove: Bool, current: Int) {
        let alert = UIAlertController(title: "自定义小时数",
                                      message: "请输入 0～720 的整数；0 表示立刻。",
                                      preferredStyle: .alert)
        alert.addTextField { field in
            field.text = "\(current >= 0 ? current : 1)"
            field.keyboardType = .numberPad
            field.clearButtonMode = .whileEditing
        }
        alert.addAction(UIAlertAction(title: "取消", style: .cancel))
        alert.addAction(UIAlertAction(title: "保存", style: .default) { [weak self, weak alert] _ in
            guard let text = alert?.textFields?.first?.text, let value = Int(text) else { return }
            self?.saveCleanupChoice(value, editingMove: editingMove)
        })
        present(alert, animated: true)
    }

    private func saveCleanupChoice(_ value: Int, editingMove: Bool) {
        let move = editingMove ? value : CleanupPreferences.moveHours
        let currentDelete = CleanupPreferences.deleteHours
        let delete = editingMove
            ? (value >= 0 && currentDelete >= 0 ? max(value, currentDelete) : currentDelete)
            : value
        guard CleanupPreferences.save(moveHours: move, deleteHours: delete) else {
            let failed = UIAlertController(title: "没有保存",
                                           message: "请选择“手动”或输入 0～720；彻底删除不能早于移入回收站。",
                                           preferredStyle: .alert)
            failed.addAction(UIAlertAction(title: "知道了", style: .default))
            present(failed, animated: true)
            return
        }
        library.refresh(showConfirmation: false)
        tableView.reloadData()
    }

    private func cleanupTimingText(_ hours: Int) -> String {
        if hours == CleanupPreferences.manual { return "手动" }
        return hours == 0 ? "立刻" : "\(hours) 小时后"
    }

    private let namePath = IndexPath(row: 0, section: 0)
    private let nameField = UITextField()
    private var originalName: String?
    private var previousLeft: UIBarButtonItem?
    private var previousPopEnabled = true
    private lazy var backEdge: UIScreenEdgePanGestureRecognizer = {
        let gesture = UIScreenEdgePanGestureRecognizer(target: self, action: #selector(nameEdge(_:)))
        gesture.edges = view.effectiveUserInterfaceLayoutDirection == .rightToLeft ? .right : .left
        return gesture
    }()
    private lazy var outsideTap = UITapGestureRecognizer(target: self, action: #selector(nameOutside(_:)))

    private func configureNameCell(_ cell: UITableViewCell) {
        cell.selectionStyle = .default
        if originalName != nil {
            cell.detailTextLabel?.text = nil
            cell.accessoryView = nameField
        } else {
            cell.detailTextLabel?.text = DeviceIdentity.name
            let pencil = UILabel()
            pencil.text = "✎"
            pencil.textColor = view.tintColor
            pencil.sizeToFit()
            cell.accessoryView = pencil
        }
    }

    private func promptForDeviceName() {
        if originalName == nil {
            originalName = DeviceIdentity.name
            nameField.text = originalName
            nameField.frame.size = CGSize(width: min(220, tableView.bounds.width * 0.5), height: 44)
            nameField.textAlignment = .right
            nameField.accessibilityLabel = "手机名称"
            nameField.clearButtonMode = .whileEditing
            nameField.returnKeyType = .done
            nameField.removeTarget(self, action: #selector(nameDone), for: .editingDidEndOnExit)
            nameField.addTarget(self, action: #selector(nameDone), for: .editingDidEndOnExit)
            previousLeft = navigationItem.leftBarButtonItem
            navigationItem.leftBarButtonItem = UIBarButtonItem(title: "‹ 返回", style: .plain, target: self, action: #selector(nameBack))
            previousPopEnabled = navigationController?.interactivePopGestureRecognizer?.isEnabled ?? true
            navigationController?.interactivePopGestureRecognizer?.isEnabled = false
            view.addGestureRecognizer(backEdge)
            outsideTap.cancelsTouchesInView = false
            view.addGestureRecognizer(outsideTap)
        }
        tableView.scrollToRow(at: namePath, at: .none, animated: false)
        tableView.layoutIfNeeded()
        if let cell = tableView.cellForRow(at: namePath) { configureNameCell(cell) }
        nameField.becomeFirstResponder()
    }

    @objc private func nameOutside(_ tap: UITapGestureRecognizer) {
        if tableView.indexPathForRow(at: tap.location(in: tableView)) == nil { leaveName {} }
    }
    @objc private func nameEdge(_ swipe: UIScreenEdgePanGestureRecognizer) {
        if swipe.state == .ended { nameBack() }
    }
    @objc private func nameBack() { leaveName { self.navigationController?.popViewController(animated: true) } }
    @objc private func nameDone() { leaveName {} }

    private func deferNameSwitch(_ sender: UISwitch) -> Bool {
        guard originalName != nil else { return false }
        let requested = sender.isOn
        sender.setOn(!requested, animated: false)
        leaveName {
            sender.setOn(requested, animated: false)
            sender.sendActions(for: .valueChanged)
            self.tableView.reloadData()
        }
        return true
    }

    private func leaveName(_ resume: @escaping () -> Void) {
        guard let original = originalName else { resume(); return }
        guard presentedViewController == nil else { return }
        let draft = nameField.text ?? ""
        func finish() {
            originalName = nil
            nameField.resignFirstResponder()
            view.removeGestureRecognizer(outsideTap)
            view.removeGestureRecognizer(backEdge)
            navigationItem.leftBarButtonItem = previousLeft
            navigationController?.interactivePopGestureRecognizer?.isEnabled = previousPopEnabled
            tableView.reloadData()
            resume()
        }
        guard draft.trimmingCharacters(in: .whitespacesAndNewlines) != original else { finish(); return }
        let alert = UIAlertController(title: "是否保存修改后的名称？", message: nil, preferredStyle: .alert)
        func afterDismiss(_ action: @escaping () -> Void) {
            alert.dismiss(animated: true, completion: action)
        }
        alert.addAction(UIAlertAction(title: "保存", style: .default) { _ in
            afterDismiss {
                do { try DeviceIdentity.saveName(draft); finish() }
                catch {
                    let errorAlert = UIAlertController(title: "没有保存", message: error.localizedDescription, preferredStyle: .alert)
                    errorAlert.addAction(UIAlertAction(title: "继续编辑", style: .default) { _ in self.promptForDeviceName() })
                    self.present(errorAlert, animated: true)
                }
            }
        })
        alert.addAction(UIAlertAction(title: "不保存", style: .destructive) { _ in afterDismiss(finish) })
        alert.addAction(UIAlertAction(title: "继续编辑", style: .cancel) { _ in afterDismiss { self.promptForDeviceName() } })
        present(alert, animated: true)
    }
}
