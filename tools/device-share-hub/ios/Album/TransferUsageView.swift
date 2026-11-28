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
        refresh()
    }

    @objc private func close() { dismiss(animated: true) }

    @objc private func refresh() {
        attempt += 1
        let id = attempt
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
                if let records = stats?["devices"] as? [[String: Any]] { self.devices = records }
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
                let result = Result { try RemoteRelayClient.fetchStats(RemoteRelayClient.ensureSession()) }
                DispatchQueue.main.async {
                    guard let self = self, self.attempt == id, self.waitCloud else { return }
                    self.waitCloud = false
                    switch result {
                    case .success(let reply):
                        self.cloudStatus = "已连接并取得统计"
                        self.accessStatus = "已验证可访问"
                        self.receive(reply, computer: false)
                        if self.devices == nil { self.devices = reply["devices"] as? [[String: Any]] }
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

    private var rows: [[(String, String)]] {
        let month = latest?["month"] as? [String: Any]
        let storage = latest?["r2"] as? [String: Any]
        let a = month?["classAOpsEst"] as? NSNumber
        let b = month?["classBOpsEst"] as? NSNumber
        let requests = a.flatMap { first in b.map { "\(first.int64Value + $0.int64Value) 次（估算）" } } ?? "未知"
        let cost = (storage?["estimatedCostUsd"] as? NSNumber).map { String(format: "$%.2f USD（估算）", $0.doubleValue) } ?? "未知"
        let deviceRows: [(String, String)] = (devices ?? []).enumerated().map { idx, item in
            let name = (item["deviceName"] as? String)?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
            return (name.isEmpty ? "设备 \(idx + 1)" : name,
                    "今日 \(bytes(item["todayBytes"])) · 本月 \(bytes(item["monthBytes"]))")
        }
        let today = TransferUsageHistory.shared.today()
        let monthHistory = TransferUsageHistory.shared.month()
        let local: (Int64?) -> String = { value in
            value.map { ByteCountFormatter.string(fromByteCount: $0, countStyle: .binary) } ?? "未知"
        }
        return [
            [("今日已接收", local(today.total)), ("今日同一网络", local(today.localNetwork)),
             ("今日经云端接收", local(today.cloud)), ("本月已接收", local(monthHistory.total))],
            [("云端授权配置", accessStatus),
             ("电脑统计服务", pcStatus), ("手机访问云端", cloudStatus), ("云端数据更新时间", updated)],
            [("团队本月总传输", bytes(month?["bytes"])), ("当前存储", bytes(storage?["activeBytes"])),
             ("本月请求次数", requests), ("预计费用", cost)],
            deviceRows.isEmpty ? [("设备统计", devices == nil ? "未知" : "暂无设备记录")] : deviceRows
        ]
    }

    override func numberOfSections(in tableView: UITableView) -> Int { 4 }
    override func tableView(_ tableView: UITableView, numberOfRowsInSection section: Int) -> Int { rows[section].count }
    override func tableView(_ tableView: UITableView, titleForHeaderInSection section: Int) -> String? {
        ["本机记录", "当前状态", "团队云端", "各设备用量"][section]
    }
    override func tableView(_ tableView: UITableView, cellForRowAt indexPath: IndexPath) -> UITableViewCell {
        let (name, value) = rows[indexPath.section][indexPath.row]
        let cell = UITableViewCell(style: .subtitle, reuseIdentifier: nil)
        cell.selectionStyle = .none
        cell.textLabel?.text = name
        cell.textLabel?.textColor = AppColors.text
        cell.backgroundColor = AppThemePreferences.isFlClashGlass ? AppColors.secondaryBackground : AppColors.background
        cell.detailTextLabel?.text = value
        cell.detailTextLabel?.textColor = AppColors.secondaryText
        cell.detailTextLabel?.numberOfLines = 0
        return cell
    }
}
