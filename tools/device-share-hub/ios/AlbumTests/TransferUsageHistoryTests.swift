import XCTest
@testable import Album

final class TransferUsageHistoryTests: XCTestCase {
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
        history.record(bytes: 333, channel: .cloud, at: yesterday)
        let restored = TransferUsageHistory(defaults: defaults)
        XCTAssertEqual(restored.today(at: today).total, 360)
        XCTAssertEqual(restored.today(at: today).localNetwork, 240)
        XCTAssertNil(restored.today(at: today).cloud)
        XCTAssertEqual(restored.month(at: today).total, 693)
        XCTAssertEqual(restored.month(at: today).cloud, 333)
        XCTAssertNil(restored.month(at: today).r2)
        history.record(bytes: 42, channel: .r2, at: today)
        history.record(bytes: 33, channel: .p2p, at: yesterday)
        let month = restored.month(at: today)
        XCTAssertEqual(month.usb, 120)
        XCTAssertEqual(month.r2, 42)
        XCTAssertEqual(month.p2p, 33)
        XCTAssertEqual(month.total, 768)
    }
}
