import Foundation

enum TransferChannel: String, CaseIterable {
    case usb, lan, p2p, r2
}

enum TransferChannelPreferences {
    static let didChange = Notification.Name("TransferChannelPreferences.didChange")
    private static func key(_ channel: TransferChannel) -> String {
        "transfer.channels.p18.enabled." + channel.rawValue
    }

    static func isEnabled(_ channel: TransferChannel, defaults: UserDefaults = .standard) -> Bool {
        // A restored preference, relay credential or usage estimate is not a backend quota grant.
        guard channel != .r2 else { return false }
        guard defaults.object(forKey: key(channel)) != nil else { return true }
        return defaults.bool(forKey: key(channel))
    }

    @discardableResult
    static func setEnabled(_ enabled: Bool, for channel: TransferChannel, defaults: UserDefaults = .standard) -> Bool {
        guard channel != .r2 || !enabled else { return false }
        defaults.set(enabled, forKey: key(channel))
        NotificationCenter.default.post(name: didChange, object: channel)
        return true
    }
}
