import Foundation

final class TransferUsageHistory {
    enum Channel: String {
        case localNetwork, cloud, usb, peer
    }

    struct Snapshot {
        let total: Int64?
        let localNetwork: Int64?
        let cloud: Int64?
        let usb: Int64?
        let peer: Int64?
    }

    static let shared = TransferUsageHistory()
    private let defaults: UserDefaults
    private let lock = NSLock()
    private let storageKey = "usage.localReceived.v1"

    init(defaults: UserDefaults = .standard) {
        self.defaults = defaults
    }

    func record(bytes: Int64, channel: Channel, at date: Date = Date()) {
        guard bytes > 0 else { return }
        lock.lock()
        defer { lock.unlock() }
        let day = Self.dayKey(date)
        var state = load()
        var row = state[day] ?? [:]
        let prior = row[channel.rawValue]?.int64Value ?? 0
        let (sum, overflow) = prior.addingReportingOverflow(bytes)
        row[channel.rawValue] = NSNumber(value: overflow ? Int64.max : sum)
        state[day] = row
        for expired in state.keys.sorted().dropLast(35) {
            state.removeValue(forKey: expired)
        }
        defaults.set(state, forKey: storageKey)
    }

    func today(at date: Date = Date()) -> Snapshot {
        return snapshot(key: Self.dayKey(date))
    }

    func month(at date: Date = Date()) -> Snapshot {
        return snapshot(key: String(Self.dayKey(date).prefix(7)))
    }

    private func snapshot(key: String) -> Snapshot {
        lock.lock()
        defer { lock.unlock() }
        let entries = load().filter { $0.key.hasPrefix(key) }.values
        var totals: [String: Int64] = [:]
        for row in entries {
            for (channel, count) in row {
                let (sum, overflow) = (totals[channel] ?? 0).addingReportingOverflow(count.int64Value)
                totals[channel] = overflow ? Int64.max : sum
            }
        }
        let total = totals.values.reduce(Int64.zero) { partial, value in
            let (sum, overflow) = partial.addingReportingOverflow(value)
            return overflow ? Int64.max : sum
        }
        return Snapshot(total: totals.isEmpty ? nil : total,
                        localNetwork: totals[Channel.localNetwork.rawValue],
                        cloud: totals[Channel.cloud.rawValue],
                        usb: totals[Channel.usb.rawValue], peer: totals[Channel.peer.rawValue])
    }

    private func load() -> [String: [String: NSNumber]] {
        return defaults.dictionary(forKey: storageKey) as? [String: [String: NSNumber]] ?? [:]
    }

    static func albumChannel(for url: URL) -> Channel {
        return ["localhost", "127.0.0.1", "::1", "[::1]"].contains(url.host ?? "") ? .usb : .localNetwork
    }

    private static func dayKey(_ date: Date) -> String {
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.timeZone = TimeZone(secondsFromGMT: 0)
        formatter.dateFormat = "yyyy-MM-dd"
        return formatter.string(from: date)
    }
}
