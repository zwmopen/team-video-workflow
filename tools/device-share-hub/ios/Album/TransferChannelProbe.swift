extension TransferChannelPreferences {
    @available(iOS 13.0, *)
    static func probe(_ channel: TransferChannel) async -> String {
        // A discovery record is not authorization to contact that peer.
        switch channel {
        case .usb, .lan, .p2p, .r2:
            return "不可用：没有可验证的已授权通道"
        }
    }
}
