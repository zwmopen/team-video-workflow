import Foundation

extension TransferChannelPreferences {
    private static let orderKey = "transfer.channels.p18.order"
    private static func normalized(_ channels: [TransferChannel]) -> [TransferChannel] {
        var seen = Set<TransferChannel>()
        return (channels + TransferChannel.allCases).filter { seen.insert($0).inserted }
    }

    static var autoOrder: [TransferChannel] { savedOrder(defaults: .standard) }
    static func savedOrder(defaults: UserDefaults) -> [TransferChannel] {
        normalized((defaults.stringArray(forKey: orderKey) ?? []).compactMap(TransferChannel.init(rawValue:)))
    }
    static func setAutoOrder(_ channels: [TransferChannel], defaults: UserDefaults = .standard) {
        defaults.set(normalized(channels).map { $0.rawValue }, forKey: orderKey)
        NotificationCenter.default.post(name: didChange, object: nil)
    }

    static func orderedChannels(strategy: RemoteTransportStrategy, defaults: UserDefaults = .standard) -> [TransferChannel] {
        let first: [TransferChannel]
        switch strategy {
        case .auto: first = []
        case .usbFirst: first = [.usb]
        case .lanFirst: first = [.lan]
        case .p2pFirst: first = [.p2p]
        case .r2First: first = [.r2]
        }
        return normalized(first + savedOrder(defaults: defaults)).filter { isEnabled($0, defaults: defaults) }
    }

    private static func timeoutKey(_ channel: TransferChannel) -> String {
        "transfer.channels.p18.timeout." + channel.rawValue
    }
    static func configuredTimeout(for channel: TransferChannel, defaults: UserDefaults = .standard) -> TimeInterval? {
        guard let value = (defaults.object(forKey: timeoutKey(channel)) as? NSNumber)?.doubleValue,
              (3...60).contains(value) else { return nil }
        return value
    }
    static func timeout(for channel: TransferChannel, defaults: UserDefaults = .standard) -> TimeInterval {
        if let value = configuredTimeout(for: channel, defaults: defaults) { return value }
        switch channel {
        case .usb, .lan: return 30 // Request timeout; the outer wait has a separate 15-second allowance.
        case .p2p: return 20 // P2PTransferEngine connect deadline
        case .r2: return 8 // RemoteRelayClient connect deadline
        }
    }
    static func setTimeout(_ seconds: TimeInterval, for channel: TransferChannel, defaults: UserDefaults = .standard) {
        guard seconds.isFinite else { return }
        defaults.set(min(60, max(3, seconds)), forKey: timeoutKey(channel))
        NotificationCenter.default.post(name: didChange, object: channel)
    }
}
