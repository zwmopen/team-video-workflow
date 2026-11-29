import XCTest
@testable import Album

final class TransferUsageHistoryTests: XCTestCase {
    func testCloudEnvelopeAcceptsLegacyAndCurrentShapes() {
        let stats: [String: Any] = ["month": ["r2Bytes": 3]]
        XCTAssertEqual((TransferUsageView.cloudPayload(stats)?["month"] as? [String: Int])?["r2Bytes"], 3)
        XCTAssertEqual((TransferUsageView.cloudPayload(["stats": stats])?["month"] as? [String: Int])?["r2Bytes"], 3)
        XCTAssertNil(TransferUsageView.cloudPayload(["ok": true]))
    }

    func testMissingAndInvalidCountsAreDifferentFromZero() {
        XCTAssertEqual(TransferUsageView.count(0), 0)
        XCTAssertEqual(TransferUsageView.count(Int64.max), Int64.max)
        XCTAssertNil(TransferUsageView.count(nil))
        XCTAssertNil(TransferUsageView.count("0"))
        XCTAssertNil(TransferUsageView.count(false))
        XCTAssertNil(TransferUsageView.count(-1))
        XCTAssertNil(TransferUsageView.count(1.5))
        XCTAssertNil(TransferUsageView.number(Double.infinity))
    }

    func testRecordedChannelsSurviveReloadAndUnknownRemainsDistinct() throws {
        let suite = "transfer-usage-tests-\(UUID().uuidString)"
        let defaults = try XCTUnwrap(UserDefaults(suiteName: suite))
        defer { defaults.removePersistentDomain(forName: suite) }
        let formatter = ISO8601DateFormatter()
        let today = try XCTUnwrap(formatter.date(from: "2026-11-28T10:00:00Z"))
        let yesterday = today.addingTimeInterval(-86_400)
        let history = TransferUsageHistory(defaults: defaults)
        XCTAssertNil(history.today(at: today).total)
        history.record(bytes: 240, channel: .localNetwork, at: today)
        history.record(bytes: 120, channel: .usb, at: today)
        history.record(bytes: 80, channel: .peer, at: today)
        history.record(bytes: 333, channel: .cloud, at: yesterday)
        let restored = TransferUsageHistory(defaults: defaults)
        XCTAssertEqual(restored.today(at: today).total, 440)
        XCTAssertEqual(restored.today(at: today).localNetwork, 240)
        XCTAssertEqual(restored.today(at: today).usb, 120)
        XCTAssertEqual(restored.today(at: today).peer, 80)
        XCTAssertNil(restored.today(at: today).cloud)
        XCTAssertEqual(restored.month(at: today).total, 773)
        XCTAssertEqual(restored.month(at: today).cloud, 333)
    }
}
