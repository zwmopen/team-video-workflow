import XCTest
import UIKit
@testable import Album

final class UsbUiTestBridgeTests: XCTestCase {
    func testParseHttpGetAndPostJsonRequests() {
        let getRaw = Data("GET /ui/health?foo=1 HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n".utf8)
        let getReq = UsbUiTestBridge.parseHTTPRequest(getRaw)
        XCTAssertEqual(getReq?.method, "GET")
        XCTAssertEqual(getReq?.path, "/ui/health")
        XCTAssertEqual(getReq?.body, Data())

        let payload = "{\"label\":\"设置\"}"
        let postRaw = Data("POST /ui/tap HTTP/1.1\r\nContent-Type: application/json\r\nContent-Length: \(payload.utf8.count)\r\n\r\n\(payload)".utf8)
        let postReq = UsbUiTestBridge.parseHTTPRequest(postRaw)
        XCTAssertEqual(postReq?.method, "POST")
        XCTAssertEqual(postReq?.path, "/ui/tap")
        XCTAssertEqual(String(data: postReq?.body ?? Data(), encoding: .utf8), payload)
    }

    func testCollectNodesAndHandleTapOnSyntheticWindow() {
        let win = UIWindow(frame: CGRect(x: 0, y: 0, width: 390, height: 844))
        win.isHidden = false

        let btn = UIButton(type: .system)
        btn.frame = CGRect(x: 20, y: 80, width: 120, height: 44)
        btn.setTitle("传送", for: .normal)
        btn.accessibilityLabel = "发送"
        var tapped = false
        let helper = TapTargetHelper { tapped = true }
        btn.addTarget(helper, action: #selector(TapTargetHelper.onTap), for: .touchUpInside)

        let lbl = UILabel(frame: CGRect(x: 20, y: 140, width: 200, height: 30))
        lbl.text = "💻 zwm"

        win.addSubview(btn)
        win.addSubview(lbl)

        withExtendedLifetime(helper) {
            let tree = UsbUiTestBridge.buildTreePayload(windows: [win])
            let nodes = tree["nodes"] as? [[String: Any]] ?? []
            XCTAssertTrue(nodes.contains(where: { ($0["label"] as? String) == "发送" }))
            XCTAssertTrue(nodes.contains(where: { ($0["text"] as? String) == "💻 zwm" }))

            let (status, res) = UsbUiTestBridge.handleTap(json: ["label": "发送"], isLongPress: false, windows: [win])
            XCTAssertEqual(status, 200)
            XCTAssertEqual(res["ok"] as? Bool, true)
            XCTAssertTrue(tapped)
        }
    }
}

private final class TapTargetHelper: NSObject {
    private let callback: () -> Void
    init(_ callback: @escaping () -> Void) { self.callback = callback }
    @objc func onTap() { callback() }
}
