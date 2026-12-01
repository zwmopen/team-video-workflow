import XCTest
@testable import Album

final class TransferChannelProbeTests: XCTestCase {
    @available(iOS 13.0, *)
    func testChannelsWithoutAuthorizedProbeAreUnavailable() async {
        for channel in TransferChannel.allCases {
            let result = await TransferChannelPreferences.probe(channel)
            XCTAssertTrue(result.hasPrefix("不可用"), channel.rawValue)
        }
    }
}
