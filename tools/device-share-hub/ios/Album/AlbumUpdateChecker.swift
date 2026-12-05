import Foundation
import UIKit

enum AlbumUpdateChecker {
    private static let stableEndpoint = URL(string: "https://raw.githubusercontent.com/zwmopen/gallery-updates/refs/heads/main/latest.json")!
    private static let stableAltStoreSource = "https://raw.githubusercontent.com/zwmopen/gallery-updates/main/altstore.json"
    private static let sideStoreURL = URL(string: "sidestore://")!
    private static let altStoreURL = URL(string: "altstore://")!
    private static let altStoreClassicURL = URL(string: "altstore-classic://")!

    static func check(from controller: UIViewController) {
        let waiting = UIAlertController(title: nil, message: "正在检查新版本…", preferredStyle: .alert)
        controller.present(waiting, animated: true)

        let rawBase = OnlineGalleryClient.shared.resolveBaseUrl().trimmingCharacters(in: .whitespacesAndNewlines)
        let lanBase = rawBase.hasSuffix("/") ? String(rawBase.dropLast()) : rawBase

        let finish: (@escaping () -> Void) -> Void = { block in
            DispatchQueue.main.async {
                if waiting.presentingViewController != nil {
                    waiting.dismiss(animated: true, completion: block)
                } else {
                    block()
                }
            }
        }

        let handleManifest: ([String: Any], Bool) -> Void = { object, viaLan in
            let iosBlock = object["ios"] as? [String: Any]
            let raw = (iosBlock?["version_name"] as? String)
                ?? (object["version_name"] as? String)
                ?? (object["tag_name"] as? String) ?? ""
            let candidate = raw.replacingOccurrences(of: "v", with: "", options: [.anchored, .caseInsensitive])
            let candidateBuild = (iosBlock?["build"] as? NSNumber)?.intValue ?? 0
            let current = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "0.0.0"
            let currentBuild = Int(Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "") ?? 0
            let notes = ((object["notes"] as? String) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
            let channelLabel = viaLan ? "局域网电脑中转" : "云端直连"
            finish {
                guard isNewer(candidate: candidate, build: candidateBuild, than: current, currentBuild: currentBuild) else {
                    show(
                        controller,
                        title: "已经是最新版本",
                        message: "当前版本 \(current)（build \(currentBuild)）\n检查通道：\(channelLabel)"
                    )
                    return
                }
                let source = viaLan ? "\(lanBase)/altstore.json" : stableAltStoreSource
                showUpdate(
                    controller,
                    candidate: candidate,
                    candidateBuild: candidateBuild,
                    current: current,
                    currentBuild: currentBuild,
                    notes: notes,
                    viaLan: viaLan,
                    source: source
                )
            }
        }

        let tryCloud: () -> Void = {
            fetchManifest(url: stableEndpoint, timeout: 8.0) { object in
                guard let object = object else {
                    finish {
                        show(
                            controller,
                            title: "检查失败",
                            message: "局域网电脑中转与云端更新源均暂不可达，请确认手机与电脑在同一 Wi-Fi 且电脑端在线相册已启动。"
                        )
                    }
                    return
                }
                handleManifest(object, false)
            }
        }

        if !lanBase.isEmpty, let lanManifestURL = URL(string: "\(lanBase)/latest.json") {
            fetchManifest(url: lanManifestURL, timeout: 3.0) { object in
                if let object = object {
                    handleManifest(object, true)
                } else {
                    tryCloud()
                }
            }
        } else {
            tryCloud()
        }
    }

    private static func fetchManifest(url: URL, timeout: TimeInterval, completion: @escaping ([String: Any]?) -> Void) {
        var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: timeout)
        request.setValue("zwm-album-ios", forHTTPHeaderField: "User-Agent")
        URLSession.shared.dataTask(with: request) { data, response, error in
            guard error == nil,
                  let http = response as? HTTPURLResponse,
                  http.statusCode == 200,
                  let data = data,
                  let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                  (object["ios"] != nil || object["version_name"] != nil) else {
                completion(nil)
                return
            }
            completion(object)
        }.resume()
    }

