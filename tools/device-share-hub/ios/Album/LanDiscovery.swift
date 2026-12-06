import Foundation
import Darwin

/// 局域网自动发现「电脑在线相册服务」（端口 45835）。
///
/// 设计取舍：iPhone 侧**收不到**电脑周期性广播的 UDP 信标，也收不到组播 ——
/// iOS 14 起接收/发送广播与组播需要 `com.apple.developer.networking.multicast`，
/// 该权限需 Apple 单独审批，AltStore 个人签名侧载拿不到。
/// 因此这里走两条**不依赖该权限**的路：
/// 1. `probeBeacon()`：**发**全局/定向广播（发送不需要权限）到电脑信标端口 UDP 45832，
///    电脑收到会立刻**单播**回一条 JSON 信标（含它当前 url）—— 秒级定位电脑当前地址（快轨）；
/// 2. `discover()`：整段 /24 单播扫描（慢轨，兜底）。
/// 命中后写入 `customPcServerUrl`，后续直接复用。
public final class LanDiscovery {
    public static let shared = LanDiscovery()
    public static let galleryPort = 45835
    private static let serviceMarker = "DeviceShareHub-OnlineGallery"

    private let workQueue = DispatchQueue(label: "com.zwm.gallery.landiscovery", qos: .utility)
    private var isRunning = false
    private var isProbing = false
    private var probeWaiters: [(String?) -> Void] = []
    private let stateLock = NSLock()

    private var generation: UInt64 = 0
    private var active = [ObjectIdentifier: URLSessionTask]()
    private var observer: NSObjectProtocol?
    private let probeSession: URLSession = {
        let cfg = URLSessionConfiguration.ephemeral
        cfg.waitsForConnectivity = false
        cfg.connectionProxyDictionary = [:]
        cfg.httpMaximumConnectionsPerHost = 12
        return URLSession(configuration: cfg)
    }()

    private init() {
        observer = NotificationCenter.default.addObserver(forName: TransferChannelPreferences.didChange,
                object: nil, queue: nil) { [weak self] note in
            guard let self = self, (note.object as? TransferChannel) == .lan,
                  !TransferChannelPreferences.isEnabled(.lan) else { return }
            self.stateLock.lock()
            self.generation &+= 1
            let tasks = Array(self.active.values)
            self.stateLock.unlock()
            tasks.forEach { $0.cancel() }
        }
    }

    private func permitted(_ ticket: UInt64) -> Bool {
        stateLock.lock(); defer { stateLock.unlock() }
        return generation == ticket && TransferChannelPreferences.isEnabled(.lan)
    }

    /// 主动探测报文。电脑端 `online_gallery_service.py` 的信标循环收到含 `ZWMDS2` 的报文后
    /// 会**立刻单播回一条 JSON 信标**（含它当前的 `url`/`ip`+`port`）。
    /// Android 侧一直靠这条通路秒级自愈（`ZWMDS2_GALLERY_DISCOVER`），iOS 此前完全没发过。
    private static let probeMagic = "ZWMDS2_GALLERY_DISCOVER"

    /// 快轨：广播探测电脑信标端口（UDP 45832），命中即拿到电脑**当前**地址。
    ///
    /// 为什么必须有它：iOS 拿不到 multicast 权限，收不到电脑周期性广播的信标，
    /// 旧版唯一兜底是「20 秒 /24 单播扫描」——电脑一换网段/IP，用户就要盯着
    /// 「拉取在线相册失败：…正在自动搜索局域网内的电脑在线相册…」很久。
    /// 发广播 + 收**单播**回信不需要任何权限，因此这条路在所有侧载方式下都成立。
    public struct BeaconPayload: Equatable {
        public let url: String
        public let hostId: String
        public let hostName: String
    }

    public static func shouldAcceptBeaconHost(pairedHostId: String, incomingHostId: String?) -> Bool {
        OnlineGalleryClient.shouldAcceptBeaconHost(pairedHostId: pairedHostId, incomingHostId: incomingHostId)
    }

