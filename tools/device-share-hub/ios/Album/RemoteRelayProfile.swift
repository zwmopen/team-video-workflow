import Foundation
import CryptoKit

/// Selectable cross-network transport strategy (mirrors PC & Android).
enum RemoteTransportStrategy: String, CaseIterable {
    case auto = "auto"
    case usbFirst = "usb_first"
    case lanFirst = "lan_first"
    case p2pFirst = "p2p_first"
    case r2First = "r2_first"

    var title: String {
        switch self {
        case .auto: return "自动选择（推荐）"
        case .usbFirst: return "USB 优先"
        case .lanFirst: return "局域网优先"
        case .p2pFirst: return "P2P 优先（失败切 R2）"
        case .r2First: return "R2 云端优先"
        }
    }

    var detail: String {
        switch self {
        case .auto: return "按连接情况自动切换 USB / 局域网 / 云端中转"
        case .usbFirst: return "优先走有线通道，失败自动切换局域网或云端"
        case .lanFirst: return "优先走同一 Wi-Fi 局域网直传"
        case .p2pFirst: return "跨网先试 P2P 直连，不通自动切 Cloudflare R2"
        case .r2First: return "适合 P2P 不稳定环境，直接走 R2 高速原画中转"
        }
    }
}

/// Public relay enrollment data. Private keys stay in Keychain and session tokens stay in memory.
struct RemoteRelayProfile {
    struct Stored {
        let endpoint: String
        let backupEndpoint: String?
        let certificate: [String: Any]
        let certificateSignature: String
    }

    private static let defaultsKey = "album.remoteRelayProfile.v1"
    private static let strategyKey = "album.transportStrategy.v1"
    private static let cacheLock = NSLock()
    private static var hasCachedProfile = false
    private static var cachedProfile: Stored?

    static var transportStrategy: RemoteTransportStrategy {
        get {
            let raw = UserDefaults.standard.string(forKey: strategyKey) ?? ""
            return RemoteTransportStrategy(rawValue: raw) ?? .auto
        }
        set {
            UserDefaults.standard.set(newValue.rawValue, forKey: strategyKey)
        }
    }

    static func requestLANAccess(pcBaseURL: String, completion: @escaping (Result<Bool, Error>) -> Void) {
        guard pcBaseURL.hasPrefix("http"),
              let url = URL(string: "\(pcBaseURL)/api/online/remote-enroll") else {
            completion(.failure(URLError(.badURL)))
            return
        }

        DispatchQueue.global(qos: .utility).async {
            guard let keys = try? RemoteIdentity.publicKeys(),
                  let signingKey = keys["signingPublicKey"],
                  let agreementKey = keys["agreementPublicKey"] else {
                DispatchQueue.main.async { completion(.failure(RemoteRelayError.invalidResponse)) }
                return
            }
            let body: [String: Any] = [
                "deviceId": DeviceIdentity.id,
                "deviceName": DeviceIdentity.name,
                "purpose": "access_request",
                "requestId": UUID().uuidString,
                "signingPublicKey": signingKey,
                "agreementPublicKey": agreementKey
            ]
            guard let bodyData = try? JSONSerialization.data(withJSONObject: body, options: []) else {
                DispatchQueue.main.async { completion(.failure(RemoteRelayError.invalidResponse)) }
                return
            }
            var req = URLRequest(url: url)
            req.httpMethod = "POST"
            req.timeoutInterval = 10
            req.setValue("application/json; charset=utf-8", forHTTPHeaderField: "Content-Type")
            req.httpBody = bodyData
            URLSession.shared.dataTask(with: req) { data, response, error in
                guard let http = response as? HTTPURLResponse,
                      let data = data,
                      let obj = try? JSONSerialization.jsonObject(with: data, options: []) as? [String: Any] else {
                    DispatchQueue.main.async { completion(.failure(error ?? RemoteRelayError.invalidResponse)) }
                    return
                }
                if http.statusCode == 403, obj["code"] as? String == "approval_pending" {
                    DispatchQueue.main.async { completion(.success(false)) }
                    return
                }
                if (200..<300).contains(http.statusCode), (obj["localApproved"] as? Bool) == true {
                    DispatchQueue.main.async { completion(.success(true)) }
                    return
                }
                guard (200..<300).contains(http.statusCode),
                      (obj["ok"] as? Bool) == true,
                      let endpoint = obj["endpoint"] as? String,
                      let cert = obj["certificate"] as? [String: Any],
                      let sig = obj["certificateSignature"] as? String else {
                    DispatchQueue.main.async { completion(.failure(RemoteRelayError.invalidResponse)) }
                    return
                }
                let result = Result { () -> Bool in
                    try save(endpoint: endpoint, certificate: cert, certificateSignature: sig, routeProfile: obj)
                    RemoteRelayClient.invalidateCachedSession()
                    return true
                }
                DispatchQueue.main.async { completion(result) }
            }.resume()
        }
    }

