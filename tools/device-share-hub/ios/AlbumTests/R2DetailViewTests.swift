import XCTest
@testable import Album

final class R2DetailViewTests: XCTestCase {
    func testQuotaPresentationDistinguishesUnknownTinyAndOverLimit() {
        XCTAssertEqual(R2DetailView.percentage(nil), "未知")
        XCTAssertEqual(R2DetailView.percentage(0), "0.0%")
        XCTAssertEqual(R2DetailView.percentage(0.0009), "<0.1%")
        XCTAssertEqual(R2DetailView.percentage(0.8), "80.0%")
        XCTAssertEqual(R2DetailView.percentage(1), "100.0%")
        XCTAssertEqual(R2DetailView.percentage(1.25), "125.0%")
    }
    func testEntryMonthAndSubsequentSelectionAreRendered() {
        let detail = R2DetailView(month: "2025-02")
        detail.loadViewIfNeeded()
        let index = IndexPath(row: 0, section: 1)
        XCTAssertEqual(detail.tableView(detail.tableView, cellForRowAt: index).detailTextLabel?.text, "2025-02")
        detail.selectedMonth = Date(timeIntervalSince1970: 0)
        XCTAssertEqual(detail.tableView(detail.tableView, cellForRowAt: index).detailTextLabel?.text, "1970-01")
    }
}
