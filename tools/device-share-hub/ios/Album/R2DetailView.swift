import UIKit

final class R2DetailView: UITableViewController {
    private static let formatter: DateFormatter = {
        let f = DateFormatter(); f.locale = Locale(identifier: "en_US_POSIX")
        f.timeZone = TimeZone(secondsFromGMT: 0); f.dateFormat = "yyyy-MM"; return f
    }()
    var selectedMonth = Date() { didSet { if isViewLoaded && Self.formatter.string(from: oldValue) != month { refresh() } } }
    private var month: String { Self.formatter.string(from: selectedMonth) }
    private var expanded = false
    private var metrics: R2UsageMetrics?
    private var generation = 0
    private var status = "尚未读取"
    private var profile: RemoteRelayProfile.Stored?
    private var enabled: Bool { TransferChannelPreferences.isEnabled(.r2) }

    init(month: String? = nil) {
        if let key = month, let date = Self.formatter.date(from: key) { selectedMonth = date }
        if #available(iOS 13, *) { super.init(style: .insetGrouped) } else { super.init(style: .grouped) }
    }
    required init?(coder: NSCoder) { return nil }
    override func viewDidLoad() {
        super.viewDidLoad(); title = "Cloudflare R2"
        navigationItem.rightBarButtonItem = UIBarButtonItem(barButtonSystemItem: .refresh, target: self, action: #selector(refresh))
        tableView.backgroundColor = AppColors.background
        refresh()
    }
    @objc private func refresh() { readStats(probe: false) }
    private func readStats(probe: Bool) {
        generation += 1
        let id = generation, key = month
        profile = RemoteRelayProfile.load(); metrics = nil
        guard profile != nil, !probe || enabled else {
            status = probe && !enabled ? "通道已关闭，未检测" : "未配置授权，统计未知"; tableView.reloadData(); return
        }
        status = "正在读取…"; tableView.reloadData()
        DispatchQueue.global(qos: .utility).async { [weak self] in
            let result = Result { () throws -> R2UsageMetrics in
                if probe && !TransferChannelPreferences.isEnabled(.r2) { throw RemoteRelayError.remote("通道已关闭") }
                let session = try RemoteRelayClient.ensureSession()
                if probe && !TransferChannelPreferences.isEnabled(.r2) { throw RemoteRelayError.remote("通道已关闭") }
                return R2UsageMetrics(stats: try RemoteRelayClient.fetchStats(session, month: key), month: key)
            }
            DispatchQueue.main.async {
                guard let self = self, id == self.generation else { return }
                switch result {
                case .success(let value): self.metrics = value; self.status = "统计服务可访问（不检测文件传输）"
                case .failure: self.status = "无法读取统计，请检查网络及授权"
                }; self.tableView.reloadData()
            }
        }
    }
    override func numberOfSections(in tableView: UITableView) -> Int { 4 }
    override func tableView(_ tableView: UITableView, numberOfRowsInSection section: Int) -> Int { [expanded ? 9 : 4, 7, 5, 1][section] }
    override func tableView(_ tableView: UITableView, titleForHeaderInSection section: Int) -> String? { ["服务控制", "当月资源用量", "费用统计", nil][section] }
    override func tableView(_ tableView: UITableView, titleForFooterInSection section: Int) -> String? {
        if section == 0 { return "80% 为本应用保护线，不是官方停机线。关闭文件中转不取消订阅；已存对象仍可能计费。" }
        if section == 2 { return "仅估算 R2 Standard 存储与 A/B 类操作。出站流量免费；低频存储、Workers 等另计。以官方账单为准。" }; return nil
    }
    private func bytes(_ value: Double?) -> String { value.map { ByteCountFormatter.string(fromByteCount: Int64(min($0, Double(Int64.max).nextDown)), countStyle: .decimal) } ?? "未知" }
    static func percentage(_ ratio: Double?) -> String {
        guard let r = ratio else { return "未知" }; if r > 0 && r < 0.001 { return "<0.1%" }; return String(format: "%.1f%%", floor(r * 1000) / 10)
    }
    override func tableView(_ tableView: UITableView, cellForRowAt p: IndexPath) -> UITableViewCell {
        let cell = UITableViewCell(style: .subtitle, reuseIdentifier: nil)
        cell.detailTextLabel?.numberOfLines = 0; cell.selectionStyle = .none
        let r = p.row
        switch p.section {
        case 0:
            cell.textLabel?.text = ["启用 R2", "实际状态", "免费额度自动保护", "授权与连接配置", "服务地址", "工作区", "设备授权", "存储配置", "检测连接"][r]
            if r == 0 { let s = UISwitch(); s.isOn = enabled; s.accessibilityLabel = "启用 R2"; s.addTarget(self, action: #selector(toggle(_:)), for: .valueChanged); cell.accessoryView = s }
            if r == 1 { cell.detailTextLabel?.text = (enabled ? "文件中转已启用 · " : "文件中转已关闭 · ") + status }
            if r == 2 { cell.detailTextLabel?.text = "80% 自动关闭 · 固定启用；恢复后需手动开启" }
            if r == 3 { cell.accessoryType = expanded ? .checkmark : .disclosureIndicator }
            if r == 4 { cell.detailTextLabel?.text = profile.flatMap { URLComponents(string: $0.endpoint)?.host } ?? "未知" }
            if r == 5 { cell.detailTextLabel?.text = profile?.certificate["workspaceId"] as? String ?? "未知" }
            if r == 6 { cell.detailTextLabel?.text = profile == nil ? "未配置" : "已配置设备凭证" }
            if r == 7 { cell.detailTextLabel?.text = "由服务端管理；存储类别未经核验" }
        case 1:
            cell.textLabel?.text = ["账期", "文件上传", "文件下载", "当前存储（实时）", "标准存储计费用量", "A 类操作", "B 类操作"][r]
            if r == 0 { cell.detailTextLabel?.text = month; cell.accessoryType = .disclosureIndicator }
            if (1...3).contains(r) { cell.detailTextLabel?.text = bytes([metrics?.uploadBytes, metrics?.downloadBytes, metrics?.activeBytes][r-1]) }
            if r >= 4 {
                let ratio = [metrics?.storageRatio, metrics?.classARatio, metrics?.classBRatio][r-4]
                let limit = [10.0, 1_000_000, 10_000_000][r-4], unit = r == 4 ? " GB-month" : " 次"
                let used = ratio.map { String(format: r == 4 ? "%.3g" : "%.0f", $0 * limit) } ?? "未知"
                cell.detailTextLabel?.text = "账号：\(used) / \(Int(limit))\(unit) · \(Self.percentage(ratio))"
                if let v = ratio { let bar = UIProgressView(progressViewStyle: .default); bar.frame.size.width = 50; bar.transform = CGAffineTransform(scaleX: 1, y: 3); bar.progress = Float(min(v, 1)); bar.progressTintColor = v >= 1 ? .systemRed : (v >= 0.8 ? .systemOrange : view.tintColor); cell.accessoryView = bar }
            }
        case 2:
            cell.textLabel?.text = ["当月账号费用估算", "标准存储费用", "A 类操作费用", "B 类操作费用", "R2 直接出站流量费用"][r]
            let cost: Double?
            switch r {
            case 0: cost = metrics?.costUSD
            case 1: cost = metrics?.storageRatio.map { max(0, ceil($0 * 10 - 10)) * 0.015 }
            case 2: cost = metrics?.classARatio.map { max(0, ceil($0 - 1)) * 4.50 }
            case 3: cost = metrics?.classBRatio.map { max(0, ceil(($0 - 1) * 10)) * 0.36 }
            default: cost = 0
            }
            cell.detailTextLabel?.text = cost.map { String(format: "USD %.3f", $0) } ?? "未知"
        default: cell.textLabel?.text = "打开 Cloudflare 控制台"; cell.accessoryType = .disclosureIndicator
        }; return cell
    }
    @objc private func toggle(_ sender: UISwitch) {
        if !TransferChannelPreferences.setEnabled(sender.isOn, for: .r2) { status = "未获得当前账期授权，不能启用" }; sender.isOn = enabled; tableView.reloadData()
    }
    override func tableView(_ tableView: UITableView, didSelectRowAt p: IndexPath) {
        switch (p.section, p.row) {
        case (0, 3): expanded.toggle(); tableView.reloadData()
        case (0, 8): readStats(probe: true)
        case (1, 0):
            let sheet = UIAlertController(title: month, message: "选择账期", preferredStyle: .actionSheet)
            var calendar = Calendar(identifier: .gregorian); calendar.timeZone = Self.formatter.timeZone
            for offset in [-1, 1] {
                guard let first = Self.formatter.date(from: month), let date = calendar.date(byAdding: .month, value: offset, to: first), date <= Date() else { continue }
                sheet.addAction(UIAlertAction(title: Self.formatter.string(from: date), style: .default) { [weak self] _ in self?.selectedMonth = date })
            }; sheet.addAction(UIAlertAction(title: "取消", style: .cancel)); sheet.popoverPresentationController?.sourceView = tableView.cellForRow(at: p); present(sheet, animated: true)
        case (3, 0): if let url = URL(string: "https://dash.cloudflare.com/") { UIApplication.shared.open(url) }
        default: break
        }
    }
}