    public func probeBeacon(timeout: TimeInterval = 2.5, completion: @escaping (String?) -> Void) {
        stateLock.lock()
        guard TransferChannelPreferences.isEnabled(.lan) else {
            stateLock.unlock()
            DispatchQueue.main.async { completion(nil) }
            return
        }
        probeWaiters.append(completion)
        if isProbing {
            stateLock.unlock()
            return
        }
        let ticket = generation
        isProbing = true
        stateLock.unlock()

        workQueue.async { [weak self] in
            guard let self = self else { return }
            let found = self.sendProbeAndWait(timeout: TransferChannelPreferences.configuredTimeout(for: .lan) ?? timeout, ticket: ticket)
            let resolved = self.permitted(ticket) ? found : nil
            if let payload = resolved {
                OnlineGalleryClient.shared.recordDiscoveredHost(payload)
                OnlineGalleryClient.shared.applyDiscoveredBaseUrl(payload.url, hostId: payload.hostId, hostName: payload.hostName)
            }
            self.stateLock.lock()
            self.isProbing = false
            let waiters = self.probeWaiters
            self.probeWaiters.removeAll()
            self.stateLock.unlock()

            DispatchQueue.main.async {
                waiters.forEach { $0(resolved?.url) }
            }
        }
    }

    /// 扫描同一局域网下所有在线的工作相册电脑，返回去重后的主机列表（不改变当前绑定）。
    public func probeAllBeacons(timeout: TimeInterval = 1.2, completion: @escaping ([BeaconPayload]) -> Void) {
        guard TransferChannelPreferences.isEnabled(.lan) else {
            DispatchQueue.main.async { completion([]) }
            return
        }
        let ticket = generation
        workQueue.async { [weak self] in
            guard let self = self else { return }
            let found = self.collectAllBeacons(timeout: timeout, ticket: ticket)
            let allowed = self.permitted(ticket) ? found : []
            for item in allowed {
                OnlineGalleryClient.shared.recordDiscoveredHost(item)
            }
            DispatchQueue.main.async { completion(allowed) }
        }
    }

    private func collectAllBeacons(timeout: TimeInterval, ticket: UInt64) -> [BeaconPayload] {
        guard permitted(ticket) else { return [] }
        let handle = Darwin.socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP)
        guard handle >= 0 else { return [] }
        defer { Darwin.close(handle) }

        var enabled: Int32 = 1
        guard Darwin.setsockopt(handle, SOL_SOCKET, SO_BROADCAST, &enabled,
                                socklen_t(MemoryLayout<Int32>.size)) == 0 else { return [] }
        var receiveTimeout = timeval(tv_sec: 0, tv_usec: 300_000)
        _ = Darwin.setsockopt(handle, SOL_SOCKET, SO_RCVTIMEO, &receiveTimeout,
                              socklen_t(MemoryLayout<timeval>.size))

        let probe = Array(Self.probeMagic.utf8)
        for target in Self.localBroadcastTargets() {
            guard permitted(ticket) else { return [] }
            var address = sockaddr_in()
            address.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
            address.sin_family = sa_family_t(AF_INET)
            address.sin_port = OnlineGalleryClient.beaconPort.bigEndian
            address.sin_addr = target
            probe.withUnsafeBufferPointer { buffer in
                guard let base = buffer.baseAddress else { return }
                withUnsafePointer(to: &address) { pointer in
                    pointer.withMemoryRebound(to: sockaddr.self, capacity: 1) { socketAddress in
                        _ = Darwin.sendto(handle, UnsafeRawPointer(base), probe.count, 0, socketAddress,
                                          socklen_t(MemoryLayout<sockaddr_in>.size))
                    }
                }
            }
        }

