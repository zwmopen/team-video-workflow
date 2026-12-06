import Darwin
import Foundation
import UIKit

/// Ultra-light USB-loopback-only UI inspection & automation bridge (127.0.0.1:45839).
///
/// Bound strictly to `INADDR_LOOPBACK` so Wi-Fi/LAN/WAN peers cannot reach it;
/// only a physical USB host using `usbmuxd` (e.g. `pymobiledevice3`) can talk to it.
final class UsbUiTestBridge {
    static let shared = UsbUiTestBridge()
    static let port: UInt16 = 45839

    struct ParsedRequest {
        let method: String
        let path: String
        let headers: [String: String]
        let body: Data
    }

    private let stateLock = NSLock()
    private let serverQueue = DispatchQueue(label: "com.zwm.album.usb-ui-bridge", qos: .utility)
    private var listenFd: Int32 = -1
    private var isRunning = false

    private init() {}

    func start() {
        stateLock.lock()
        if isRunning {
            stateLock.unlock()
            return
        }
        let fd = socket(AF_INET, SOCK_STREAM, 0)
        if fd < 0 {
            stateLock.unlock()
            return
        }
        var yes: Int32 = 1
        setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &yes, socklen_t(MemoryLayout<Int32>.size))
        setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &yes, socklen_t(MemoryLayout<Int32>.size))

        var addr = sockaddr_in()
        addr.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
        addr.sin_family = sa_family_t(AF_INET)
        addr.sin_port = in_port_t(Self.port).bigEndian
        addr.sin_addr = in_addr(s_addr: UInt32(0x7F000001).bigEndian) // 127.0.0.1 strictly

        let bindResult = withUnsafePointer(to: &addr) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
                Darwin.bind(fd, $0, socklen_t(MemoryLayout<sockaddr_in>.size))
            }
        }
        if bindResult != 0 || Darwin.listen(fd, 16) != 0 {
            Darwin.close(fd)
            stateLock.unlock()
            return
        }

        listenFd = fd
        isRunning = true
        stateLock.unlock()

        serverQueue.async { [weak self] in
            self?.acceptLoop(fd: fd)
        }
    }

    func stop() {
        stateLock.lock()
        let fd = listenFd
        listenFd = -1
        isRunning = false
        stateLock.unlock()
        if fd >= 0 {
            Darwin.shutdown(fd, SHUT_RDWR)
            Darwin.close(fd)
        }
    }

    private func acceptLoop(fd: Int32) {
        while true {
            stateLock.lock()
            let running = isRunning && listenFd == fd
            stateLock.unlock()
            if !running { break }

            var clientAddr = sockaddr_in()
            var clientLen = socklen_t(MemoryLayout<sockaddr_in>.size)
            let clientFd = withUnsafeMutablePointer(to: &clientAddr) {
                $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
                    Darwin.accept(fd, $0, &clientLen)
                }
            }
            if clientFd < 0 {
                if errno == EINTR { continue }
                break
            }
            var yes: Int32 = 1
            setsockopt(clientFd, SOL_SOCKET, SO_NOSIGPIPE, &yes, socklen_t(MemoryLayout<Int32>.size))
            var tv = timeval(tv_sec: 3, tv_usec: 0)
            setsockopt(clientFd, SOL_SOCKET, SO_RCVTIMEO, &tv, socklen_t(MemoryLayout<timeval>.size))

            DispatchQueue.global(qos: .userInitiated).async { [weak self] in
                self?.handleClient(fd: clientFd)
            }
        }
    }

    private func handleClient(fd: Int32) {
        defer { Darwin.close(fd) }
        guard let raw = readHTTPRequestData(fd: fd),
              let req = Self.parseHTTPRequest(raw) else {
            writeJSON(fd: fd, status: 400, object: ["ok": false, "error": "invalid_http_request"])
            return
        }
        let bodyDict = (try? JSONSerialization.jsonObject(with: req.body) as? [String: Any]) ?? [:]
        let (status, payload) = route(method: req.method, path: req.path, json: bodyDict)
        writeJSON(fd: fd, status: status, object: payload)
    }

    private func readHTTPRequestData(fd: Int32) -> Data? {
        var buffer = Data()
        var chunk = [UInt8](repeating: 0, count: 4096)
        var headerEndRange: Range<Data.Index>?
        var expectedContentLength = 0

        while buffer.count < 256 * 1024 {
            let n = Darwin.recv(fd, &chunk, chunk.count, 0)
            if n <= 0 { break }
            buffer.append(contentsOf: chunk[0..<n])
            if headerEndRange == nil, let range = buffer.range(of: Data("\r\n\r\n".utf8)) {
                headerEndRange = range
                if let headerText = String(data: buffer[..<range.lowerBound], encoding: .utf8) {
                    for line in headerText.components(separatedBy: "\r\n").dropFirst() {
                        let parts = line.split(separator: ":", maxSplits: 1)
                        if parts.count == 2 && parts[0].trimmingCharacters(in: .whitespaces).lowercased() == "content-length" {
                            expectedContentLength = max(0, Int(parts[1].trimmingCharacters(in: .whitespaces)) ?? 0)
                        }
                    }
                }
            }
            if let range = headerEndRange {
                let bodyCount = buffer.count - range.upperBound
                if bodyCount >= expectedContentLength {
                    return buffer
                }
            }
        }
        return headerEndRange != nil ? buffer : nil
    }

    static func parseHTTPRequest(_ data: Data) -> ParsedRequest? {
        guard let sep = data.range(of: Data("\r\n\r\n".utf8)),
              let headerText = String(data: data[..<sep.lowerBound], encoding: .utf8) else {
            return nil
        }
        let lines = headerText.components(separatedBy: "\r\n")
        guard let requestLine = lines.first else { return nil }
        let reqParts = requestLine.split(separator: " ", omittingEmptySubsequences: true)
        guard reqParts.count >= 2 else { return nil }
        let method = String(reqParts[0]).uppercased()
        let rawTarget = String(reqParts[1])
        let path = rawTarget.components(separatedBy: "?").first ?? rawTarget

        var headers: [String: String] = [:]
        for line in lines.dropFirst() {
            let kv = line.split(separator: ":", maxSplits: 1)
            if kv.count == 2 {
                headers[kv[0].trimmingCharacters(in: .whitespaces).lowercased()] =
                    kv[1].trimmingCharacters(in: .whitespaces)
            }
        }
        let contentLength = max(0, Int(headers["content-length"] ?? "0") ?? 0)
        let bodyStart = sep.upperBound
        let available = data.count - bodyStart
        let take = contentLength > 0 ? min(contentLength, max(0, available)) : max(0, available)
        let body = take > 0 ? data[bodyStart..<(bodyStart + take)] : Data()
        return ParsedRequest(method: method, path: path, headers: headers, body: Data(body))
    }

    private func writeJSON(fd: Int32, status: Int, object: [String: Any]) {
        let body = (try? JSONSerialization.data(withJSONObject: object, options: [])) ?? Data("{\"ok\":false}".utf8)
        let reason: String
        switch status {
        case 200: reason = "OK"
        case 400: reason = "Bad Request"
        case 404: reason = "Not Found"
        default: reason = "Error"
        }
        let header = "HTTP/1.1 \(status) \(reason)\r\nContent-Type: application/json; charset=utf-8\r\nContent-Length: \(body.count)\r\nConnection: close\r\n\r\n"
        var out = Data(header.utf8)
        out.append(body)
        _ = out.withUnsafeBytes { ptr in
            guard let base = ptr.baseAddress else { return }
            var sent = 0
            while sent < out.count {
                let n = Darwin.send(fd, base.advanced(by: sent), out.count - sent, 0)
                if n <= 0 { break }
                sent += n
            }
        }
    }

    // MARK: - Routing

    private func route(method: String, path: String, json: [String: Any]) -> (Int, [String: Any]) {
        switch (method, path) {
        case ("GET", "/ui/health"):
            return (200, runOnMainSync { Self.buildHealthPayload() })
        case ("GET", "/ui/tree"):
            return (200, runOnMainSync { Self.buildTreePayload() })
        case ("POST", "/ui/tap"):
            return runOnMainSync { Self.handleTap(json: json, isLongPress: false) }
        case ("POST", "/ui/longpress"):
            return runOnMainSync { Self.handleTap(json: json, isLongPress: true) }
        case ("POST", "/ui/type"):
            return runOnMainSync { Self.handleType(json: json) }
        case ("POST", "/ui/scroll"):
            return runOnMainSync { Self.handleScroll(json: json) }
        case ("POST", "/ui/back"):
            return runOnMainSync { Self.handleBack() }
        case ("POST", "/ui/test-transfer-file"):
            return runOnMainSync { Self.handleTestTransferFile(json: json) }
        default:
            return (404, ["ok": false, "error": "unknown_route", "path": path])
        }
    }

    private func runOnMainSync<T>(_ work: () -> T) -> T {
        if Thread.isMainThread {
            return work()
        }
        return DispatchQueue.main.sync(execute: work)
    }

    // MARK: - UIKit Introspection & Interaction (Main Thread)

    static func activeWindows() -> [UIWindow] {
        if #available(iOS 13.0, *) {
            let sceneWindows = UIApplication.shared.connectedScenes
                .compactMap { $0 as? UIWindowScene }
                .flatMap { $0.windows }
            if !sceneWindows.isEmpty {
                return sceneWindows.filter { !$0.isHidden && $0.alpha > 0.01 }
            }
        }
        return UIApplication.shared.windows.filter { !$0.isHidden && $0.alpha > 0.01 }
    }

    static func topViewController(from root: UIViewController?) -> UIViewController? {
        if let nav = root as? UINavigationController {
            return topViewController(from: nav.visibleViewController ?? nav.topViewController)
        }
        if let tab = root as? UITabBarController {
            return topViewController(from: tab.selectedViewController)
        }
        if let presented = root?.presentedViewController {
            return topViewController(from: presented)
        }
        return root
    }

    static func buildHealthPayload() -> [String: Any] {
        let windows = activeWindows()
        let keyWin = windows.first(where: { $0.isKeyWindow }) ?? windows.last
        let topVC = topViewController(from: keyWin?.rootViewController)
        let peers = PeerDirectory.shared.peers()
        return [
            "ok": true,
            "bundleId": Bundle.main.bundleIdentifier ?? "",
            "version": Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "",
            "build": Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "",
            "windowCount": windows.count,
            "topViewController": topVC.map { String(describing: type(of: $0)) } ?? "",
            "peersCount": peers.count,
            "pcPeerPresent": peers.contains(where: { $0.isPc })
        ]
    }

    static func collectNodes(in windows: [UIWindow]) -> [(view: UIView, info: [String: Any])] {
        var collected: [(UIView, [String: Any])] = []
        func walk(_ view: UIView, rootWindow: UIWindow) {
            if view.isHidden || view.alpha <= 0.01 { return }
            let frame = view.convert(view.bounds, to: rootWindow)
            if frame.width >= 1 && frame.height >= 1 {
                let text = extractText(from: view)
                let label = (view.accessibilityLabel ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
                let accId = (view.accessibilityIdentifier ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
                let clickable = isClickable(view)
                let isBarButton = view is SlidingGlassBar
                if !text.isEmpty || !label.isEmpty || !accId.isEmpty || clickable || isBarButton {
                    var info: [String: Any] = [
                        "index": collected.count,
                        "class": String(describing: type(of: view)),
                        "text": text,
                        "label": label,
                        "id": accId,
                        "frame": [Int(round(frame.origin.x)), Int(round(frame.origin.y)),
                                  Int(round(frame.width)), Int(round(frame.height))],
                        "clickable": clickable
                    ]
                    if let ctrl = view as? UIControl {
                        info["enabled"] = ctrl.isEnabled
                        info["selected"] = ctrl.isSelected
                    }
                    if let sw = view as? UISwitch {
                        info["on"] = sw.isOn
                    }
                    collected.append((view, info))
                }
            }
            for sub in view.subviews {
                walk(sub, rootWindow: rootWindow)
            }
        }
        for win in windows {
            walk(win, rootWindow: win)
        }
        return collected
    }

    static func buildTreePayload(windows: [UIWindow]? = nil) -> [String: Any] {
        let wins = windows ?? activeWindows()
        let keyWin = wins.first(where: { $0.isKeyWindow }) ?? wins.last
        let topVC = topViewController(from: keyWin?.rootViewController)
        let nodes = collectNodes(in: wins).map { $0.info }
        return [
            "ok": true,
            "topViewController": topVC.map { String(describing: type(of: $0)) } ?? "",
            "count": nodes.count,
            "nodes": nodes
        ]
    }

    private static func extractText(from view: UIView) -> String {
        if let lbl = view as? UILabel {
            return (lbl.text ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        }
        if let btn = view as? UIButton {
            return (btn.title(for: .normal) ?? btn.titleLabel?.text ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        }
        if let tf = view as? UITextField {
            return (tf.text?.isEmpty == false ? tf.text : tf.placeholder) ?? ""
        }
        if let sb = view as? UISearchBar {
            return (sb.text?.isEmpty == false ? sb.text : sb.placeholder) ?? ""
        }
        if let seg = view as? UISegmentedControl {
            let titles = (0..<seg.numberOfSegments).compactMap { seg.titleForSegment(at: $0) }
            return titles.joined(separator: "|")
        }
        if let cell = view as? UITableViewCell {
            let parts = [cell.textLabel?.text, cell.detailTextLabel?.text]
                .compactMap { $0?.trimmingCharacters(in: .whitespacesAndNewlines) }
                .filter { !$0.isEmpty }
            return parts.joined(separator: " | ")
        }
        return ""
    }

    private static func isClickable(_ view: UIView) -> Bool {
        if view is UIControl || view is UITableViewCell || view is UICollectionViewCell || view is SlidingGlassBar {
            return true
        }
        if let gestures = view.gestureRecognizers, !gestures.isEmpty {
            return true
        }
        return false
    }

    private static func findTargetView(json: [String: Any], windows: [UIWindow]) -> UIView? {
        if let id = (json["id"] as? String)?.trimmingCharacters(in: .whitespacesAndNewlines), !id.isEmpty {
            let nodes = collectNodes(in: windows)
            if let hit = nodes.first(where: { ($0.info["id"] as? String) == id }) { return hit.view }
        }
        if let label = (json["label"] as? String)?.trimmingCharacters(in: .whitespacesAndNewlines), !label.isEmpty {
            let nodes = collectNodes(in: windows)
            if let exact = nodes.first(where: { ($0.info["label"] as? String) == label }) { return exact.view }
            if let sub = nodes.first(where: { (($0.info["label"] as? String) ?? "").contains(label) }) { return sub.view }
        }
        if let text = (json["text"] as? String)?.trimmingCharacters(in: .whitespacesAndNewlines), !text.isEmpty {
            let nodes = collectNodes(in: windows)
            if let exact = nodes.first(where: { ($0.info["text"] as? String) == text }) { return exact.view }
            if let sub = nodes.first(where: { (($0.info["text"] as? String) ?? "").contains(text) }) { return sub.view }
            if let subLabel = nodes.first(where: { (($0.info["label"] as? String) ?? "").contains(text) }) { return subLabel.view }
        }
        if let x = json["x"] as? Double, let y = json["y"] as? Double {
            let pt = CGPoint(x: x, y: y)
            for win in windows.reversed() {
                if let hit = win.hitTest(pt, with: nil) { return hit }
            }
        }
        return nil
    }

    static func handleTap(json: [String: Any], isLongPress: Bool, windows: [UIWindow]? = nil) -> (Int, [String: Any]) {
        let wins = windows ?? activeWindows()
        guard let target = findTargetView(json: json, windows: wins) else {
            return (404, ["ok": false, "error": "target_not_found"])
        }

        // 1. SlidingGlassBar segment tap / long press
        if let bar = enclosingView(ofType: SlidingGlassBar.self, from: target) {
            let idx: Int
            if let btn = target as? UIButton, btn.superview is UIStackView {
                idx = btn.tag
            } else if let x = json["x"] as? Double, let win = bar.window {
                let localPt = bar.convert(CGPoint(x: x, y: bar.bounds.midY), from: win)
                let count = max(1, (bar.subviews.compactMap { $0 as? UIStackView }.first?.arrangedSubviews.count ?? 3))
                idx = min(count - 1, max(0, Int(localPt.x / max(1, bar.bounds.width) * CGFloat(count))))
            } else {
                idx = 0
            }
            if isLongPress {
                let handled = bar.onLongPress?(idx) ?? false
                return (200, ["ok": true, "action": "sliding_longpress", "index": idx, "handled": handled])
            } else {
                bar.setSelectedIndex(idx, animated: false)
                bar.onSelect?(idx, false)
                return (200, ["ok": true, "action": "sliding_select", "index": idx])
            }
        }

        // 2. UISwitch
        if let sw = enclosingView(ofType: UISwitch.self, from: target) {
            sw.setOn(!sw.isOn, animated: false)
            sw.sendActions(for: .valueChanged)
            return (200, ["ok": true, "action": "switch_toggle", "on": sw.isOn])
        }

        // 3. UISegmentedControl (optionally pass segmentIndex)
        if let seg = enclosingView(ofType: UISegmentedControl.self, from: target) {
            let nextIdx: Int
            if let explicit = json["segmentIndex"] as? Int, explicit >= 0, explicit < seg.numberOfSegments {
                nextIdx = explicit
            } else if let text = json["text"] as? String,
                      let matched = (0..<seg.numberOfSegments).first(where: { (seg.titleForSegment(at: $0) ?? "").contains(text) }) {
                nextIdx = matched
            } else {
                nextIdx = (seg.selectedSegmentIndex + 1) % max(1, seg.numberOfSegments)
            }
            seg.selectedSegmentIndex = nextIdx
            seg.sendActions(for: .valueChanged)
            return (200, ["ok": true, "action": "segment_select", "index": nextIdx])
        }

        // 4. UIButton / UIControl
        if let ctrl = enclosingView(ofType: UIControl.self, from: target), ctrl.isEnabled {
            ctrl.sendActions(for: .touchUpInside)
            return (200, ["ok": true, "action": "control_tap", "class": String(describing: type(of: ctrl))])
        }

        // 5. UITableViewCell
        if let cell = enclosingView(ofType: UITableViewCell.self, from: target),
           let table = enclosingView(ofType: UITableView.self, from: cell),
           let indexPath = table.indexPath(for: cell) {
            table.selectRow(at: indexPath, animated: false, scrollPosition: .none)
            table.delegate?.tableView?(table, didSelectRowAt: indexPath)
            return (200, ["ok": true, "action": "table_select", "section": indexPath.section, "row": indexPath.row])
        }

        // 6. UICollectionViewCell
        if let cell = enclosingView(ofType: UICollectionViewCell.self, from: target),
           let col = enclosingView(ofType: UICollectionView.self, from: cell),
           let indexPath = col.indexPath(for: cell) {
            col.selectItem(at: indexPath, animated: false, scrollPosition: [])
            col.delegate?.collectionView?(col, didSelectItemAt: indexPath)
            return (200, ["ok": true, "action": "collection_select", "section": indexPath.section, "item": indexPath.item])
        }

        // 7. Accessibility activation fallback
        if target.accessibilityActivate() {
            return (200, ["ok": true, "action": "accessibility_activate", "class": String(describing: type(of: target))])
        }
        return (400, ["ok": false, "error": "target_not_actionable", "class": String(describing: type(of: target))])
    }

    private static func handleType(json: [String: Any]) -> (Int, [String: Any]) {
        guard let text = json["text"] as? String else {
            return (400, ["ok": false, "error": "missing_text"])
        }
        let wins = activeWindows()
        let nodes = collectNodes(in: wins)
        let targetLabel = json["label"] as? String

        if let sb = nodes.compactMap({ $0.view as? UISearchBar }).first(where: {
            targetLabel == nil || ($0.placeholder ?? "").contains(targetLabel!) || ($0.accessibilityLabel ?? "").contains(targetLabel!)
        }) {
            sb.text = text
            sb.delegate?.searchBar?(sb, textDidChange: text)
            if json["submit"] as? Bool == true {
                sb.delegate?.searchBarSearchButtonClicked?(sb)
            }
            return (200, ["ok": true, "action": "search_bar_type", "text": text])
        }
        if let tf = nodes.compactMap({ $0.view as? UITextField }).first(where: {
            targetLabel == nil || ($0.placeholder ?? "").contains(targetLabel!) || ($0.accessibilityLabel ?? "").contains(targetLabel!)
        }) {
            tf.text = text
            tf.sendActions(for: .editingChanged)
            return (200, ["ok": true, "action": "text_field_type", "text": text])
        }
        return (404, ["ok": false, "error": "input_not_found"])
    }

    private static func handleScroll(json: [String: Any]) -> (Int, [String: Any]) {
        let direction = (json["direction"] as? String ?? "down").lowercased()
        let amount = CGFloat(json["amount"] as? Double ?? 360)
        let wins = activeWindows()
        var allScrolls: [UIScrollView] = []
        func findScrolls(_ v: UIView) {
            if v.isHidden || v.alpha <= 0.01 { return }
            if let sv = v as? UIScrollView, sv.contentSize.height > sv.bounds.height + 10 {
                allScrolls.append(sv)
            }
            v.subviews.forEach(findScrolls)
        }
        wins.forEach(findScrolls)
        guard let sv = allScrolls.max(by: { $0.bounds.height * $0.bounds.width < $1.bounds.height * $1.bounds.width }) else {
            return (404, ["ok": false, "error": "scroll_view_not_found"])
        }
        let maxOffset = max(0, sv.contentSize.height - sv.bounds.height + sv.adjustedContentInset.bottom)
        let minOffset = -sv.adjustedContentInset.top
        let delta = direction == "up" ? -amount : amount
        let nextY = min(maxOffset, max(minOffset, sv.contentOffset.y + delta))
        sv.setContentOffset(CGPoint(x: sv.contentOffset.x, y: nextY), animated: false)
        return (200, ["ok": true, "y": Int(round(nextY)), "maxY": Int(round(maxOffset))])
    }

    private static func handleBack() -> (Int, [String: Any]) {
        let wins = activeWindows()
        let keyWin = wins.first(where: { $0.isKeyWindow }) ?? wins.last
        guard let root = keyWin?.rootViewController else {
            return (404, ["ok": false, "error": "no_root_vc"])
        }
        if let top = topViewController(from: root), top.presentingViewController != nil {
            top.dismiss(animated: true)
            return (200, ["ok": true, "action": "dismiss"])
        }
        if let nav = root as? UINavigationController, nav.viewControllers.count > 1 {
            nav.popViewController(animated: true)
            return (200, ["ok": true, "action": "pop"])
        }
        return (200, ["ok": true, "action": "already_at_root"])
    }

    private static func handleTestTransferFile(json: [String: Any]) -> (Int, [String: Any]) {
        let rawName = (json["name"] as? String)?.trimmingCharacters(in: .whitespacesAndNewlines)
        let safeName = ((rawName?.isEmpty == false ? rawName! : "ios_e2e_test.txt") as NSString).lastPathComponent
        let content = json["content"] as? String ?? "IOS_USB_BRIDGE_TEST"
        let url = FileManager.default.temporaryDirectory.appendingPathComponent(safeName)
        do {
            try Data(content.utf8).write(to: url, options: .atomic)
        } catch {
            return (500, ["ok": false, "error": error.localizedDescription])
        }
        let wins = activeWindows()
        let keyWin = wins.first(where: { $0.isKeyWindow }) ?? wins.last
        guard let nav = keyWin?.rootViewController as? UINavigationController else {
            return (404, ["ok": false, "error": "nav_not_found"])
        }
        let vc = TransferViewController(pendingURLs: [url])
        nav.pushViewController(vc, animated: true)
        return (200, ["ok": true, "file": url.path, "bytes": content.utf8.count])
    }

    private static func enclosingView<T: UIView>(ofType type: T.Type, from view: UIView) -> T? {
        var current: UIView? = view
        while let v = current {
            if let match = v as? T { return match }
            current = v.superview
        }
        return nil
    }
}
