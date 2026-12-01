import XCTest
@testable import Album

final class R2UsageMetricsTests: XCTestCase {
    let period = "2026-11"
    var stats: [String: Any] { [
        "monthKey": period, "month": ["r2Bytes": 100],
        "r2": ["activeBytes": 0, "estimatedCostUsd": 99],
        "r2Protection": ["accountBillingUsage": ["verified": true, "period": period,
            "storageGbMonth": 10.1, "classAOps": 1_000_001, "classBOps": 10_000_001] as [String: Any]]
    ] }

    func testVerifiedUsageAndRoundedOverages() throws {
        let m = R2UsageMetrics(stats: stats, month: period)
        XCTAssertEqual(try XCTUnwrap(m.costUSD), 4.875, accuracy: 0.000001)
        XCTAssertEqual(try XCTUnwrap(m.storageRatio), 1.01, accuracy: 0.000001)
        XCTAssertEqual(m.classARatio, 1.000001)
        XCTAssertEqual(m.classBRatio, 1.0000001)
        XCTAssertNil(m.uploadBytes)
        XCTAssertNil(m.downloadBytes)
    }

    func testHistoricalMonthDoesNotBorrowCurrentBilling() {
        let m = R2UsageMetrics(stats: stats, month: "2026-10")
        XCTAssertEqual(m.activeBytes, 0)
        XCTAssertNil(m.storageRatio)
        XCTAssertNil(m.costUSD)
    }
}