        var byKey: [String: BeaconPayload] = [:]
        var ordered: [BeaconPayload] = []
        let deadline = Date().addingTimeInterval(max(0.4, timeout))
        var buffer = [UInt8](repeating: 0, count: 2048)
        while permitted(ticket) && Date() < deadline {
            var from = sockaddr_in()
            var fromLength = socklen_t(MemoryLayout<sockaddr_in>.size)
            let received = withUnsafeMutablePointer(to: &from) { pointer in
                pointer.withMemoryRebound(to: sockaddr.self, capacity: 1) { socketAddress in
                    Darwin.recvfrom(handle, &buffer, buffer.count, 0, socketAddress, &fromLength)
                }
            }
            guard received > 0 else { continue }
            let text = String(decoding: buffer[0..<received], as: UTF8.self)
            guard text.contains(Self.serviceMarker),
                  let payload = Self.parseBeaconPayload(fromBeaconJSON: text) else { continue }
            let key = payload.hostId.isEmpty ? payload.url : payload.hostId
            if byKey[key] == nil {
                byKey[key] = payload
                ordered.append(payload)
            }
        }
        return ordered
    }

    private func sendProbeAndWait(timeout: TimeInterval, ticket: UInt64) -> BeaconPayload? {
        guard permitted(ticket) else { return nil }
        let handle = Darwin.socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP)
        guard handle >= 0 else { return nil }
        defer { Darwin.close(handle) }

        var enabled: Int32 = 1
        guard Darwin.setsockopt(handle, SOL_SOCKET, SO_BROADCAST, &enabled,
                                socklen_t(MemoryLayout<Int32>.size)) == 0 else { return nil }
        // 每次 recvfrom 最多等 400ms，靠 deadline 控制总时长
        var receiveTimeout = timeval(tv_sec: 0, tv_usec: 400_000)
        _ = Darwin.setsockopt(handle, SOL_SOCKET, SO_RCVTIMEO, &receiveTimeout,
                              socklen_t(MemoryLayout<timeval>.size))

        let probe = Array(Self.probeMagic.utf8)
        for target in Self.localBroadcastTargets() {
            guard permitted(ticket) else { return nil }
            var address = sockaddr_in()
            address.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
            address.sin_family = sa_family_t(AF_INET)
            address.sin_port = OnlineGalleryClient.beaconPort.bigEndian
            address.sin_addr = target
            probe.withUnsafeBufferPointer { buffer in
                guard let base = buffer.baseAddress else { return }
                withUnsafePointer(to: &address) { pointer in
                    pointer.withMemoryRebound(to: sockaddr.self, capacity: 1) { socketAddress in
                        _ = Darwin.sendto(handle, UnsafeRawPointer(base), probe.count, 0, socketAddress,
                                          socklen_t(MemoryLayout<sockaddr_in>.size))
                    }
                }
            }
        }

        let deadline = Date().addingTimeInterval(timeout)
        var buffer = [UInt8](repeating: 0, count: 2048)
        while permitted(ticket) && Date() < deadline {
            var from = sockaddr_in()
            var fromLength = socklen_t(MemoryLayout<sockaddr_in>.size)
            let received = withUnsafeMutablePointer(to: &from) { pointer in
                pointer.withMemoryRebound(to: sockaddr.self, capacity: 1) { socketAddress in
                    Darwin.recvfrom(handle, &buffer, buffer.count, 0, socketAddress, &fromLength)
                }
            }
            guard received > 0 else { continue }   // 超时 → 回到 while 判 deadline
            let text = String(decoding: buffer[0..<received], as: UTF8.self)
            // 只认服务端标识，避免把别的 45832 占用者当成电脑在线相册
            guard text.contains(Self.serviceMarker) else { continue }
            if let payload = Self.parseBeaconPayload(fromBeaconJSON: text) {
                OnlineGalleryClient.shared.recordDiscoveredHost(payload)
                let paired = OnlineGalleryClient.shared.pairedHostId
                guard Self.shouldAcceptBeaconHost(pairedHostId: paired, incomingHostId: payload.hostId) else {
                    continue
                }
                return payload
            }
        }
        return nil
    }

    /// 解析信标 JSON：优先 `url`，退化用 `ip` + `port`，同时读取 `hostId` 与 `hostName`。
    public static func parseBeaconPayload(fromBeaconJSON text: String) -> BeaconPayload? {
        guard let data = text.data(using: .utf8),
              let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { return nil }
        var resolvedUrl = ""
        if let url = (object["url"] as? String)?.trimmingCharacters(in: .whitespaces), !url.isEmpty {
            resolvedUrl = url
        } else {
            let ip = (object["ip"] as? String)?.trimmingCharacters(in: .whitespaces) ?? ""
            guard !ip.isEmpty else { return nil }
            let port = (object["port"] as? NSNumber)?.intValue ?? OnlineGalleryClient.defaultPort
            resolvedUrl = "http://\(ip):\(port)"
        }
        let hostId = (object["hostId"] as? String)?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        let hostName = (object["hostName"] as? String)?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        return BeaconPayload(url: resolvedUrl, hostId: hostId, hostName: hostName)
    }

    /// 解析信标 JSON：优先 `url`，退化用 `ip` + `port`
    private static func pcUrl(fromBeaconJSON text: String) -> String? {
        parseBeaconPayload(fromBeaconJSON: text)?.url
    }

    /// 全局广播 + 各网段定向广播（部分路由器不转发无线客户端的全局广播）
    static func localBroadcastTargets() -> [in_addr] {
        var result: [in_addr] = []
        var seen = Set<UInt32>()
        func append(_ value: UInt32) {
            if seen.insert(value).inserted { result.append(in_addr(s_addr: value)) }
        }
        "255.255.255.255".withCString { append(Darwin.inet_addr($0)) }
        var first: UnsafeMutablePointer<ifaddrs>?
        guard Darwin.getifaddrs(&first) == 0, let start = first else { return result }
        defer { Darwin.freeifaddrs(start) }
        var current: UnsafeMutablePointer<ifaddrs>? = start
        while let item = current {
            let interface = item.pointee
            if let rawAddress = interface.ifa_addr, let rawMask = interface.ifa_netmask,
               rawAddress.pointee.sa_family == sa_family_t(AF_INET),
               (interface.ifa_flags & UInt32(IFF_UP)) != 0,
               (interface.ifa_flags & UInt32(IFF_LOOPBACK)) == 0 {
                let address = rawAddress.withMemoryRebound(to: sockaddr_in.self, capacity: 1) { $0.pointee.sin_addr.s_addr }
                let mask = rawMask.withMemoryRebound(to: sockaddr_in.self, capacity: 1) { $0.pointee.sin_addr.s_addr }
                append(address | ~mask)
            }
            current = interface.ifa_next
        }
        return result
    }

    /// 开始扫描。命中回调 URL；未命中回调 nil。可在失败后反复调用（带内部互斥）。
    public func discover(completion: @escaping (String?) -> Void) {
        stateLock.lock()
        if isRunning || !TransferChannelPreferences.isEnabled(.lan) {
            stateLock.unlock()
            completion(nil)
            return
        }
        let ticket = generation
        isRunning = true
        stateLock.unlock()

        workQueue.async { [weak self] in
            guard let self = self else { return }
            let found = self.scan(ticket: ticket)
            self.stateLock.lock()
            self.isRunning = false
            self.stateLock.unlock()

            if let url = found, self.permitted(ticket) {
                OnlineGalleryClient.shared.applyDiscoveredBaseUrl(url)
            }
            DispatchQueue.main.async { completion(self.permitted(ticket) ? found : nil) }
        }
    }

    // MARK: - 扫描主体

    private func scan(ticket: UInt64) -> String? {
        var candidates: [String] = []

        // 1) 历史可用地址优先（电脑 IP 通常不变）
        let prefs = UserDefaults.standard
        for key in [OnlineGalleryClient.prefLastGoodKey, OnlineGalleryClient.prefBeaconUrlKey] {
            if let value = prefs.string(forKey: key), let host = Self.host(from: value),
               host.lowercased() != "localhost", !host.hasPrefix("127."), !host.isEmpty, !candidates.contains(host) {
                candidates.append(host)
            }
        }

        // 2) 真实局域网网段的 /24 全量
        //
        // 【关键修复】原实现把 getifaddrs 返回的**所有**非回环 IPv4 都拿来做 /24 扫描，
        // 其中包含蜂窝接口（pdp_ip0，运营商大内网 10.x/172.x/100.64.x）。
        // 结果是：手机同时开着 Wi-Fi 和蜂窝时，候选地址会翻倍到 500+ 个，
        // 而扫描有 12 秒总预算 —— 一旦先扫到蜂窝那个 /24，12 秒会在
        // 254 个不可达地址上耗尽，**Wi-Fi 网段根本还没轮到**就 break，
        // discover() 返回 nil，表现就是「iPhone 读不到电脑在线相册」。
        // 现在按接口名剔除蜂窝/隧道类接口，只扫真实局域网。
        let lanAddresses = Self.lanIPv4Addresses()
        for localIP in lanAddresses {
            let parts = localIP.split(separator: ".")
            guard parts.count == 4 else { continue }
            let prefix = "\(parts[0]).\(parts[1]).\(parts[2])."
            if prefix.hasPrefix("127.") { continue }
            for i in 1...254 {
                let host = prefix + String(i)
                if !candidates.contains(host) { candidates.append(host) }
            }
        }

        guard !candidates.isEmpty else { return nil }

        let resultLock = NSLock()
        var found: String? = nil
        let group = DispatchGroup()
        let slots = DispatchSemaphore(value: 48)
        // 单个 /24 在 48 并发 + 1.6s 超时下约需 8~9 秒；给到 20 秒覆盖多网段与慢 Wi-Fi
        let deadline = Date().addingTimeInterval(20)

        for host in candidates {
            resultLock.lock()
            let done = found != nil
            resultLock.unlock()
            if !permitted(ticket) || done || Date() > deadline { break }

            slots.wait()
            group.enter()
            DispatchQueue.global(qos: .utility).async { [weak self] in
                defer {
                    slots.signal()
                    group.leave()
                }
                guard let self = self else { return }
                resultLock.lock()
                let alreadyFound = found != nil
                resultLock.unlock()
                if alreadyFound { return }

                if self.probe(host: host, ticket: ticket) {
                    resultLock.lock()
                    if found == nil { found = "http://\(host):\(Self.galleryPort)" }
                    resultLock.unlock()
                }
            }
        }

        _ = group.wait(timeout: .now() + 24)
        resultLock.lock()
        let final = found
        resultLock.unlock()
        return final
    }

    /// 单播探测：命中则返回 true（返回体必须带服务标识，避免误判其它 45835 占用者）
    private func probe(host: String, ticket: UInt64) -> Bool {
        guard let url = URL(string: "http://\(host):\(Self.galleryPort)/api/online/status") else {
            return false
        }
        var request = URLRequest(url: url)
        request.timeoutInterval = TransferChannelPreferences.configuredTimeout(for: .lan) ?? 1.0
        request.cachePolicy = .reloadIgnoringLocalCacheData

        let sem = DispatchSemaphore(value: 0)
        var hit = false
        let task = probeSession.dataTask(with: request) { data, response, _ in
            defer { sem.signal() }
            guard let http = response as? HTTPURLResponse, http.statusCode == 200,
                  let data = data,
                  let text = String(data: data, encoding: .utf8),
                  text.contains(Self.serviceMarker) else { return }
            if let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any] {
                let incomingHostId = object["hostId"] as? String
                let paired = OnlineGalleryClient.shared.pairedHostId
                if !Self.shouldAcceptBeaconHost(pairedHostId: paired, incomingHostId: incomingHostId) {
                    return
                }
            }
            hit = true
        }
        let key = ObjectIdentifier(task)
        stateLock.lock()
        guard generation == ticket, TransferChannelPreferences.isEnabled(.lan) else {
            stateLock.unlock(); task.cancel(); return false
        }
        active[key] = task
        task.resume()
        stateLock.unlock()
        defer {
            stateLock.lock(); active.removeValue(forKey: key); stateLock.unlock()
        }
        guard sem.wait(timeout: .now() + request.timeoutInterval + 0.6) == .success else { task.cancel(); return false }
        return permitted(ticket) && hit
    }

    // MARK: - 工具

    private static func host(from url: String) -> String? {
        var s = url.trimmingCharacters(in: .whitespaces)
        if let range = s.range(of: "://") { s = String(s[range.upperBound...]) }
        if let slash = s.firstIndex(of: "/") { s = String(s[..<slash]) }
        if let colon = s.lastIndex(of: ":") { s = String(s[..<colon]) }
        return s.isEmpty ? nil : s
    }

    /// 枚举本机**真实局域网**的 IPv4 地址，按「最可能是家庭/公司 LAN」排序。
    ///
    /// 与 `localIPv4Addresses()` 的区别：只保留 `en*`（Wi-Fi / 以太网）接口，
    /// 剔除蜂窝（`pdp_ip*`）、VPN/隧道（`utun*` / `ipsec*`）、AirDrop P2P（`awdl*` / `llw*`）
    /// 与网桥（`bridge*`）—— 这些网段的 /24 扫描纯属浪费扫描预算，会把 Wi-Fi 网段挤掉。
    private static func lanIPv4Addresses() -> [String] {
        let all = localIPv4Addresses()

        // 优先 192.168.x（家庭/小型办公最常见），其次 10.x，再次 172.16-31.x，最后其它
        func rank(_ ip: String) -> Int {
            if ip.hasPrefix("192.168.") { return 0 }
            if ip.hasPrefix("10.") { return 1 }
            if ip.hasPrefix("172.") {
                let second = Int(ip.split(separator: ".").dropFirst().first.map(String.init) ?? "") ?? 0
                if (16...31).contains(second) { return 2 }
            }
            if ip.hasPrefix("100.64.") || ip.hasPrefix("100.65.") { return 9 } // 运营商 CGNAT，最后扫
            return 5
        }

        return all
            .filter { !$0.ip.hasPrefix("169.254.") }   // 链路本地，无意义
            .sorted { rank($0.ip) < rank($1.ip) }
            .map { $0.ip }
    }

    /// 枚举本机所有非回环 IPv4 地址及其所属接口名（Wi-Fi、蜂窝、隧道均在内）
    private static func localIPv4Addresses() -> [(name: String, ip: String)] {
        var addresses: [(name: String, ip: String)] = []
        var ifaddrPtr: UnsafeMutablePointer<ifaddrs>? = nil
        guard getifaddrs(&ifaddrPtr) == 0, let first = ifaddrPtr else { return addresses }

        var ptr = first
        while true {
            let ifa = ptr.pointee
            if let addr = ifa.ifa_addr, addr.pointee.sa_family == UInt8(AF_INET) {
                let name = String(cString: ifa.ifa_name)
                var hostname = [CChar](repeating: 0, count: Int(NI_MAXHOST))
                let nameInfoResult = getnameinfo(
                    addr, socklen_t(addr.pointee.sa_len),
                    &hostname, socklen_t(hostname.count),
                    nil, 0, NI_NUMERICHOST
                )
                if nameInfoResult == 0 {
                    let ip = String(cString: hostname)
                    if !ip.isEmpty, !ip.hasPrefix("127."),
                       !addresses.contains(where: { $0.ip == ip }) {
                        addresses.append((name: name, ip: ip))
                    }
                }
            }
            guard let next = ifa.ifa_next else { break }
            ptr = next
        }
        freeifaddrs(ifaddrPtr)
        // 只保留 Wi-Fi / 以太网接口（iOS 上 Wi-Fi 是 en0），剔除蜂窝与隧道
        return addresses.filter { $0.name.hasPrefix("en") }
    }
}
