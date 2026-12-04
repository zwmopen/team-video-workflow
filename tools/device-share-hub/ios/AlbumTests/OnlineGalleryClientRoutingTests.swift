import XCTest
@testable import Album

final class OnlineGalleryClientRoutingTests: XCTestCase {
    private let defaults = UserDefaults.standard

    func testAutoStrategyPrefersLanOverLoopback() {
        let prevStrategy = RemoteRelayProfile.transportStrategy
        let prevLan = TransferChannelPreferences.isEnabled(.lan)
        let prevUsb = TransferChannelPreferences.isEnabled(.usb)
        let prevBeaconUrl = defaults.object(forKey: "online.gallery.beacon_url")
        let prevBeaconAt = defaults.object(forKey: "online.gallery.beacon_at")
        let prevLastGood = defaults.object(forKey: "online.gallery.last_good_url")
        defer {
            RemoteRelayProfile.transportStrategy = prevStrategy
            TransferChannelPreferences.setEnabled(prevLan, for: .lan)
            TransferChannelPreferences.setEnabled(prevUsb, for: .usb)
            if let prevBeaconUrl { defaults.set(prevBeaconUrl, forKey: "online.gallery.beacon_url") } else { defaults.removeObject(forKey: "online.gallery.beacon_url") }
            if let prevBeaconAt { defaults.set(prevBeaconAt, forKey: "online.gallery.beacon_at") } else { defaults.removeObject(forKey: "online.gallery.beacon_at") }
            if let prevLastGood { defaults.set(prevLastGood, forKey: "online.gallery.last_good_url") } else { defaults.removeObject(forKey: "online.gallery.last_good_url") }
            OnlineGalleryClient.shared.clearManualBaseUrl()
            OnlineGalleryClient.shared.clearLanHealthy()
            OnlineGalleryClient.shared.invalidateBaseUrl()
        }

        RemoteRelayProfile.transportStrategy = .auto
        TransferChannelPreferences.setEnabled(true, for: .lan)
        TransferChannelPreferences.setEnabled(true, for: .usb)

        let client = OnlineGalleryClient.shared
        client.clearManualBaseUrl()
        client.applyDiscoveredBaseUrl("http://192.168.10.226:45835")

        XCTAssertEqual(client.resolveBaseUrl(), "http://192.168.10.226:45835")
    }

    func testLanHealthyTrackingAndReset() {
        let client = OnlineGalleryClient.shared
        defer {
            client.clearLanHealthy()
        }

        client.clearLanHealthy()
        XCTAssertFalse(client.isLanHealthyRecently())

        client.markLanHealthy()
        XCTAssertTrue(client.isLanHealthyRecently())

        client.clearLanHealthy()
        XCTAssertFalse(client.isLanHealthyRecently())
    }

    func testColdStartDoesNotForceRemoteFirstWithLanEnabled() {
        let prevStrategy = RemoteRelayProfile.transportStrategy
        let prevLan = TransferChannelPreferences.isEnabled(.lan)
        let prevUsb = TransferChannelPreferences.isEnabled(.usb)
        defer {
            RemoteRelayProfile.transportStrategy = prevStrategy
            TransferChannelPreferences.setEnabled(prevLan, for: .lan)
            TransferChannelPreferences.setEnabled(prevUsb, for: .usb)
            OnlineGalleryClient.shared.clearLanHealthy()
        }

        RemoteRelayProfile.transportStrategy = .auto
        TransferChannelPreferences.setEnabled(true, for: .lan)
        TransferChannelPreferences.setEnabled(true, for: .usb)
        OnlineGalleryClient.shared.clearLanHealthy()

        XCTAssertFalse(OnlineGalleryClient.shared.shouldTryRemoteFirst())
    }

    func testOnlineWorkEntryPreservesSourceImagesAlignment() {
        let aligned = OnlineWorkEntry.from(dict: [
            "id": "w_1",
            "title": "测试作品",
            "images": ["p1.png", "p2.png"],
            "sourceImages": ["s1.jpg", ""]
        ])
        XCTAssertEqual(aligned?.id, "w_1")
        XCTAssertEqual(aligned?.images, ["p1.png", "p2.png"])
        XCTAssertEqual(aligned?.sourceImages, ["s1.jpg", ""])
        XCTAssertEqual(aligned?.hasSourceCompare, true)

        let noSources = OnlineWorkEntry.from(dict: [
            "id": "w_2",
            "title": "无原图作品",
            "images": ["p1.png"],
            "sourceImages": []
        ])
        XCTAssertEqual(noSources?.id, "w_2")
        XCTAssertEqual(noSources?.sourceImages, [""])
        XCTAssertEqual(noSources?.hasSourceCompare, false)
    }
}
