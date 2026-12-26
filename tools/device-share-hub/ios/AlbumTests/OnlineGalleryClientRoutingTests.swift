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

    func testHostPinningRejectsOtherPcAndPreservesPairedHost() {
        let client = OnlineGalleryClient.shared
        let prevManual = defaults.object(forKey: OnlineGalleryClient.prefManualUrlKey)
        let prevBeacon = defaults.object(forKey: OnlineGalleryClient.prefBeaconUrlKey)
        let prevBeaconAt = defaults.object(forKey: OnlineGalleryClient.prefBeaconAtKey)
        let prevLastGood = defaults.object(forKey: OnlineGalleryClient.prefLastGoodKey)
        let prevHostId = defaults.object(forKey: OnlineGalleryClient.prefPairedHostIdKey)
        let prevHostName = defaults.object(forKey: OnlineGalleryClient.prefPairedHostNameKey)
        defer {
            if let prevManual { defaults.set(prevManual, forKey: OnlineGalleryClient.prefManualUrlKey) } else { defaults.removeObject(forKey: OnlineGalleryClient.prefManualUrlKey) }
            if let prevBeacon { defaults.set(prevBeacon, forKey: OnlineGalleryClient.prefBeaconUrlKey) } else { defaults.removeObject(forKey: OnlineGalleryClient.prefBeaconUrlKey) }
            if let prevBeaconAt { defaults.set(prevBeaconAt, forKey: OnlineGalleryClient.prefBeaconAtKey) } else { defaults.removeObject(forKey: OnlineGalleryClient.prefBeaconAtKey) }
            if let prevLastGood { defaults.set(prevLastGood, forKey: OnlineGalleryClient.prefLastGoodKey) } else { defaults.removeObject(forKey: OnlineGalleryClient.prefLastGoodKey) }
            if let prevHostId { defaults.set(prevHostId, forKey: OnlineGalleryClient.prefPairedHostIdKey) } else { defaults.removeObject(forKey: OnlineGalleryClient.prefPairedHostIdKey) }
            if let prevHostName { defaults.set(prevHostName, forKey: OnlineGalleryClient.prefPairedHostNameKey) } else { defaults.removeObject(forKey: OnlineGalleryClient.prefPairedHostNameKey) }
            client.invalidateBaseUrl()
        }

        XCTAssertTrue(OnlineGalleryClient.shouldAcceptBeaconHost(pairedHostId: "", incomingHostId: "host-a"))
        XCTAssertTrue(OnlineGalleryClient.shouldAcceptBeaconHost(pairedHostId: "host-a", incomingHostId: "host-a"))
        XCTAssertFalse(OnlineGalleryClient.shouldAcceptBeaconHost(pairedHostId: "host-a", incomingHostId: "host-b"))
        XCTAssertTrue(OnlineGalleryClient.shouldAcceptBeaconHost(pairedHostId: "host-a", incomingHostId: ""))

        client.clearPairedHost()
        client.applyDiscoveredBaseUrl("http://192.168.10.226:45835", hostId: "host-a", hostName: "ZWM-PC")
        XCTAssertEqual(client.pairedHostId, "host-a")
        XCTAssertEqual(client.resolveBaseUrl(), "http://192.168.10.226:45835")

        // Colleague PC-B beacon must NOT overwrite paired PC-A address
        client.applyDiscoveredBaseUrl("http://192.168.10.99:45835", hostId: "host-b", hostName: "COLLEAGUE-PC")
        XCTAssertEqual(client.pairedHostId, "host-a")
        XCTAssertEqual(client.resolveBaseUrl(), "http://192.168.10.226:45835")

        // PC-A IP change with same hostId MUST update address
        client.applyDiscoveredBaseUrl("http://192.168.10.228:45835", hostId: "host-a", hostName: "ZWM-PC")
        XCTAssertEqual(client.resolveBaseUrl(), "http://192.168.10.228:45835")

        let parsed = LanDiscovery.parseBeaconPayload(fromBeaconJSON: "{\"service\":\"DeviceShareHub-OnlineGallery\",\"url\":\"http://192.168.10.228:45835\",\"hostId\":\"host-a\",\"hostName\":\"ZWM-PC\"}")
        XCTAssertEqual(parsed?.hostId, "host-a")
        XCTAssertEqual(parsed?.hostName, "ZWM-PC")

        let nowMs: Double = 1_000_000
        let saved = [
            OnlineGalleryClient.SavedPcHost(hostId: "host-a", hostName: "旧名字A", url: "http://192.168.10.226:45835", lastSeenMs: nowMs - 120_000),
            OnlineGalleryClient.SavedPcHost(hostId: "host-b", hostName: "电脑B", url: "http://192.168.10.88:45835", lastSeenMs: nowMs - 5_000)
        ]
        let discovered = [
            OnlineGalleryClient.SavedPcHost(hostId: "host-a", hostName: "我的主机A", url: "http://192.168.10.229:45835", lastSeenMs: nowMs - 1_000)
        ]
        let merged = OnlineGalleryClient.mergeHostLists(saved: saved, discovered: discovered, nowMs: nowMs)
        XCTAssertEqual(merged.count, 2)
        XCTAssertEqual(merged[0].hostId, "host-a")
        XCTAssertEqual(merged[0].hostName, "我的主机A")
        XCTAssertEqual(merged[0].url, "http://192.168.10.229:45835")
        XCTAssertTrue(merged[0].isOnline(at: nowMs))

        client.switchToHost(OnlineGalleryClient.SavedPcHost(hostId: "host-b", hostName: "电脑B", url: "http://192.168.10.88:45835", lastSeenMs: nowMs))
        XCTAssertEqual(client.pairedHostId, "host-b")
        XCTAssertEqual(client.resolveBaseUrl(), "http://192.168.10.88:45835")

        client.unlockPairedHost()
        XCTAssertEqual(client.pairedHostId, "")
    }

    func testNormalizeCoverFilenameHandlesRelativePathsAndRejectsTraversal() {
        XCTAssertEqual(OnlineGalleryClient.normalizeCoverFilename("P2.png"), "P2.png")
        XCTAssertEqual(OnlineGalleryClient.normalizeCoverFilename("ZZ_视频多封面验收/测试多封面视频/P2.png"), "P2.png")
        XCTAssertEqual(OnlineGalleryClient.normalizeCoverFilename("ZZ_视频多封面验收\\测试多封面视频\\P2.JPG"), "P2.JPG")
        XCTAssertEqual(OnlineGalleryClient.normalizeCoverFilename("视频测试/桐庐团建.../P1.webp"), "P1.webp")
        XCTAssertEqual(OnlineGalleryClient.normalizeCoverFilename("  dir/sub/cover.jpeg  "), "cover.jpeg")

        XCTAssertNil(OnlineGalleryClient.normalizeCoverFilename("../../etc/passwd.png"))
        XCTAssertNil(OnlineGalleryClient.normalizeCoverFilename("a/../P1.png"))
        XCTAssertNil(OnlineGalleryClient.normalizeCoverFilename("C:\\Windows\\P1.png"))
        XCTAssertNil(OnlineGalleryClient.normalizeCoverFilename("http://evil/P1.png"))
        XCTAssertNil(OnlineGalleryClient.normalizeCoverFilename("P1..png"))
        XCTAssertNil(OnlineGalleryClient.normalizeCoverFilename("a/b/test.mp4"))
        XCTAssertNil(OnlineGalleryClient.normalizeCoverFilename("a/b/"))
        XCTAssertNil(OnlineGalleryClient.normalizeCoverFilename("a/\0P1.png"))
        XCTAssertNil(OnlineGalleryClient.normalizeCoverFilename(nil))
        XCTAssertNil(OnlineGalleryClient.normalizeCoverFilename(""))
        XCTAssertNil(OnlineGalleryClient.normalizeCoverFilename("   "))
    }
}
