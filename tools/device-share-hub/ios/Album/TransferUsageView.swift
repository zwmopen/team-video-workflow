import UIKit

final class TransferUsageView: UITableViewController {
    private var pcStatus = "待刷新"
    private var cloudStatus = "待刷新"
    private var configured = false
    private var accessStatus = "未知"
    private var latest: [String: Any]?
    private var fromComputer = false
    private var updated = "尚无成功记录"
    private var attempt = 0
    private var waitPC = false
    private var waitCloud = false
    private var devices: [[String: Any]]?

    private var selectedMonth = Date()
    private var pickerYear: Int?
    private var expanded = false
    private let calendar: Calendar = {
        var c = Calendar(identifier: .gregorian)
        c.timeZone = TimeZone(secondsFromGMT: 0) ?? .current
        return c
    }()
    private func key(_ date: Date) -> String {
        String(format: "%04d-%02d", calendar.component(.year, from: date), calendar.component(.month, from: date))
    }

    init() {
        if #available(iOS 13.0, *) { super.init(style: .insetGrouped) }
        else { super.init(style: .grouped) }
    }

    required init?(coder: NSCoder) { return nil }

    override func viewDidLoad() {
        super.viewDidLoad()
        title = "传输用量"
        navigationItem.leftBarButtonItem = UIBarButtonItem(image: backIcon(), style: .plain, target: self, action: #selector(close))
        navigationItem.rightBarButtonItem = UIBarButtonItem(barButtonSystemItem: .refresh, target: self, action: #selector(refresh))
        tableView.backgroundColor = AppColors.background
        navigationItem.leftBarButtonItem?.accessibilityLabel = "返回"
        tableView.rowHeight = UITableView.automaticDimension
        tableView.estimatedRowHeight = 52
        refresh()
    }

    @objc private func close() { dismiss(animated: true) }

    @objc private func refresh() {
        attempt += 1
        let id = attempt
        let period = key(selectedMonth)
        configured = RemoteRelayProfile.load() != nil
        accessStatus = configured ? "已配置，实际访问以检测结果为准" : "本机尚未配置"
        waitPC = true
        waitCloud = configured
        pcStatus = "正在刷新…"
        cloudStatus = configured ? "正在刷新…" : "未检查"
        render()
        OnlineGalleryClient.shared.fetchPcTransferStats { [weak self] stats in
            DispatchQueue.main.async {
                guard let self = self, self.attempt == id, self.waitPC else { return }
                self.waitPC = false
                self.pcStatus = stats == nil ? "未取得数据，请重试" : "已取得电脑统计"
                if period == self.key(Date()), self.devices == nil { self.devices = stats?["devices"] as? [[String: Any]] }
                if self.latest == nil || self.fromComputer,
                   let snapshot = stats?["cloud"] as? [String: Any],
                   snapshot["month"] != nil || snapshot["r2"] != nil {
                    self.receive(snapshot, computer: true)
                }
                self.render()
            }
        }
        if configured {
            DispatchQueue.global(qos: .utility).async { [weak self] in
                let result = Result { try RemoteRelayClient.fetchStats(RemoteRelayClient.ensureSession(), month: period) }
                DispatchQueue.main.async {
                    guard let self = self, self.attempt == id, self.waitCloud else { return }
                    self.waitCloud = false
                    switch result {
                    case .success(let reply):
                        self.cloudStatus = "已连接并取得统计"
                        self.accessStatus = "已验证可访问"
                        self.receive(reply, computer: false)
                        if reply["monthKey"] as? String == period { self.devices = reply["devices"] as? [[String: Any]] }
                    case .failure(let error):
                        if let relayError = error as? RemoteRelayError, case .approvalRequired = relayError {
                            self.accessStatus = "云端未接受当前授权"
                            self.cloudStatus = "已收到云端回应，访问被拒绝"
                        } else {
                            self.cloudStatus = "刷新失败，请重试"
                        }
                    }
                    self.render()
                }
            }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 9) { [weak self] in
            guard let self = self, self.attempt == id else { return }
            if self.waitPC { self.pcStatus = "刷新超时，请重试" }
            if self.waitCloud { self.cloudStatus = "刷新超时，请重试" }
            self.waitPC = false
            self.waitCloud = false
            self.render()
        }
    }

    private func receive(_ stats: [String: Any], computer: Bool) {
        latest = stats
        fromComputer = computer
        updated = DateFormatter.localizedString(from: Date(), dateStyle: .short, timeStyle: .short)
            + (computer ? " · 读取电脑转存，云端采集时间未知" : " · 手机直接刷新")
    }

    private func render() {
        navigationItem.rightBarButtonItem?.isEnabled = !waitPC && !waitCloud
        tableView.reloadData()
    }

    private func bytes(_ value: Any?) -> String {
        guard let n = value as? NSNumber, n.int64Value >= 0 else { return "未知" }
        return ByteCountFormatter.string(fromByteCount: n.int64Value, countStyle: .binary)
    }

    private func backIcon() -> UIImage {
        UIGraphicsImageRenderer(size: CGSize(width: 22, height: 22)).image { ctx in
            let c = ctx.cgContext
            c.scaleBy(x: 22/24, y: 22/24)
            c.setLineWidth(1.6); c.setLineCap(.round); c.setLineJoin(.round)
            c.move(to: CGPoint(x: 15, y: 5)); c.addLine(to: CGPoint(x: 8, y: 12)); c.addLine(to: CGPoint(x: 15, y: 19)); c.strokePath()
        }.withRenderingMode(.alwaysTemplate)
    }

    private func button(_ title: String, _ action: Selector, tag: Int = 0) -> UIButton {
        let b = UIButton(type: .system)
        b.setTitle(title, for: .normal); b.tag = tag
        b.addTarget(self, action: action, for: .touchUpInside)
        b.heightAnchor.constraint(greaterThanOrEqualToConstant: 44).isActive = true
        return b
    }
    private func label(_ text: String, _ style: UIFont.TextStyle = .body) -> UILabel {
        let l = UILabel(); l.text = text; l.numberOfLines = 0; l.textColor = AppColors.text
        l.font = .preferredFont(forTextStyle: style); l.adjustsFontForContentSizeCategory = true
        return l
    }
    private func stack(_ views: [UIView], vertical: Bool = false) -> UIStackView {
        let s = UIStackView(arrangedSubviews: views); s.axis = vertical ? .vertical : .horizontal
        s.spacing = 8; return s
    }
    private func cell(_ body: UIView) -> UITableViewCell {
        let cell = UITableViewCell(); cell.selectionStyle = .none
        body.translatesAutoresizingMaskIntoConstraints = false; cell.contentView.addSubview(body)
        let m = cell.contentView.layoutMarginsGuide
        NSLayoutConstraint.activate([body.leadingAnchor.constraint(equalTo: m.leadingAnchor), body.trailingAnchor.constraint(equalTo: m.trailingAnchor), body.topAnchor.constraint(equalTo: m.topAnchor), body.bottomAnchor.constraint(equalTo: m.bottomAnchor)])
        return cell
    }
    private func monthCell() -> UITableViewCell {
        let y = calendar.component(.year, from: selectedMonth), m = calendar.component(.month, from: selectedMonth)
        func bar(_ title: UIView, _ action: Selector, year: Bool) -> UIStackView {
            let prev = button("‹", action, tag: -1), next = button("›", action, tag: 1)
            prev.accessibilityLabel = year ? "上一年" : "上个月"; next.accessibilityLabel = year ? "下一年" : "下个月"
            for b in [prev, next] { b.widthAnchor.constraint(equalToConstant: 44).isActive = true }
            return stack([prev, title, next])
        }
        let body = stack([bar(button("\(y) 年 \(m) 月 ﹀", #selector(togglePicker)), #selector(shiftMonth(_:)), year: false)], vertical: true)
        if let year = pickerYear {
            let title = label("\(year) 年"); title.textAlignment = .center
            body.addArrangedSubview(bar(title, #selector(shiftYear(_:)), year: true))
            for r in 0..<3 {
                let buttons = (1...4).map { i -> UIButton in
                    let n = r * 4 + i, b = button("\(n)月", #selector(pick(_:)), tag: n)
                    if n == m && year == y { b.backgroundColor = AppColors.sharedBackground; b.accessibilityTraits.insert(.selected) }
                    return b
                }
                let row = stack(buttons); row.distribution = .fillEqually; body.addArrangedSubview(row)
            }
        }
        let h = TransferUsageHistory.shared.month(at: selectedMonth)
        func tile(_ title: String, _ n: Int64?, large: Bool = false) -> UIView {
            let v = stack([label(title, .caption1), label(bytes(n), large ? .title1 : .headline)], vertical: true)
            v.isLayoutMarginsRelativeArrangement = true; v.layoutMargins = UIEdgeInsets(top: 8, left: 8, bottom: 8, right: 8)
            return v
        }
        body.addArrangedSubview(tile("本机接收总量", h.total, large: true))
        for pair in [[tile("USB", h.usb), tile("局域网", h.localNetwork)], [tile("P2P", h.p2p), tile("R2 云端", h.r2)]] {
            let row = stack(pair); row.distribution = .fillEqually; body.addArrangedSubview(row)
        }
        return cell(body)
    }
    @objc private func togglePicker() { pickerYear = pickerYear == nil ? calendar.component(.year, from: selectedMonth) : nil; render() }
    @objc private func shiftYear(_ b: UIButton) { pickerYear = min(9999, max(1, (pickerYear ?? 1) + b.tag)); render() }
    @objc private func pick(_ b: UIButton) { select(calendar.date(from: DateComponents(year: pickerYear, month: b.tag, day: 1))) }
    @objc private func shiftMonth(_ b: UIButton) {
        let first = calendar.dateInterval(of: .month, for: selectedMonth)?.start ?? selectedMonth
        select(calendar.date(byAdding: .month, value: b.tag, to: first))
    }
    private func select(_ date: Date?) {
        guard let date = date else { return }; selectedMonth = date; pickerYear = nil; devices = nil; refresh()
    }
    private var statusRows: [(String, String)] {
        let h = TransferUsageHistory.shared.today()
        return [("云端授权配置", accessStatus), ("电脑统计服务", pcStatus), ("手机访问云端", cloudStatus), ("数据更新时间", updated), ("今日已接收（当前日）", bytes(h.total)), ("今日同一网络（当前日）", bytes(h.localNetwork)), ("今日经云端接收（当前日）", bytes(h.cloud))]
    }
    override func numberOfSections(in tableView: UITableView) -> Int { 4 }
    override func tableView(_ tableView: UITableView, numberOfRowsInSection section: Int) -> Int {
        [1, 7, max(1, devices?.count ?? 0), expanded ? 8 : 1][section]
    }
    override func tableView(_ tableView: UITableView, titleForHeaderInSection section: Int) -> String? {
        [nil, "团队云端 · R2", "各设备用量", nil][section]
    }
    override func tableView(_ tableView: UITableView, cellForRowAt indexPath: IndexPath) -> UITableViewCell {
        let i = indexPath.row
        if indexPath.section == 0 { return monthCell() }
        if indexPath.section == 1 { return summaryCell(i) }
        var name: String, value: String
        if indexPath.section == 2 {
            let device = devices?.indices.contains(i) == true ? devices?[i] : nil
            name = device?["deviceName"] as? String ?? (device == nil ? "设备统计" : "设备 \(i + 1)")
            value = bytes(device?["monthBytes"])
        } else if i == 0 { name = "连接与统计状态"; value = expanded ? "⌄" : "›" }
        else { (name, value) = statusRows[i - 1] }
        let v = label(value, .subheadline); v.textAlignment = .right
        return cell(stack([label(name), v]))
    }
    override func tableView(_ tableView: UITableView, didSelectRowAt indexPath: IndexPath) {
        if indexPath.section == 1 {
            let detail = R2DetailView(); detail.selectedMonth = selectedMonth
            navigationController?.pushViewController(detail, animated: true)
        } else if indexPath.section == 3 && indexPath.row == 0 { expanded.toggle(); render() }
    }
    private func summaryCell(_ i: Int) -> UITableViewCell {
        let period = key(selectedMonth)
        let metrics = R2UsageMetrics(stats: latest ?? [:], month: period)
        if (3...5).contains(i) {
            let j = i - 3
            let ratio = [metrics.storageRatio, metrics.classARatio, metrics.classBRatio][j]
            let limit = [10.0, 1_000_000, 10_000_000][j], unit = j == 0 ? "GB-month" : "次"
            let percent = ratio.map { $0 > 0 && $0 < 0.001 ? "<0.1%" : String(format: "%.1f%%", $0 * 100) } ?? "未知"
            let p = label(percent, .subheadline); p.textAlignment = .right
            let used = ratio.map { String(format: j == 0 ? "%.2f" : "%.0f", $0 * limit) } ?? "—"
            let track = UIProgressView(progressViewStyle: .default)
            track.progress = Float(min(1, max(0, ratio ?? 0)))
            track.progressTintColor = (ratio ?? 0) >= 1 ? .systemRed : ((ratio ?? 0) >= 0.8 ? .systemOrange : .systemGreen)
            return cell(stack([stack([label(["标准存储", "A 类操作", "B 类操作"][j]), p]), label("\(used) / \(Int(limit)) \(unit)", .caption1), track], vertical: true))
        }
        let month = latest?["monthKey"] as? String == period ? latest?["month"] as? [String: Any] : nil
        let rows = [("Cloudflare R2", ""), ("当月传输量", bytes(month?["r2Bytes"]) + " · 出站免费"), ("当前存储（实时）", bytes(metrics.activeBytes)), ("当月已用 R2 费用估算", metrics.costUSD.map { String(format: "$%.2f USD", $0) } ?? "未知")]
        let (title, value) = rows[min(i, 3)]
        let v = label(value, .subheadline); v.textAlignment = .right
        let c = cell(stack([label(title), v])); if i == 0 || i == 6 { c.accessoryType = .disclosureIndicator }; return c
    }
}
