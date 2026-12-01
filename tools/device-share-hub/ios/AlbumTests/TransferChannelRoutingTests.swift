import XCTest
@testable import Album

final class TransferChannelRoutingTests: XCTestCase {
    func testPreferredOrderAndAllDisabled() throws {
        let name = UUID().uuidString
        let d = try XCTUnwrap(UserDefaults(suiteName: name))
        defer { d.removePersistentDomain(forName: name) }
        typealias P = TransferChannelPreferences
        XCTAssertEqual(P.orderedChannels(strategy: .auto, defaults: d), [.usb, .lan, .p2p])
        P.setAutoOrder([.p2p, .p2p, .lan], defaults: d)
        XCTAssertEqual(P.savedOrder(defaults: d), [.p2p, .lan, .usb, .r2])
        XCTAssertEqual(P.orderedChannels(strategy: .lanFirst, defaults: d), [.lan, .p2p, .usb])
        for route in TransferChannel.allCases { P.setEnabled(false, for: route, defaults: d) }
        XCTAssertTrue(P.orderedChannels(strategy: .usbFirst, defaults: d).isEmpty)
    }
    func testTimeoutOverridesAreBoundedAndIndependent() throws {
        let name = UUID().uuidString
        let d = try XCTUnwrap(UserDefaults(suiteName: name))
        defer { d.removePersistentDomain(forName: name) }
        typealias P = TransferChannelPreferences
        XCTAssertNil(P.configuredTimeout(for: .lan, defaults: d))
        P.setTimeout(1, for: .usb, defaults: d)
        P.setTimeout(80, for: .lan, defaults: d)
        P.setTimeout(.nan, for: .lan, defaults: d)
        XCTAssertEqual(P.timeout(for: .usb, defaults: d), 3)
        XCTAssertEqual(P.timeout(for: .lan, defaults: d), 60)
        XCTAssertNil(P.configuredTimeout(for: .p2p, defaults: d))
    }
}
