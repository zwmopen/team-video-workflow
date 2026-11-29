import UIKit
import CoreFoundation

final class TransferUsageView: UITableViewController {
    private var pcStatus = "待刷新"
    private var cloudStatus = "待刷新"
    private var configured = false
    private var accessStatus = "未知"
    private var latest: [String: Any]?
    private var computerUsage: [String: Any]?
    private var directUsage: [String: Any]?
    private var computerDevices: [[String: Any]]?
    private var directDevices: [[String: Any]]?
    private var updated = "尚无成功记录"
    private var attempt = 0
    private var waitPC = false
    private var waitCloud = false
    private var devices: [[String: Any]]?
    private let scope = UISegmentedControl(items: ["本机", "全部设备"])
    private let period = UISegmentedControl(items: ["今日", "本月"])
    private let selectors = UIStackView()

    init() {
        if #available(iOS 13.0, *) { super.init(style: .insetGrouped) }
        else { super.init(style: .grouped) }
    }

    required init?(coder: NSCoder) { return nil }

    override func viewDidLoad() {
        super.viewDidLoad()
        title = "传输用量"
        navigationItem.leftBarButtonItem = UIBarButtonItem(barButtonSystemItem: .done, target: self, action: #selector(close))
        navigationItem.rightBarButtonItem = UIBarButtonItem(title: "刷新", style: .plain, target: self, action: #selector(refresh))
        tableView.backgroundColor = AppColors.background
        scope.selectedSegmentIndex = 0
        period.selectedSegmentIndex = 0
        scope.addTarget(self, action: #selector(changeScope), for: .valueChanged)
        period.addTarget(self, action: #selector(changeScope), for: .valueChanged)
        selectors.axis = .vertical
        selectors.spacing = 8
        selectors.layoutMargins = UIEdgeInsets(top: 12, left: 16, bottom: 8, right: 16)
        selectors.isLayoutMarginsRelativeArrangement = true
        selectors.addArrangedSubview(scope)
        selectors.addArrangedSubview(period)
        refresh()
    }

    override func viewDidLayoutSubviews() {
        super.viewDidLayoutSubviews()
        let size = CGSize(width: tableView.bounds.width, height: scope.selectedSegmentIndex == 0 ? 98 : 54)
        if selectors.frame.size != size || tableView.tableHeaderView == nil {
            selectors.frame = CGRect(origin: .zero, size: size)
            tableView.tableHeaderView = selectors
        }
    }

    @objc private func changeScope() {
        period.isHidden = scope.selectedSegmentIndex != 0
        view.setNeedsLayout()
        tableView.reloadData()
    }

    @objc private func close() { dismiss(animated: true) }

    @objc private func refresh() {
        attempt += 1
        let id = attempt
        computerUsage = nil
        directUsage = nil
        computerDevices = nil
        directDevices = nil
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
                self.computerDevices = stats?["devices"] as? [[String: Any]]
                self.computerUsage = Self.cloudPayload(stats?["cloud"] as? [String: Any])
                self.updateSnapshot()
                self.render()
            }
        }
        if configured {
            DispatchQueue.global(qos: .utility).async { [weak self] in
                let result = Result { try RemoteRelayClient.fetchStats(RemoteRelayClient.ensureSession()) }
                DispatchQueue.main.async {
                    guard let self = self, self.attempt == id, self.waitCloud else { return }
                    self.waitCloud = false
                    switch result {
                    case .success(let reply):
                        self.accessStatus = "已验证可访问"
                        self.directUsage = Self.cloudPayload(reply)
                        self.cloudStatus = self.directUsage == nil ? "已连接，统计暂不可用" : "已连接并取得统计"
                        self.directDevices = self.directUsage?["devices"] as? [[String: Any]]
                        self.updateSnapshot()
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

    static func cloudPayload(_ response: [String: Any]?) -> [String: Any]? {
        guard let data = response?["stats"] as? [String: Any] ?? response,
              data["month"] is [String: Any] || data["r2"] is [String: Any] else { return nil }
        return data
    }

    private func updateSnapshot() {
        if let stats = directUsage ?? computerUsage {
            latest = stats
            updated = DateFormatter.localizedString(from: Date(), dateStyle: .short, timeStyle: .short)
                + (directUsage == nil ? " · 读取电脑快照，云端采集时间未知" : " · 手机直接刷新")
        }
        if let records = computerDevices, !records.isEmpty {
            devices = records
        } else if let records = directDevices ?? computerDevices {
            devices = records
        }
    }

    private func render() {
        navigationItem.rightBarButtonItem?.isEnabled = !waitPC && !waitCloud
        if !waitPC, !waitCloud, directUsage == nil, computerUsage == nil, latest != nil {
            updated = "刷新失败，保留上次用量记录"
        }
        tableView.reloadData()
    }

    static func number(_ value: Any?) -> NSNumber? {
        guard let n = value as? NSNumber, CFGetTypeID(n) != CFBooleanGetTypeID(),
              n.doubleValue.isFinite, n.doubleValue >= 0 else { return nil }
        return n
    }

    static func count(_ value: Any?) -> Int64? {
        guard let n = number(value) else { return nil }
        let count = n.int64Value
        guard count >= 0, n.compare(NSNumber(value: count)) == .orderedSame else { return nil }
        return count
    }

    private func bytes(_ value: Any?) -> String {
        guard let count = Self.count(value) else { return "未知" }
        return ByteCountFormatter.string(fromByteCount: count, countStyle: .binary)
    }

    private func quota(count: Any?, limit: Any?) -> String {
        let format: (Int64) -> String = {
            NumberFormatter.localizedString(from: NSNumber(value: $0), number: .decimal)
        }
        let used = Self.count(count).map { "\(format($0)) 次（估算）" } ?? "未知"
        guard let cap = Self.count(limit), cap > 0 else { return used }
        return used + " / \(format(cap)) 次"
    }

    private var rows: [[(String, String)]] {
        let month = latest?["month"] as? [String: Any]
        let storage = latest?["r2"] as? [String: Any]
        let quotas = storage?["quotas"] as? [String: Any]
        let cost = Self.number(storage?["estimatedCostUsd"]).map { String(format: "$%.4f 美元（估算）", $0.doubleValue) } ?? "未知"
        let deviceRows: [(String, String)] = (devices ?? []).enumerated().map { idx, item in
            let name = (item["deviceName"] as? String)?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
            let id = item["deviceId"] as? String
            return (name.isEmpty || name == id ? "设备 \(idx + 1)" : name,
                    "今日 \(bytes(item["todayBytes"])) · 本月 \(bytes(item["monthBytes"]))")
        }
        let localHistory = period.selectedSegmentIndex == 0
            ? TransferUsageHistory.shared.today() : TransferUsageHistory.shared.month()
        let local: (Int64?) -> String = { value in
            value.map { ByteCountFormatter.string(fromByteCount: $0, countStyle: .binary) } ?? "未知"
        }
        let storageAllowance = Self.count(quotas?["storageLimitBytes"]).map {
            ByteCountFormatter.string(fromByteCount: $0, countStyle: .binary) + "·月"
        } ?? "未知"
        var team = [
            ("本月统计总量", bytes(month?["bytes"])),
            ("本月经云端转发", bytes(month?["r2Bytes"])),
            ("云端当前暂存", bytes(storage?["activeBytes"])),
            ("免费存储额度", storageAllowance),
            ("本月写入等操作", quota(count: month?["classAOpsEst"], limit: quotas?["classALimit"])),
            ("本月读取等操作", quota(count: month?["classBOpsEst"], limit: quotas?["classBLimit"])),
            ("本月预估额外费用", cost),
        ]
        if storage?["quotaAlert80"] as? Bool == true {
            team.append(("用量提醒", "至少一项用量达到免费额度的 80%。"))
        }
        let status = [("云端授权配置", accessStatus),
                      ("电脑统计服务", pcStatus), ("手机访问云端", cloudStatus), ("云端数据更新时间", updated)]
        if scope.selectedSegmentIndex == 0 {
            return [
                [("接收总量", local(localHistory.total)), ("同一网络", local(localHistory.localNetwork)),
                 ("数据线", local(localHistory.usb)), ("设备直连", local(localHistory.peer)),
                 ("云端转发", local(localHistory.cloud))],
                status
            ]
        }
        return [team, deviceRows.isEmpty ? [("设备统计", devices == nil ? "未知" : "暂无设备记录")] : deviceRows, status]
    }

    override func numberOfSections(in tableView: UITableView) -> Int { scope.selectedSegmentIndex == 0 ? 2 : 3 }
    override func tableView(_ tableView: UITableView, numberOfRowsInSection section: Int) -> Int { rows[section].count }
    override func tableView(_ tableView: UITableView, titleForHeaderInSection section: Int) -> String? {
        (scope.selectedSegmentIndex == 0 ? ["本机接收记录", "当前状态"] : ["团队云端", "各设备用量", "当前状态"])[section]
    }
    override func tableView(_ tableView: UITableView, titleForFooterInSection section: Int) -> String? {
        guard scope.selectedSegmentIndex == 1, section == 0 else { return nil }
        return "存储按存放量和时长计费。当前暂存是这一刻的存量。云端下载不按流量收费。费用估算仅覆盖本应用的云端存储与操作，实际以账单为准。"
    }
    override func tableView(_ tableView: UITableView, cellForRowAt indexPath: IndexPath) -> UITableViewCell {
        let (name, value) = rows[indexPath.section][indexPath.row]
        let cell = UITableViewCell(style: .subtitle, reuseIdentifier: nil)
        cell.selectionStyle = .none
        cell.textLabel?.text = name
        cell.textLabel?.numberOfLines = 0
        cell.textLabel?.adjustsFontForContentSizeCategory = true
        cell.textLabel?.textColor = AppColors.text
        cell.backgroundColor = AppThemePreferences.isFlClashGlass ? AppColors.secondaryBackground : AppColors.background
        cell.detailTextLabel?.text = value
        cell.detailTextLabel?.textColor = AppColors.secondaryText
        cell.detailTextLabel?.numberOfLines = 0
        cell.detailTextLabel?.adjustsFontForContentSizeCategory = true
        return cell
    }
}