    private static func showUpdate(
        _ controller: UIViewController,
        candidate: String,
        candidateBuild: Int,
        current: String,
        currentBuild: Int,
        notes: String,
        viaLan: Bool,
        source: String
    ) {
        var msg = "当前版本 \(current)（build \(currentBuild)），通过\(viaLan ? "局域网电脑中转" : "云端更新源")检测到新版。"
        if !notes.isEmpty {
            let trimmed = notes.count > 180 ? String(notes.prefix(180)) + "…" : notes
            msg += "\n\n更新内容：\n\(trimmed)"
        }
        msg += "\n\n受苹果系统限制，iPhone 需通过 SideStore / AltStore 或电脑数据线安装更新，升级不会删除现有作品与记录。"

        let alert = UIAlertController(
            title: "发现新版本 \(candidate)（build \(candidateBuild)）",
            message: msg,
            preferredStyle: .alert
        )

        let hasSideStore = UIApplication.shared.canOpenURL(sideStoreURL)
        let hasAltStore = UIApplication.shared.canOpenURL(altStoreURL)
        let hasAltClassic = UIApplication.shared.canOpenURL(altStoreClassicURL)

        if hasSideStore || (!hasAltStore && !hasAltClassic) {
            alert.addAction(UIAlertAction(title: "打开 SideStore 更新", style: .default) { _ in
                UIApplication.shared.open(sideStoreURL, options: [:]) { ok in
                    if !ok {
                        DispatchQueue.main.async {
                            show(
                                controller,
                                title: "未能直接打开 SideStore",
                                message: "请确认手机已安装 SideStore，或在桌面手动打开 SideStore → My Apps 点击“更新”。"
                            )
                        }
                    }
                }
            })

            let encoded = source.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? source
            if let addSourceURL = URL(string: "sidestore://source?url=\(encoded)") {
                alert.addAction(UIAlertAction(title: "一键添加\(viaLan ? "局域网" : "")更新源到 SideStore", style: .default) { _ in
                    UIPasteboard.general.string = source
                    UIApplication.shared.open(addSourceURL, options: [:]) { ok in
                        if !ok {
                            DispatchQueue.main.async {
                                show(
                                    controller,
                                    title: "更新源已复制",
                                    message: "未能自动跳转 SideStore，已复制地址：\n\(source)\n\n请手动打开 SideStore → Sources → + 粘贴。"
                                )
                            }
                        }
                    }
                })
            }
        }

        if hasAltStore || hasAltClassic {
            let target = hasAltStore ? altStoreURL : altStoreClassicURL
            alert.addAction(UIAlertAction(title: "打开 AltStore 更新", style: .default) { _ in
                UIApplication.shared.open(target, options: [:], completionHandler: nil)
            })
        }

        alert.addAction(UIAlertAction(title: "复制\(viaLan ? "局域网" : "")更新源地址", style: .default) { _ in
            UIPasteboard.general.string = source
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) {
                show(
                    controller,
                    title: "更新源已复制",
                    message: "地址：\n\(source)\n\n打开 SideStore → Sources → + 粘贴即可\(viaLan ? "（局域网免代理高速下载）" : "")。"
                )
            }
        })
        alert.addAction(UIAlertAction(title: "稍后", style: .cancel))
        controller.present(alert, animated: true)
    }

    private static func isNewer(candidate: String, build: Int, than current: String, currentBuild: Int) -> Bool {
        let left = candidate.split(separator: ".").map { Int($0.prefix { $0.isNumber }) ?? 0 }
        let right = current.split(separator: ".").map { Int($0.prefix { $0.isNumber }) ?? 0 }
        for index in 0..<max(left.count, right.count) {
            let a = index < left.count ? left[index] : 0
            let b = index < right.count ? right[index] : 0
            if a != b { return a > b }
        }
        return build > currentBuild
    }

    private static func show(_ controller: UIViewController, title: String, message: String) {
        let alert = UIAlertController(title: title, message: message, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "知道了", style: .default))
        controller.present(alert, animated: true)
    }
}
