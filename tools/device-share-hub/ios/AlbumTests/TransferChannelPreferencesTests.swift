import Foundation
import XCTest
@testable import Album

final class TransferChannelPreferencesTests: XCTestCase {
    func testIndependentSettingsPersistWithoutEnablingR2() throws {
        let suite = UUID().uuidString
        let defaults = try XCTUnwrap(UserDefaults(suiteName: suite))
        defer { defaults.removePersistentDomain(forName: suite) }
        for channel in TransferChannel.allCases {
            XCTAssertEqual(TransferChannelPreferences.isEnabled(channel, defaults: defaults), channel != .r2)
        }
        XCTAssertTrue(TransferChannelPreferences.setEnabled(false, for: .lan, defaults: defaults))
        let reopened = try XCTUnwrap(UserDefaults(suiteName: suite))
        XCTAssertFalse(TransferChannelPreferences.isEnabled(.lan, defaults: reopened))
        XCTAssertTrue(TransferChannelPreferences.isEnabled(.usb, defaults: reopened))
        XCTAssertTrue(TransferChannelPreferences.isEnabled(.p2p, defaults: reopened))
        defaults.set(true, forKey: "transfer.channels.p18.enabled.r2")
        XCTAssertFalse(TransferChannelPreferences.setEnabled(true, for: .r2, defaults: defaults))
        XCTAssertFalse(TransferChannelPreferences.isEnabled(.r2, defaults: reopened))
    }
}