    static func save(endpoint: String, certificate: [String: Any],
                     certificateSignature: String, routeProfile: [String: Any] = [:]) throws {
        let normalized = try RemoteRelayClient.normalizeEndpoint(endpoint)
        try validate(certificate: certificate)
        guard !certificateSignature.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
            throw RemoteRelayError.invalidCertificate
        }
        var object: [String: Any] = [
            "endpoint": normalized,
            "certificate": certificate,
            "certificateSignature": certificateSignature.trimmingCharacters(in: .whitespacesAndNewlines)
        ]
        if let workspaceId = certificate["workspaceId"] as? String,
           verifiedBackup(routeProfile, primary: normalized, workspaceId: workspaceId) != nil {
            for key in ["relayRoutes", "relayRoutesSignature", "relayRoutesIssuerKey"] {
                object[key] = routeProfile[key]
            }
        }
        let data = try JSONSerialization.data(withJSONObject: object, options: [])
        UserDefaults.standard.set(String(data: data, encoding: .utf8), forKey: defaultsKey)
        cacheLock.lock()
        hasCachedProfile = false
        cachedProfile = nil
        cacheLock.unlock()
    }

    static func load() -> Stored? {
        cacheLock.lock()
        if hasCachedProfile {
            let hit = cachedProfile
            cacheLock.unlock()
            return hit
        }
        cacheLock.unlock()
        guard let raw = UserDefaults.standard.string(forKey: defaultsKey),
              let data = raw.data(using: .utf8),
              let object = try? JSONSerialization.jsonObject(with: data, options: []),
              let profile = object as? [String: Any],
              let endpoint = profile["endpoint"] as? String,
              let certificate = profile["certificate"] as? [String: Any],
              let signature = profile["certificateSignature"] as? String,
              let workspaceId = certificate["workspaceId"] as? String,
              let normalizedEndpoint = try? RemoteRelayClient.normalizeEndpoint(endpoint),
              (try? validate(certificate: certificate)) != nil,
              !signature.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
            cacheLock.lock()
            hasCachedProfile = true
            cachedProfile = nil
            cacheLock.unlock()
            return nil
        }
        let loaded = Stored(endpoint: normalizedEndpoint,
                            backupEndpoint: verifiedBackup(profile, primary: normalizedEndpoint,
                                                           workspaceId: workspaceId),
                            certificate: certificate,
                            certificateSignature: signature)
        cacheLock.lock()
        hasCachedProfile = true
        cachedProfile = loaded
        cacheLock.unlock()
        return loaded
    }

    static func clear() {
        UserDefaults.standard.removeObject(forKey: defaultsKey)
        cacheLock.lock()
        hasCachedProfile = true
        cachedProfile = nil
        cacheLock.unlock()
    }

    private static func verifiedBackup(_ profile: [String: Any], primary: String, workspaceId: String) -> String? {
        guard #available(iOS 13.0, *),
              let routes = profile["relayRoutes"] as? [String: String],
              let issuer = profile["relayRoutesIssuerKey"] as? [String: String],
              issuer["kty"] == "EC", issuer["crv"] == "P-256",
              let x = base64URLData(issuer["x"]), x.count == 32,
              let y = base64URLData(issuer["y"]), y.count == 32,
              let signature = base64URLData(profile["relayRoutesSignature"] as? String),
              let key = try? P256.Signing.PublicKey(x963Representation: Data([4]) + x + y),
              let proof = try? P256.Signing.ECDSASignature(rawRepresentation: signature),
              let issuerData = try? RemoteProtocol.canonicalData(issuer),
              let routeData = try? RemoteProtocol.canonicalData(routes),
              routes["workspaceId"] == workspaceId,
              let primaryAuthority = routes["primaryAuthority"],
              let backupAuthority = routes["backupAuthority"],
              (try? RemoteRelayClient.normalizeEndpoint("https://" + primaryAuthority)) == primary,
              let backup = try? RemoteRelayClient.normalizeEndpoint("https://" + backupAuthority),
              backup != primary else { return nil }
        let fingerprint = CryptoKit.SHA256.hash(data: issuerData).map { String(format: "%02x", $0) }.joined()
        guard workspaceId == "ws_" + String(fingerprint.prefix(32)),
              key.isValidSignature(proof, for: routeData) else { return nil }
        return backup
    }

    private static func base64URLData(_ value: String?) -> Data? {
        guard let value = value else { return nil }
        let normal = value.replacingOccurrences(of: "-", with: "+").replacingOccurrences(of: "_", with: "/")
        return Data(base64Encoded: normal.padding(toLength: (normal.count + 3) / 4 * 4,
                                                 withPad: "=", startingAt: 0))
    }

    private static func validate(certificate: [String: Any]) throws {
        guard let workspaceId = certificate["workspaceId"] as? String,
              let deviceId = certificate["deviceId"] as? String,
              !workspaceId.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
              !deviceId.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
              certificate["signingPublicKey"] != nil,
              certificate["agreementPublicKey"] != nil else {
            throw RemoteRelayError.invalidCertificate
        }
    }
}
