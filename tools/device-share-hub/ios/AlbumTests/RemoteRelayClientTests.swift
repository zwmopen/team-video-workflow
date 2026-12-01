import XCTest
@testable import Album

final class RemoteRelayClientTests: XCTestCase {
    func testOnlyHTTPSRelayEndpointsAreAccepted() throws {
        XCTAssertEqual(
            try RemoteRelayClient.normalizeEndpoint("https://relay.example///"),
            "https://relay.example"
        )
    }

    func testLocalHTTPAndEmptyEndpointsAreRejected() {
        for endpoint in ["", "http://relay.example", "relay.example",
                         "https://relay.example/v1", "https://relay.example?workspace=one"] {
            XCTAssertThrowsError(try RemoteRelayClient.normalizeEndpoint(endpoint))
        }
    }
}

private final class SignalingOnlyProtocol: URLProtocol {
    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
    override func startLoading() {
        XCTAssertEqual(request.url?.path, "/v1/p2p/sessions", "Disabled inbox must not reach transport")
        let response = HTTPURLResponse(url: request.url!, statusCode: 200, httpVersion: nil, headerFields: nil)!
        client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: Data(#"{"sessions":[{"id":"offline-peer"}]}"#.utf8))
        client?.urlProtocolDidFinishLoading(self)
    }
    override func stopLoading() {}
}

extension RemoteRelayClientTests {
    func testDisabledR2SkipsInboxWithoutSuppressingP2PSignaling() throws {
        let suite = UUID().uuidString
        let prefs = UserDefaults(suiteName: suite)!
        defer { prefs.removePersistentDomain(forName: suite) }
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [SignalingOnlyProtocol.self]
        let transport = URLSession(configuration: config)
        defer { transport.invalidateAndCancel() }
        let session = RemoteRelayClient.Session(endpoint: "https://offline.invalid", token: "fixture",
                                                expiresAt: 0, workspaceId: "workspace", deviceId: "device")
        XCTAssertFalse(TransferChannelPreferences.isEnabled(.r2, defaults: prefs))
        XCTAssertTrue(try RemoteRelayClient.inbox(session, defaults: prefs, transport: transport).isEmpty)
        let peers = try RemoteRelayClient.p2pSessions(session, defaults: prefs, transport: transport)
        XCTAssertEqual(peers.first?["id"] as? String, "offline-peer")
    }
}
