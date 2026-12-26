import UIKit
import Network

public struct OnlineCategoryItem: Codable, Hashable {
    public let name: String
    public let count: Int
}

public struct OnlineCategoriesResult: Codable {
    public let categories: [OnlineCategoryItem]
    public let stages: [OnlineCategoryItem]
    public let total: Int
}

public struct OnlineWorkEntry: Identifiable, Hashable {
    public let id: String
    public let title: String
    public let destination: String
    public let stage: String
    public let useCount: Int
    public let maxUses: Int
    public let used: Bool
    public let remainingUses: Int
    public let statusLabel: String
    public let videoFilename: String
    public let livePhotos: [String: String]
    public var hasLivePhotos: Bool { !livePhotos.isEmpty }

    public func liveVideoFilename(for imagePath: String) -> String? {
        if let direct = livePhotos[imagePath], !direct.isEmpty { return direct }
        let norm = imagePath.replacingOccurrences(of: "\\", with: "/")
        if let normHit = livePhotos[norm], !normHit.isEmpty { return normHit }
        let bn = (norm as NSString).lastPathComponent
        for (k, v) in livePhotos where !v.isEmpty {
            let kNorm = k.replacingOccurrences(of: "\\", with: "/")
            if (kNorm as NSString).lastPathComponent == bn {
                return v
            }
        }
        return nil
    }
    public let images: [String]
    public let imageCount: Int
    public let copyText: String
    public let hasCopyText: Bool
    public let dispatchedTo: [String]
    public let updatedAt: Double
    /// 在线回收站专用：是否已被电脑端标记为垃圾样本
    public let garbage: Bool
    /// 在线回收站专用：人工垃圾备注（quality_tag.json / manifest.json）
    public let garbageRemark: String
    /// 电脑端作品文件夹的绝对路径（用于「复制路径」按钮）
    public let path: String
    /// DSH-135: 首次分享时间戳（毫秒）
    public let firstSharedAtMs: Double
    /// DSH-135: 移入回收站倒计时过期时间戳（毫秒）
    public let expireAtMs: Double
    /// 2026-10-27 定标：最近一次被使用的时间戳（毫秒）。
    /// 「手机端被使用的，最新被使用过的必须置顶」—— 排序要用这一项，而不是 firstSharedAtMs
    /// （后者是首次发送时间，第二次以后再发不会变，永远排不到最上面）。
    public let lastUsedAtMs: Double
    /// DSH-135: 首发设备名称
    public let originDevice: String
    /// DSH-137: 已分发版本标签列表
    public let dispatchedVersions: [String]
    /// 季节标签：春季 / 夏季 / 秋季 / 冬季 / 四季通用
    public let season: String
    /// 流量标签：精准流量团建 / 泛流量游戏攻略
    public let flowType: String
    /// 完整标签数组
    public let tags: [String]
    /// 通用多级目录与动态维度（零硬编码）
    public let categoryRaw: String
    public let subCategory: String
    public let thirdCategory: String
    public let month: String
    public let facets: [String: [String]]
    public let workLabels: AlbumWorkLabels
    /// 对比视图专用：每页成品图对应的原素材请求标识（如 "__src__:P1_封面.png"）
    public let sourceImages: [String]
    /// 对比视图专用：每页原素材原始文件名（如 "cover.jpg"）
    public let sourceNames: [String]
    /// 是否具备原素材对比图
    public let hasSourceCompare: Bool
    /// 原素材与成品最大相似度（0.0 ~ 1.0）
    public let maxSimilarity: Double
    /// 相似度安全审计标签（如 "🛡️相似度安全"）
    public let similarityTag: String
    /// DSH-170: 纯文字三标签
    public let pipelineBadge: String
    public let formattedDate: String
    public let imageCountText: String

    public init(id: String, title: String, destination: String, stage: String,
                useCount: Int, maxUses: Int, used: Bool, remainingUses: Int,
                statusLabel: String, images: [String], imageCount: Int,
                copyText: String, hasCopyText: Bool, dispatchedTo: [String],
                updatedAt: Double, garbage: Bool = false, garbageRemark: String = "",
                path: String = "", firstSharedAtMs: Double = 0, expireAtMs: Double = 0,
                lastUsedAtMs: Double = 0,
                originDevice: String = "", dispatchedVersions: [String] = [],
                season: String = "四季通用", flowType: String = "精准流量团建", tags: [String] = [],
                workLabels: AlbumWorkLabels = AlbumWorkLabels(),
                sourceImages: [String] = [], sourceNames: [String] = [],
                hasSourceCompare: Bool = false, maxSimilarity: Double = 0, similarityTag: String = "",
                pipelineBadge: String = "网页GPT", formattedDate: String = "2026-10-20-10:20", imageCountText: String = "",
                videoFilename: String = "", livePhotos: [String: String] = [:],
                categoryRaw: String = "", subCategory: String = "", thirdCategory: String = "",
                month: String = "", facets: [String: [String]] = [:]) {
        self.id = id
        self.title = title.isEmpty ? id : title
        self.destination = destination.isEmpty ? "其他" : destination
        self.stage = stage
        self.useCount = useCount
        self.maxUses = maxUses <= 0 ? 2 : maxUses
        self.used = used || useCount > 0
        self.remainingUses = max(0, remainingUses)
        self.statusLabel = statusLabel
        self.videoFilename = videoFilename
        self.livePhotos = livePhotos
        self.images = images
        self.imageCount = imageCount > 0 ? imageCount : images.count
        self.copyText = copyText
        self.hasCopyText = hasCopyText || !copyText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
        self.dispatchedTo = dispatchedTo
        self.updatedAt = updatedAt
        self.garbage = garbage
        self.garbageRemark = garbageRemark
        self.path = path
        self.firstSharedAtMs = firstSharedAtMs
        self.expireAtMs = expireAtMs
        // 服务端没记过使用时间（旧库/未升级）时回落首次发送或更新时间，保证排序有值可用
        self.lastUsedAtMs = lastUsedAtMs > 0 ? lastUsedAtMs : (firstSharedAtMs > 0 ? firstSharedAtMs : updatedAt)
        self.originDevice = originDevice
        self.dispatchedVersions = dispatchedVersions
        self.season = season
        self.flowType = flowType
        self.tags = tags
        self.categoryRaw = categoryRaw
        self.subCategory = subCategory
        self.thirdCategory = thirdCategory
        self.month = month
        self.facets = facets
        self.workLabels = workLabels
        self.sourceImages = sourceImages
        self.sourceNames = sourceNames
        self.hasSourceCompare = hasSourceCompare || sourceImages.contains(where: { !$0.isEmpty })
        self.maxSimilarity = maxSimilarity
        self.similarityTag = similarityTag
        self.pipelineBadge = pipelineBadge.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ? "网页GPT" : pipelineBadge.trimmingCharacters(in: .whitespacesAndNewlines)
        self.formattedDate = formattedDate.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ? "2026-10-20-10:20" : formattedDate.trimmingCharacters(in: .whitespacesAndNewlines)
        self.imageCountText = imageCountText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ? "\(imageCount)图" : imageCountText.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    public static func from(dict: [String: Any]) -> OnlineWorkEntry? {
        guard let id = dict["id"] as? String, !id.isEmpty else { return nil }
        let title = (dict["title"] as? String) ?? id
        let destination = (dict["destination"] as? String) ?? "其他"
        let stage = (dict["stage"] as? String) ?? ""
        let useCount = (dict["useCount"] as? Int) ?? 0
        let maxUses = (dict["maxUses"] as? Int) ?? 2
        let used = (dict["used"] as? Bool) ?? (useCount > 0)
        let remainingUses = (dict["remainingUses"] as? Int) ?? max(0, maxUses - useCount)
        let statusLabel = (dict["statusLabel"] as? String) ?? ""
        let images = (dict["images"] as? [String]) ?? []
        let imageCount = (dict["imageCount"] as? Int) ?? images.count
        let copyText = (dict["copyText"] as? String) ?? ""
        let hasCopyText = (dict["hasCopyText"] as? Bool) ?? !copyText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
        let dispatchedTo = (dict["dispatchedTo"] as? [String]) ?? []
        let rawCreated = (dict["createdAtMs"] as? NSNumber)?.doubleValue
            ?? (dict["createdAtMs"] as? Double)
            ?? Double((dict["createdAtMs"] as? Int64) ?? Int64((dict["createdAtMs"] as? Int) ?? 0))
        let rawUpdated = (dict["updatedAt"] as? NSNumber)?.doubleValue
            ?? (dict["updatedAt"] as? Double)
            ?? Double((dict["updatedAt"] as? Int64) ?? Int64((dict["updatedAt"] as? Int) ?? 0))
        let rawSortTime = rawCreated > 0 ? rawCreated : rawUpdated
        let updatedAt: Double
        if rawSortTime <= 0 {
            // A missing timestamp must not become each device's current time;
            // zero is deterministic and the server normally supplies createdAtMs.
            updatedAt = 0
        } else if rawSortTime < 10000000000.0 {
            updatedAt = rawSortTime * 1000.0
        } else {
            updatedAt = rawSortTime
        }

        // 在线回收站接口在每套作品上挂一个 garbage 对象：
        // ["marked": Bool, "remark": String, "markedBy": String, "markedAt": String]
        var garbage = false
        var garbageRemark = ""
        if let garbageObj = dict["garbage"] as? [String: Any] {
            garbage = (garbageObj["marked"] as? Bool) ?? false
            garbageRemark = ((garbageObj["remark"] as? String) ?? "")
                .trimmingCharacters(in: .whitespacesAndNewlines)
        }

        let firstSharedAtMs = (dict["firstSharedAtMs"] as? Double) ?? Double((dict["firstSharedAtMs"] as? Int) ?? 0)
        let expireAtMs = (dict["expireAtMs"] as? Double) ?? Double((dict["expireAtMs"] as? Int) ?? 0)
        let lastUsedAtMs = (dict["lastUsedAtMs"] as? Double) ?? Double((dict["lastUsedAtMs"] as? Int) ?? 0)
        let originDevice = (dict["originDevice"] as? String) ?? ""
        let dispatchedVersions = (dict["dispatchedVersions"] as? [String]) ?? []
        let tags = (dict["tags"] as? [String]) ?? []
        let categoryRaw = ((dict["categoryRaw"] as? String) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        let subCategory = ((dict["subCategory"] as? String) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        let thirdCategory = ((dict["thirdCategory"] as? String) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        let month = ((dict["month"] as? String) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        var facets: [String: [String]] = [:]
        if let fDict = dict["facets"] as? [String: Any] {
            for (k, v) in fDict {
                if let arr = v as? [Any] {
                    facets[k] = arr.compactMap { ($0 as? String)?.trimmingCharacters(in: .whitespacesAndNewlines) }.filter { !$0.isEmpty }
                }
            }
        }
        // Keep empty slots: sourceImages/sourceNames are page-aligned with images.
        // Filtering or compressing them shifts later pages onto the wrong output.
        let rawSourceImages = (dict["sourceImages"] as? [Any] ?? []).map {
            ($0 as? String)?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        }
        let rawSourceNames = (dict["sourceNames"] as? [Any] ?? []).map {
            ($0 as? String)?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        }
        var sourceImages = images.indices.map { index in
            index < rawSourceImages.count ? rawSourceImages[index] : ""
        }
        var sourceNames = images.indices.map { index in
            index < rawSourceNames.count ? rawSourceNames[index] : ""
        }
        // 老快照可能只有 sourceNames，没有新字段 sourceImages。用成品页位重建
        // __src__ token，服务端会在目标作品目录内解析对应原素材；不能把页位压缩掉。
        if !sourceNames.allSatisfy({ $0.isEmpty }) {
            for index in images.indices where sourceImages[index].isEmpty && !sourceNames[index].isEmpty {
                let normalizedOutput = images[index].replacingOccurrences(of: "\\", with: "/")
                let outputName = (normalizedOutput as NSString).lastPathComponent
                if !outputName.isEmpty { sourceImages[index] = "__src__:\(outputName)" }
            }
        }
        let hasSourceCompare = (dict["hasSourceCompare"] as? Bool) ?? sourceImages.contains(where: { !$0.isEmpty })
        let maxSimilarity = (dict["maxSimilarity"] as? Double) ?? Double((dict["maxSimilarity"] as? Int) ?? 0)
        let similarityTag = (dict["similarityTag"] as? String) ?? ""

        var season = ((dict["season"] as? String) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        if season.isEmpty {
            let combined = "\(title) \(destination)"
            if ["秋", "中秋", "国庆", "红枫", "银杏", "蟹", "晒秋", "柿子", "桂花"].contains(where: { combined.contains($0) }) {
                season = "秋季"
            } else if ["冬", "滑雪", "温泉", "私汤", "泡汤", "年会", "跨年", "围炉"].contains(where: { combined.contains($0) }) {
                season = "冬季"
            } else if ["夏", "避暑", "玩水", "漂流", "溯溪", "水枪", "桨板", "皮划艇"].contains(where: { combined.contains($0) }) {
                season = "夏季"
            } else if ["春", "踏青", "赏花", "樱花", "采茶", "春游"].contains(where: { combined.contains($0) }) {
                season = "春季"
            } else {
                season = "四季通用"
            }
        }

        var flowType = ((dict["flowType"] as? String) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        if flowType.isEmpty {
            let combined = "\(title) \(destination)"
            if destination.contains("游戏") || ["游戏", "桌游", "破冰", "冷场", "惩罚"].contains(where: { combined.contains($0) }) {
                flowType = "泛流量游戏攻略"
            } else {
                flowType = "精准流量团建"
            }
        }

        var pipelineBadge = ((dict["pipelineBadge"] as? String) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        if pipelineBadge.isEmpty {
            let pl = (dict["pipeline"] as? String) ?? ""
            let f = (title + " " + id).uppercased()
            if f.contains("CDP-A") || f.contains("网页GPT-A") || f.contains("ORLANDOCARDOZO706") || f.contains("账号1") {
                pipelineBadge = "网页GPT-A"
            } else if f.contains("CDP-B") || f.contains("网页GPT-B") || f.contains("账号2") || f.contains("账号3") {
                pipelineBadge = "网页GPT-B"
            } else if f.contains("CDP") {
                pipelineBadge = f.contains("A") ? "网页GPT-A" : "网页GPT-B"
            } else if f.contains("CODEX") || pl.contains("Codex") {
                pipelineBadge = "Codex-API"
            } else if f.contains("GPT-A") {
                pipelineBadge = "网页GPT-A"
            } else if f.contains("GPT-B") {
                pipelineBadge = "网页GPT-B"
            } else {
                pipelineBadge = "网页GPT"
            }
        }

        var formattedDate = ((dict["formattedDate"] as? String) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        if formattedDate.isEmpty && updatedAt > 0 {
            let date = Date(timeIntervalSince1970: updatedAt / 1000.0)
            let formatter = DateFormatter()
            formatter.locale = Locale(identifier: "zh_CN")
            formatter.dateFormat = "yyyy-MM-dd-HH:mm"
            formattedDate = formatter.string(from: date)
        }
        if formattedDate.isEmpty { formattedDate = "2026-10-20-10:20" }

        var imageCountText = ((dict["imageCountText"] as? String) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        if imageCountText.isEmpty {
            imageCountText = "\(imageCount)图"
        }

        return OnlineWorkEntry(
            id: id, title: title, destination: destination, stage: stage,
            useCount: useCount, maxUses: maxUses, used: used, remainingUses: remainingUses,
            statusLabel: statusLabel, images: images, imageCount: imageCount,
            copyText: copyText, hasCopyText: hasCopyText, dispatchedTo: dispatchedTo,
            updatedAt: updatedAt, garbage: garbage, garbageRemark: garbageRemark,
            path: (dict["path"] as? String) ?? "",
            firstSharedAtMs: firstSharedAtMs, expireAtMs: expireAtMs,
            lastUsedAtMs: lastUsedAtMs,
            originDevice: originDevice, dispatchedVersions: dispatchedVersions,
            season: season, flowType: flowType, tags: tags,
            workLabels: AlbumWorkLabels(projection: dict["workLabels"] as? [String: Any] ?? [:]),
            sourceImages: sourceImages, sourceNames: sourceNames,
            hasSourceCompare: hasSourceCompare, maxSimilarity: maxSimilarity,
            similarityTag: similarityTag,
            pipelineBadge: pipelineBadge, formattedDate: formattedDate, imageCountText: imageCountText,
            videoFilename: (dict["videoFilename"] as? String) ?? "",
            livePhotos: (dict["livePhotos"] as? [String: String]) ?? [:],
            categoryRaw: categoryRaw,
            subCategory: subCategory,
            thirdCategory: thirdCategory,
            month: month,
            facets: facets
        )
    }
}

public struct OnlineViewState: Codable, Equatable {
    public let viewMode: String
    public let updatedAt: Double
    public let updatedBy: String
}

public struct OnlineUseResult {
    public let ok: Bool
    public let workId: String
    public let useCount: Int
    public let remainingUses: Int
    public let moved: Bool
    public let message: String
    public let firstSharedAtMs: Double
    public let expireAtMs: Double
    public let originDevice: String

    public init(ok: Bool, workId: String, useCount: Int, remainingUses: Int, moved: Bool, message: String,
                firstSharedAtMs: Double = 0, expireAtMs: Double = 0, originDevice: String = "") {
        self.ok = ok
        self.workId = workId
        self.useCount = useCount
        self.remainingUses = remainingUses
        self.moved = moved
        self.message = message
        self.firstSharedAtMs = firstSharedAtMs
        self.expireAtMs = expireAtMs
        self.originDevice = originDevice
    }
}

public final class ImageLoadRequest {
    private let lock = NSLock()
    private var task: URLSessionDataTask?
    private var cancelled = false

    public var isCancelled: Bool {
        lock.lock()
        defer { lock.unlock() }
        return cancelled
    }

    public func cancel() {
        lock.lock()
        cancelled = true
        let activeTask = task
        task = nil
        lock.unlock()
        activeTask?.cancel()
    }

    fileprivate func attach(_ task: URLSessionDataTask) {
        lock.lock()
        let shouldCancel = cancelled
        if !shouldCancel {
            self.task = task
        }
        lock.unlock()
        if shouldCancel {
            task.cancel()
        }
    }

    fileprivate func clearTask() {
        lock.lock()
        task = nil
        lock.unlock()
    }
}

public final class OnlineGalleryClient {
    static let routeChanged = Notification.Name("albumGalleryRouteChanged")
    public static let shared = OnlineGalleryClient()
    public static let defaultPort = 45835
    private let prefs = UserDefaults.standard
    private let prefCustomUrlKey = "customPcServerUrl"
    /// 局域网信标：电脑端每 2 秒广播一次自身地址
    static let beaconPort: UInt16 = 45832
    static let prefManualUrlKey = "manualPcServerUrl"
    static let prefBeaconUrlKey = "beaconPcServerUrl"
    static let prefBeaconAtKey = "beaconPcServerAtMs"
    static let prefLastGoodKey = "lastGoodPcServerUrl"
    static let prefPairedHostIdKey = "pairedPcHostId"
    static let prefPairedHostNameKey = "pairedPcHostName"
    static let prefSavedHostsKey = "savedPcHostsJson"
    /// 信标地址保鲜期：超过该时长视为陈旧
    static let beaconFreshMs: Double = 5 * 60 * 1000
    private var cachedBaseUrl: String?

    private let session: URLSession
    /// DSH-201：原图下载专用会话。
    /// 原图单张 2~4MB，弱网下用列表/缩略图那套 60 秒资源超时会把**正常但慢**的传输判死；
    /// 并发也收敛到 3 条 —— 手机实测 10 张 30MB 用了 131 秒，就是 20 条并发把上行打满后
    /// 各自只剩十几 KB/s，超时重试又从 0 开始，越重试越卡。
    private let fullImageSession: URLSession
    private let galleryNetwork = NWPathMonitor()
    /// 同时在飞的图片请求上限
    private static let fullImageConcurrency = 3
    private let thumbnailMaxAttempts = 3
    private let thumbnailRetryDelay: TimeInterval = 0.5
    private let originalMaxAttempts = 3
    private let originalRetryDelay: TimeInterval = 1.5
    private let listRequestLock = NSLock()
    private let stateLock = NSLock()
    private var lastLanHealthyAt: TimeInterval = 0
    private var lastLoopbackFailedAt: TimeInterval = 0
    private var hasObservedNetworkPath: Bool = false
    private var latestCategoriesRequestID: UInt64 = 0
    private var latestWorksRequestID: UInt64 = 0
    private var lastAppliedWorksScanRevision: Int = -1
    private var lastObservedServerScanRevision: Int = -1
    private var discoveredHosts: [String: SavedPcHost] = [:]
    public private(set) var isUsingRemoteCatalog: Bool = false
    private var lastRemoteCategoriesResult: OnlineCategoriesResult?
    // Cache reads and UIImage decoding must stay off the main thread during list rendering.
    private let imageIOQueue = DispatchQueue(label: "com.zwm.album.onlineImageIO", qos: .userInitiated, attributes: .concurrent)
    private let imageCache = NSCache<NSString, UIImage>()
    private let fileManager = FileManager.default
    private let diskCacheURL: URL

    private init() {
        let config = URLSessionConfiguration.default
        config.timeoutIntervalForRequest = 25
        config.timeoutIntervalForResource = 60
        config.httpMaximumConnectionsPerHost = 20
        // 局域网直连绝不走系统代理（如 Clash / VPN HTTP 代理），避免内网 192.168.x.x:45835 被劫持报离线
        config.connectionProxyDictionary = [:]
        // DSH-201：原图另起一套参数。60 秒资源超时对 3MB 原图在弱网下太短，
        // 一旦被判死就整张重下（服务端没有 Range），等于把已经收到的字节全扔了。
        let fullConfig = URLSessionConfiguration.default
        fullConfig.timeoutIntervalForRequest = 30
        fullConfig.timeoutIntervalForResource = 180
        fullConfig.httpMaximumConnectionsPerHost = Self.fullImageConcurrency
        fullConfig.waitsForConnectivity = false
        fullConfig.connectionProxyDictionary = [:]
        let caches = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0]
        let cacheDirectory = caches.appendingPathComponent("OnlineGalleryImageCache", isDirectory: true)
        try? FileManager.default.createDirectory(at: cacheDirectory, withIntermediateDirectories: true)
        self.session = URLSession(configuration: config)
        self.fullImageSession = URLSession(configuration: fullConfig)
        self.diskCacheURL = cacheDirectory
        var lastRoute: String?
        galleryNetwork.pathUpdateHandler = { [weak self] path in
            let route = path.usesInterfaceType(.wifi) || path.usesInterfaceType(.wiredEthernet)
                ? "lan" : path.usesInterfaceType(.cellular) ? "cellular" : "other"
            if let self = self {
                self.stateLock.lock()
                self.hasObservedNetworkPath = true
                self.stateLock.unlock()
            }
            defer { lastRoute = route }
            guard lastRoute != nil, lastRoute != route else { return }
            DispatchQueue.main.async {
                NotificationCenter.default.post(name: Self.routeChanged, object: nil)
            }
        }
        galleryNetwork.start(queue: DispatchQueue(label: "album.gallery-network"))
        imageCache.countLimit = 500
        imageCache.totalCostLimit = 120 * 1024 * 1024 // 120MB 内存缓存
        trimDiskCacheIfNeeded()   // DSH-188：目录原本只写不淘汰，实测已膨胀到 881MB
    }

    // ---- DSH-188：在线图磁盘缓存淘汰 ----
    /// 上限 400MB，超量后按 mtime 从旧到新裁到 300MB（防止「只写不删」把 App 数据容器顶到 1GB+）。
    private static let diskCacheMaxBytes: Int64 = 400 * 1024 * 1024
    private static let diskCacheTrimBytes: Int64 = 300 * 1024 * 1024
    private let diskTrimLock = NSLock()
    private var diskWriteCounter = 0

    /// 每次落盘后调用：每 30 次写才做一次目录体检，避免频繁 contentsOfDirectory 开销。
    private func maybeTrimAfterWrite() {
        diskTrimLock.lock()
        diskWriteCounter += 1
        let shouldTrim = diskWriteCounter >= 30
        if shouldTrim { diskWriteCounter = 0 }
        diskTrimLock.unlock()
        if shouldTrim { trimDiskCacheIfNeeded() }
    }

    /// 按修改时间淘汰最旧文件，直到目录体积 <= trimBytes。后台并发队列执行，不挡启动与渲染。
    func trimDiskCacheIfNeeded() {
        imageIOQueue.async { [weak self] in
            guard let self = self else { return }
            let fm = FileManager.default
            guard let urls = try? fm.contentsOfDirectory(
                at: self.diskCacheURL,
                includingPropertiesForKeys: [.contentModificationDateKey, .fileSizeKey, .isDirectoryKey],
                options: .skipsHiddenFiles) else { return }
            var items: [(url: URL, mtime: TimeInterval, size: Int64)] = []
            var total: Int64 = 0
            for u in urls {
                guard let rv = try? u.resourceValues(forKeys: [.contentModificationDateKey, .fileSizeKey, .isDirectoryKey]),
                      rv.isDirectory != true,
                      let mtime = rv.contentModificationDate?.timeIntervalSince1970 else { continue }
                let size = Int64(rv.fileSize ?? 0)
                total += size
                items.append((u, mtime, size))
            }
            guard total > OnlineGalleryClient.diskCacheMaxBytes else { return }
            items.sort { $0.mtime < $1.mtime }
            var freed: Int64 = 0
            for it in items {
                guard total - freed > OnlineGalleryClient.diskCacheTrimBytes else { break }
                do {
                    try fm.removeItem(at: it.url)
                    freed += it.size
                } catch {
                    // 单文件删除失败不中断整体淘汰
                }
            }
            NSLog("[OnlineGalleryClient] DSH-188 disk cache trimmed: before=%lld freed=%lld", total, freed)
        }
    }

    private func beginCategoriesRequest() -> UInt64 {
        listRequestLock.lock()
        latestCategoriesRequestID &+= 1
        let requestID = latestCategoriesRequestID
        listRequestLock.unlock()
        return requestID
    }

    private func saveCategoriesSnapshotIfLatest(_ data: Data, requestID: UInt64) {
        listRequestLock.lock()
        defer { listRequestLock.unlock() }
        guard latestCategoriesRequestID == requestID else { return }
        OnlineListCache.saveCategories(data)
    }

    private func beginWorksRequest() -> UInt64 {
        listRequestLock.lock()
        latestWorksRequestID &+= 1
        let requestID = latestWorksRequestID
        listRequestLock.unlock()
        return requestID
    }

    private func isLatestWorksRequest(_ requestID: UInt64) -> Bool {
        listRequestLock.lock()
        defer { listRequestLock.unlock() }
        return latestWorksRequestID == requestID
    }

    private func recordAppliedWorksScanRevision(_ revision: Int, requestID: UInt64) {
        listRequestLock.lock()
        defer { listRequestLock.unlock() }
        guard latestWorksRequestID == requestID else { return }
        lastAppliedWorksScanRevision = revision
    }

    private func recordObservedServerScanRevision(_ revision: Int) {
        listRequestLock.lock()
        lastObservedServerScanRevision = revision
        listRequestLock.unlock()
    }

    public func hasServerScanAdvancedSinceLastWorksFetch() -> Bool {
        listRequestLock.lock()
        defer { listRequestLock.unlock() }
        return lastObservedServerScanRevision > 0 &&
            (lastAppliedWorksScanRevision < 0 || lastObservedServerScanRevision > lastAppliedWorksScanRevision)
    }

    private func saveWorksSnapshotIfLatest(_ data: Data, requestID: UInt64) {
        listRequestLock.lock()
        defer { listRequestLock.unlock() }
        guard latestWorksRequestID == requestID else { return }
        OnlineListCache.saveWorks(data)
    }

    /// 回环地址：只有存在 USB / ADB 转发隧道时才可达，纯 Wi-Fi 下必然失败
    public static func isLoopback(_ url: String) -> Bool {
        url.contains("127.0.0.1") || url.contains("localhost")
    }

    /// 把图片 URL 的 scheme+host+port 换成重发现到的电脑地址，保留 path 与 query。
    /// 新地址无效或没换到可用 host 时返回 nil（调用方据此放弃）。
    static func rebaseImageURL(_ url: URL, newBase: String) -> URL? {
        let trimmed = newBase.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty, !isLoopback(trimmed), let base = URL(string: trimmed),
              let newHost = base.host, !newHost.isEmpty else { return nil }
        var comps = URLComponents()
        comps.scheme = base.scheme ?? "http"
        comps.host = newHost
        comps.port = base.port ?? defaultPort
        comps.path = url.path
        comps.query = url.query
        return comps.url
    }

    /// 地址选路优先级：
    /// 1) 用户手填或已自动发现的局域网地址（非回环才认）
    /// 2) 局域网信标地址（电脑主动广播，5 分钟内新鲜）
    /// 3) 最近一次成功连通的地址
    /// 4) 回环兜底（仅 USB 隧道有效）
    /// 修复：旧版把电脑 IP 写死成 192.168.0.106，换网络后 iPhone 永远读不到在线相册。
    private var lastResolvedStrategy: RemoteTransportStrategy?

    public func markLanHealthy() {
        stateLock.lock()
        lastLanHealthyAt = Date().timeIntervalSince1970
        stateLock.unlock()
    }

    public func clearLanHealthy() {
        stateLock.lock()
        lastLanHealthyAt = 0
        stateLock.unlock()
    }

    public func isLanHealthyRecently() -> Bool {
        if isUsingRemoteCatalog { return false }
        stateLock.lock()
        let at = lastLanHealthyAt
        stateLock.unlock()
        return at > 0 && (Date().timeIntervalSince1970 - at) < 180
    }

    private func markLoopbackFailed() {
        stateLock.lock()
        lastLoopbackFailedAt = Date().timeIntervalSince1970
        stateLock.unlock()
    }

    private func isLoopbackInCooldown() -> Bool {
        stateLock.lock()
        let at = lastLoopbackFailedAt
        stateLock.unlock()
        return at > 0 && (Date().timeIntervalSince1970 - at) < 60
    }

    public func resolveBaseUrl() -> String {
        let strategy = RemoteRelayProfile.transportStrategy
        if strategy != lastResolvedStrategy {
            lastResolvedStrategy = strategy
            cachedBaseUrl = nil
        }
        if let cached = cachedBaseUrl?.trimmingCharacters(in: .whitespacesAndNewlines),
           !cached.isEmpty,
           !Self.isLoopback(cached),
           strategy != .usbFirst,
           TransferChannelPreferences.isEnabled(.lan) {
            return cached
        }
        return orderedDirectCandidates().first ?? ""
    }

    private func orderedDirectCandidates() -> [String] {
        let strategy = RemoteRelayProfile.transportStrategy
        let existingCached = cachedBaseUrl
        let lanPrimary = resolveLanBaseUrl()
        let sources: [String?] = [
            existingCached,
            lanPrimary,
            prefs.string(forKey: Self.prefBeaconUrlKey),
            prefs.string(forKey: prefCustomUrlKey),
            prefs.string(forKey: Self.prefLastGoodKey),
            "http://127.0.0.1:\(Self.defaultPort)"
        ]
        var seen = Set<String>()
        let candidates = sources
            .compactMap { $0?.trimmingCharacters(in: .whitespacesAndNewlines) }
            .filter { !$0.isEmpty && seen.insert($0).inserted }
        var channels = TransferChannelPreferences.orderedChannels(strategy: strategy)
        // Auto / LAN-first prefer direct LAN Wi-Fi IP over loopback 127.0.0.1 (no USB tunnel by default on iPhone).
        if strategy != .usbFirst || isLoopbackInCooldown() {
            let lanFirst = channels.filter { $0 == .lan }
            let rest = channels.filter { $0 != .lan }
            channels = lanFirst + rest
        }
        return channels.flatMap { channel -> [String] in
            guard (channel == .lan || channel == .usb), TransferChannelPreferences.isEnabled(channel) else { return [] }
            return candidates.filter { candidate in
                guard let url = URL(string: candidate), url.host != nil else { return false }
                return galleryChannel(for: url) == channel
            }
        }
    }

    private func resolveLanBaseUrl() -> String {
        // 1) 用户在设置里手工填写的地址：优先级最高
        if let manual = prefs.string(forKey: Self.prefManualUrlKey)?.trimmingCharacters(in: .whitespaces),
           !manual.isEmpty, !Self.isLoopback(manual) {
            cachedBaseUrl = manual
            return manual
        }
        // 2) 局域网信标地址（5 分钟内新鲜）
        if let beacon = prefs.string(forKey: Self.prefBeaconUrlKey)?.trimmingCharacters(in: .whitespaces),
           !beacon.isEmpty {
            let at = prefs.double(forKey: Self.prefBeaconAtKey)
            let nowMs = Date().timeIntervalSince1970 * 1000
            if at > 0, nowMs - at <= Self.beaconFreshMs {
                cachedBaseUrl = beacon
                return beacon
            }
        }
        // 3) 自动发现 / 上次成功过的地址
        if let custom = prefs.string(forKey: prefCustomUrlKey)?.trimmingCharacters(in: .whitespaces),
           !custom.isEmpty, !Self.isLoopback(custom) {
            cachedBaseUrl = custom
            return custom
        }
        if let lastGood = prefs.string(forKey: Self.prefLastGoodKey)?.trimmingCharacters(in: .whitespaces),
           !lastGood.isEmpty, !Self.isLoopback(lastGood) {
            cachedBaseUrl = lastGood
            return lastGood
        }
        // 4) 最后兜底：回环（仅 USB 隧道有效，不固化缓存，避免 Wi-Fi 下锁死）
        return "http://127.0.0.1:\(Self.defaultPort)"
    }

    public func shouldTryRemoteFirst() -> Bool {
        let canLan = TransferChannelPreferences.isEnabled(.lan)
        let canUsb = TransferChannelPreferences.isEnabled(.usb)
        if !canLan && !canUsb {
            return RemoteRelayProfile.load() != nil
        }
        stateLock.lock()
        let observed = hasObservedNetworkPath
        stateLock.unlock()
        if !observed {
            return false
        }
        let path = galleryNetwork.currentPath
        if path.usesInterfaceType(.wifi) || path.usesInterfaceType(.wiredEthernet) { return false }
        guard path.status == .satisfied && path.usesInterfaceType(.cellular) else { return false }
        return RemoteRelayProfile.load() != nil
    }

    private func galleryRead(_ url: URL, body: Data? = nil) -> URLRequest {
        var request = URLRequest(url: url)
        let method: String
        if let body = body {
            method = "POST"
            request.httpMethod = "POST"
            request.httpBody = body
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        } else {
            method = "GET"
        }
        applyLanAuthHeaders(to: &request, method: method, body: body)
        return request
    }

    public func applyLanAuthHeaders(to request: inout URLRequest, method: String, body: Data?) {
        guard let url = request.url else { return }
        let path = url.path
        guard path.hasPrefix("/api/online/") || path.hasPrefix("/v2/tasks") else { return }
        let remoteDevice = (RemoteRelayProfile.load()?.certificate["deviceId"] as? String)?
            .trimmingCharacters(in: .whitespacesAndNewlines)
        let device = (remoteDevice?.isEmpty == false ? remoteDevice! : DeviceIdentity.id)
        guard let host = url.host, let components = URLComponents(url: url, resolvingAgainstBaseURL: false),
              host.range(of: #"^(127\.0\.0\.1|localhost|10\.[0-9.]+|192\.168\.[0-9.]+|172\.(1[6-9]|2[0-9]|3[01])\.[0-9.]+)$"#,
                         options: .regularExpression) != nil,
              !device.isEmpty else { return }
        let time = Int64(Date().timeIntervalSince1970 * 1000)
        let nonce = UUID().uuidString
        let target = components.percentEncodedPath + (components.percentEncodedQuery.map { "?" + $0 } ?? "")
        let targetHash = Self.galleryProofHash(Data(target.utf8))
        var proof: [String: Any] = ["method": method, "targetHash": targetHash,
                                    "deviceId": device, "time": time, "nonce": nonce]
        if let body = body {
            proof["bodyHash"] = Self.galleryProofHash(body)
        }
        guard let signature = try? RemoteIdentity.sign(proof) else { return }
        request.setValue(device, forHTTPHeaderField: "X-Album-Device")
        request.setValue(String(time), forHTTPHeaderField: "X-Album-Time")
        request.setValue(nonce, forHTTPHeaderField: "X-Album-Nonce")
        request.setValue(signature, forHTTPHeaderField: "X-Album-Signature")
    }

    private static func galleryProofHash(_ data: Data) -> String {
        var digest = SHA256.State()
        digest.update(data)
        return digest.finalize().map { String(format: "%02x", $0) }.joined()
    }

    private func filterRemoteWorks(_ works: [OnlineWorkEntry], category: String?, query: String?) -> [OnlineWorkEntry] {
        let cat = category?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        let q = query?.trimmingCharacters(in: .whitespacesAndNewlines).lowercased() ?? ""
        if cat.isEmpty && q.isEmpty { return works }
        return works.filter { w in
            if !cat.isEmpty && w.destination != cat { return false }
            if !q.isEmpty {
                let hay = "\(w.title) \(w.copyText) \(w.destination)".lowercased()
                if !hay.contains(q) { return false }
            }
            return true
        }
    }

    /// 自动发现命中的地址（允许被更新的信标覆盖）
    public func setCustomBaseUrl(_ urlString: String) {
        let trimmed = urlString.trimmingCharacters(in: .whitespaces)
        prefs.set(trimmed, forKey: prefCustomUrlKey)
        cachedBaseUrl = trimmed.isEmpty ? nil : trimmed
    }

    public var pairedHostId: String {
        (prefs.string(forKey: Self.prefPairedHostIdKey) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
    }

    public var pairedHostName: String {
        (prefs.string(forKey: Self.prefPairedHostNameKey) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
    }

    public func setPairedHost(_ hostId: String, name: String? = nil) {
        let trimmedId = hostId.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmedId.isEmpty else { return }
        prefs.set(trimmedId, forKey: Self.prefPairedHostIdKey)
        if let name = name {
            prefs.set(name.trimmingCharacters(in: .whitespacesAndNewlines), forKey: Self.prefPairedHostNameKey)
        }
    }

    public func clearPairedHost() {
        prefs.removeObject(forKey: Self.prefPairedHostIdKey)
        prefs.removeObject(forKey: Self.prefPairedHostNameKey)
    }

    /// WA-20261203-06：同网多主机防串连校验。
    /// 已绑定 hostId 且来包带不同 hostId 时拒绝切换；未绑定或老服务端缺 hostId 时保持兼容放行。
    public static func shouldAcceptBeaconHost(pairedHostId: String, incomingHostId: String?) -> Bool {
        let paired = pairedHostId.trimmingCharacters(in: .whitespacesAndNewlines)
        let incoming = (incomingHostId ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        if !paired.isEmpty && !incoming.isEmpty {
            return paired == incoming
        }
        return true
    }

    public struct SavedPcHost: Codable, Equatable {
        public let hostId: String
        public let hostName: String
        public let url: String
        public let lastSeenMs: Double

        public init(hostId: String, hostName: String, url: String, lastSeenMs: Double) {
            self.hostId = hostId.trimmingCharacters(in: .whitespacesAndNewlines)
            self.hostName = hostName.trimmingCharacters(in: .whitespacesAndNewlines)
            self.url = url.trimmingCharacters(in: .whitespacesAndNewlines)
            self.lastSeenMs = lastSeenMs
        }

        public func isOnline(at nowMs: Double = Date().timeIntervalSince1970 * 1000) -> Bool {
            lastSeenMs > 0 && (nowMs - lastSeenMs) <= 60_000
        }
    }

    public static func mergeHostLists(saved: [SavedPcHost], discovered: [SavedPcHost],
                                      nowMs: Double = Date().timeIntervalSince1970 * 1000) -> [SavedPcHost] {
        var map: [String: SavedPcHost] = [:]
        var order: [String] = []
        for item in saved where !item.url.isEmpty {
            let key = item.hostId.isEmpty ? item.url : item.hostId
            if map[key] == nil { order.append(key) }
            map[key] = item
        }
        for inc in discovered where !inc.url.isEmpty {
            var key = inc.hostId.isEmpty ? inc.url : inc.hostId
            var prev = map[key]
            if prev == nil && !inc.hostId.isEmpty {
                if let urlKey = order.first(where: { map[$0]?.hostId.isEmpty == true && map[$0]?.url == inc.url }) {
                    prev = map.removeValue(forKey: urlKey)
                    order.removeAll { $0 == urlKey }
                }
            }
            let seen = max(prev?.lastSeenMs ?? 0, inc.lastSeenMs)
            let name = !inc.hostName.isEmpty ? inc.hostName : (prev?.hostName ?? "")
            let hid = !inc.hostId.isEmpty ? inc.hostId : (prev?.hostId ?? "")
            key = hid.isEmpty ? inc.url : hid
            if map[key] == nil { order.append(key) }
            map[key] = SavedPcHost(hostId: hid, hostName: name, url: inc.url, lastSeenMs: seen)
        }
        return order.compactMap { map[$0] }.sorted { a, b in
            let aOn = a.isOnline(at: nowMs)
            let bOn = b.isOnline(at: nowMs)
            if aOn != bOn { return aOn }
            return a.lastSeenMs > b.lastSeenMs
        }
    }

    private func loadSavedHosts() -> [SavedPcHost] {
        guard let raw = prefs.string(forKey: Self.prefSavedHostsKey),
              let data = raw.data(using: .utf8),
              let decoded = try? JSONDecoder().decode([SavedPcHost].self, from: data) else {
            return []
        }
        return decoded
    }

    private func persistSavedHosts(_ hosts: [SavedPcHost]) {
        guard let data = try? JSONEncoder().encode(hosts),
              let str = String(data: data, encoding: .utf8) else { return }
        prefs.set(str, forKey: Self.prefSavedHostsKey)
    }

    public func upsertSavedHost(hostId: String, hostName: String, url: String,
                                nowMs: Double = Date().timeIntervalSince1970 * 1000) {
        let cleanUrl = url.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !cleanUrl.isEmpty, !Self.isLoopback(cleanUrl) else { return }
        stateLock.lock()
        let entry = SavedPcHost(hostId: hostId, hostName: hostName, url: cleanUrl, lastSeenMs: nowMs)
        var merged = Self.mergeHostLists(saved: loadSavedHosts(), discovered: [entry], nowMs: nowMs)
        if merged.count > 16 { merged = Array(merged.prefix(16)) }
        persistSavedHosts(merged)
        stateLock.unlock()
    }

    public func recordDiscoveredHost(_ payload: LanDiscovery.BeaconPayload) {
        recordDiscoveredHost(hostId: payload.hostId, hostName: payload.hostName, url: payload.url)
    }

    public func recordDiscoveredHost(hostId: String, hostName: String, url: String) {
        let cleanUrl = Self.normalizeServerUrlInput(url)
        guard !cleanUrl.isEmpty, !Self.isLoopback(cleanUrl) else { return }
        let nowMs = Date().timeIntervalSince1970 * 1000
        let entry = SavedPcHost(hostId: hostId, hostName: hostName, url: cleanUrl, lastSeenMs: nowMs)
        let key = hostId.isEmpty ? cleanUrl : hostId
        stateLock.lock()
        discoveredHosts[key] = entry
        let saved = loadSavedHosts()
        if saved.contains(where: { (!entry.hostId.isEmpty && $0.hostId == entry.hostId) || $0.url == cleanUrl }) {
            let merged = Self.mergeHostLists(saved: saved, discovered: [entry], nowMs: nowMs)
            persistSavedHosts(merged)
        }
        stateLock.unlock()
    }

    public func knownHosts(nowMs: Double = Date().timeIntervalSince1970 * 1000) -> [SavedPcHost] {
        stateLock.lock()
        let saved = loadSavedHosts()
        let disc = Array(discoveredHosts.values)
        stateLock.unlock()
        return Self.mergeHostLists(saved: saved, discovered: disc, nowMs: nowMs)
    }

    public func removeSavedHost(_ hostIdOrUrl: String) {
        let target = hostIdOrUrl.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !target.isEmpty else { return }
        stateLock.lock()
        let kept = loadSavedHosts().filter { $0.hostId != target && $0.url != target }
        persistSavedHosts(kept)
        for (k, v) in discoveredHosts where k == target || v.hostId == target || v.url == target {
            discoveredHosts.removeValue(forKey: k)
        }
        stateLock.unlock()
        if target == pairedHostId || target == resolveBaseUrl() {
            unlockPairedHost()
        }
    }

    public func switchToHost(_ host: SavedPcHost) {
        let cleanUrl = host.url.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !cleanUrl.isEmpty else { return }
        let nowMs = Date().timeIntervalSince1970 * 1000
        prefs.removeObject(forKey: Self.prefManualUrlKey)
        prefs.set(cleanUrl, forKey: prefCustomUrlKey)
        prefs.set(cleanUrl, forKey: Self.prefLastGoodKey)
        prefs.set(cleanUrl, forKey: Self.prefBeaconUrlKey)
        prefs.set(nowMs, forKey: Self.prefBeaconAtKey)
        if !host.hostId.isEmpty {
            setPairedHost(host.hostId, name: host.hostName)
        } else {
            clearPairedHost()
        }
        cachedBaseUrl = cleanUrl
        isUsingRemoteCatalog = false
        listRequestLock.lock()
        lastAppliedWorksScanRevision = -1
        lastObservedServerScanRevision = -1
        listRequestLock.unlock()
        OnlineListCache.clear()
        upsertSavedHost(hostId: host.hostId, hostName: host.hostName, url: cleanUrl, nowMs: nowMs)
        markLanHealthy()
    }

    public func unlockPairedHost() {
        clearPairedHost()
        prefs.removeObject(forKey: Self.prefManualUrlKey)
        prefs.removeObject(forKey: Self.prefBeaconUrlKey)
        prefs.removeObject(forKey: Self.prefBeaconAtKey)
        prefs.removeObject(forKey: prefCustomUrlKey)
        prefs.removeObject(forKey: Self.prefLastGoodKey)
        cachedBaseUrl = nil
        isUsingRemoteCatalog = false
        listRequestLock.lock()
        lastAppliedWorksScanRevision = -1
        lastObservedServerScanRevision = -1
        listRequestLock.unlock()
        OnlineListCache.clear()
    }

    /// 局域网主动发现（UDP 信标 / /api/online/status 验真 / 候选回退命中）的电脑地址：
    /// 同步写入 custom / lastGood / beacon，并在已失效时清掉过期的手填地址，避免换网段后旧 IP 永久卡死。
    public func applyDiscoveredBaseUrl(_ urlString: String, hostId: String? = nil, hostName: String? = nil) {
        let trimmed = Self.normalizeServerUrlInput(urlString)
        guard !trimmed.isEmpty, !Self.isLoopback(trimmed) else { return }
        let cleanHostId = (hostId ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        let cleanHostName = (hostName ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        if let manual = prefs.string(forKey: Self.prefManualUrlKey).map({ Self.normalizeServerUrlInput($0) }),
           !manual.isEmpty, !Self.isLoopback(manual), manual != trimmed {
            // 保留手选地址（防另一台 PC 的广播把手动切换抢回去），仅登记发现记录
            if !cleanHostId.isEmpty || !cleanHostName.isEmpty {
                recordDiscoveredHost(hostId: cleanHostId, hostName: cleanHostName, url: trimmed)
            }
            return
        }
        let currentPaired = pairedHostId
        guard Self.shouldAcceptBeaconHost(pairedHostId: currentPaired, incomingHostId: hostId) else { return }
        if currentPaired.isEmpty, !cleanHostId.isEmpty {
            setPairedHost(cleanHostId, name: cleanHostName)
        } else if !currentPaired.isEmpty && currentPaired == cleanHostId && !cleanHostName.isEmpty && cleanHostName != pairedHostName {
            setPairedHost(currentPaired, name: cleanHostName)
        }
        if !cleanHostId.isEmpty || !cleanHostName.isEmpty {
            upsertSavedHost(hostId: cleanHostId, hostName: cleanHostName, url: trimmed)
        }
        prefs.set(trimmed, forKey: prefCustomUrlKey)
        prefs.set(trimmed, forKey: Self.prefLastGoodKey)
        prefs.set(trimmed, forKey: Self.prefBeaconUrlKey)
        prefs.set(Date().timeIntervalSince1970 * 1000, forKey: Self.prefBeaconAtKey)
        cachedBaseUrl = trimmed
        markLanHealthy()
    }

    /// 用户在设置里手工指定的地址：视为明确意图，不被自动发现覆盖；传空则恢复自动发现。
    public func setManualBaseUrl(_ urlString: String) {
        let trimmed = Self.normalizeServerUrlInput(urlString)
        let prevManual = (prefs.string(forKey: Self.prefManualUrlKey) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        if trimmed != prevManual {
            clearPairedHost()
            OnlineListCache.clear()
        }
        if trimmed.isEmpty {
            prefs.removeObject(forKey: Self.prefManualUrlKey)
            prefs.removeObject(forKey: prefCustomUrlKey)
            cachedBaseUrl = nil
            return
        }
        prefs.set(trimmed, forKey: Self.prefManualUrlKey)
        prefs.set(trimmed, forKey: prefCustomUrlKey)
        cachedBaseUrl = trimmed
    }

    public func clearManualBaseUrl() {
        prefs.removeObject(forKey: Self.prefManualUrlKey)
        prefs.removeObject(forKey: prefCustomUrlKey)
        clearPairedHost()
        cachedBaseUrl = nil
    }

    public static func normalizeServerUrlInput(_ raw: String) -> String {
        var s = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !s.isEmpty else { return "" }
        if !s.contains("://") {
            s = "http://\(s)"
        }
        guard var comps = URLComponents(string: s),
              let host = comps.host?.trimmingCharacters(in: .whitespacesAndNewlines),
              !host.isEmpty else {
            return ""
        }
        comps.scheme = (comps.scheme?.lowercased() == "https") ? "https" : "http"
        comps.host = host
        if comps.port == nil {
            comps.port = defaultPort
        }
        comps.path = ""
        comps.query = nil
        comps.fragment = nil
        return comps.url?.absoluteString.trimmingCharacters(in: CharacterSet(charactersIn: "/")) ?? ""
    }

    private func ingestStatusHostMetadata(baseUrl: String, json: [String: Any]) {
        let cleanUrl = Self.normalizeServerUrlInput(baseUrl)
        let incomingHostId = (json["hostId"] as? String)?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        let incomingHostName = (json["hostName"] as? String)?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        guard !incomingHostId.isEmpty else { return }
        recordDiscoveredHost(hostId: incomingHostId, hostName: incomingHostName, url: cleanUrl)
        let manual = Self.normalizeServerUrlInput(prefs.string(forKey: Self.prefManualUrlKey) ?? "")
        let curPaired = pairedHostId
        let manualMatchesTarget = !manual.isEmpty && manual == cleanUrl
        if curPaired.isEmpty || manualMatchesTarget {
            if incomingHostId != curPaired || incomingHostName != pairedHostName {
                setPairedHost(incomingHostId, name: incomingHostName)
            }
            upsertSavedHost(hostId: incomingHostId, hostName: incomingHostName, url: cleanUrl)
        } else if curPaired == incomingHostId {
            if !incomingHostName.isEmpty && incomingHostName != pairedHostName {
                setPairedHost(curPaired, name: incomingHostName)
            }
            upsertSavedHost(hostId: incomingHostId, hostName: incomingHostName, url: cleanUrl)
        }
    }

    public func probeSpecificBaseUrl(_ rawUrl: String, completion: @escaping (Bool, String) -> Void) {
        let normalized = Self.normalizeServerUrlInput(rawUrl)
        guard !normalized.isEmpty, let url = URL(string: "\(normalized)/api/online/status") else {
            DispatchQueue.main.async { completion(false, "地址格式无效，请输入如 192.168.1.2:45835") }
            return
        }
        var request = galleryRead(url)
        request.timeoutInterval = 3.5
        request.cachePolicy = .reloadIgnoringLocalCacheData
        let startedAt = Date()
        session.dataTask(with: galleryTimedRequest(request)) { [weak self] data, response, err in
            let ms = Int(Date().timeIntervalSince(startedAt) * 1000)
            guard let http = response as? HTTPURLResponse, http.statusCode == 200,
                  let data = data,
                  let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                  (json["server"] as? String) == "DeviceShareHub-OnlineGallery" else {
                let reason = err?.localizedDescription ?? "未检测到工作相册电脑服务（端口 \(url.port ?? Self.defaultPort)）"
                DispatchQueue.main.async { completion(false, reason) }
                return
            }
            self?.ingestStatusHostMetadata(baseUrl: normalized, json: json)
            self?.cachedBaseUrl = normalized
            self?.markBaseUrlGood(normalized)
            let works = (json["totalWorks"] as? Int) ?? 0
            DispatchQueue.main.async { completion(true, "已连通（\(ms)ms · 共 \(works) 套作品）") }
        }.resumeGalleryDirect()
    }

    /// 任意一次请求成功后调用：记住「最近可用地址」，下次直接复用
    public func markBaseUrlGood(_ urlString: String) {
        let trimmed = urlString.trimmingCharacters(in: .whitespaces)
        guard !trimmed.isEmpty else { return }
        if !Self.isLoopback(trimmed) {
            markLanHealthy()
        }
        prefs.set(trimmed, forKey: Self.prefLastGoodKey)
        // 顺手把本机登记到 PC 端白名单：首次连接 → 直接放行 + 记 last_seen；
        // 后续每次成功 ping 都续期一次。Server 端幂等，无任何阻拦（满足"下载即用"铁律）。
        ensureDeviceRegistered(baseUrl: trimmed)
    }

    /// 向 PC 端登记本机（device_id + device_name）→ 直接进入白名单。
    /// 用 DeviceIdentity.id 作为稳定 device_id（同一次安装永远一致）。
    /// Server 端行为：新设备直接白名单 + 返回 ok；已知设备只更新 last_seen，无任何 UI/弹框。
    public func ensureDeviceRegistered(baseUrl: String) {
        let deviceId = DeviceIdentity.id
        let deviceName = DeviceIdentity.name
        // 1) 向 managed 服务静默注册公钥（不带 requestId，不触发弹窗或计数）
        if let enrollUrl = URL(string: "\(baseUrl)/api/online/remote-enroll"),
           let keys = try? RemoteIdentity.publicKeys(),
           let signingKey = keys["signingPublicKey"],
           let agreementKey = keys["agreementPublicKey"] {
            var enrollReq = URLRequest(url: enrollUrl)
            enrollReq.httpMethod = "POST"
            enrollReq.setValue("application/json", forHTTPHeaderField: "Content-Type")
            enrollReq.timeoutInterval = 5
            let enrollBody: [String: Any] = [
                "deviceId": deviceId,
                "deviceName": deviceName,
                "signingPublicKey": signingKey,
                "agreementPublicKey": agreementKey
            ]
            if let data = try? JSONSerialization.data(withJSONObject: enrollBody) {
                enrollReq.httpBody = data
                session.dataTask(with: galleryTimedRequest(enrollReq)) { _, _, _ in }.resumeGalleryDirect()
            }
        }
        // 2) 兼容旧版白名单登记
        guard let url = URL(string: "\(baseUrl)/api/online/device-register") else { return }
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.timeoutInterval = 5
        let body: [String: Any] = ["device_id": deviceId, "device_name": deviceName]
        do {
            request.httpBody = try JSONSerialization.data(withJSONObject: body)
        } catch {
            return
        }
        session.dataTask(with: galleryTimedRequest(request)) { _, response, _ in
            // 静默：白名单是辅助能力，断网/PC 未启动/超时都忽略，不影响主流程。
            if let http = response as? HTTPURLResponse, (200...299).contains(http.statusCode) {
                NSLog("[DeviceRegister] OK (%@)", deviceId.prefix(8).description)
            }
        }.resumeGalleryDirect()
    }

    /// 信标命中：更新缓存与"最近可用"，供界面立即刷新
    public func applyBeaconUrl(_ urlString: String) {
        let trimmed = urlString.trimmingCharacters(in: .whitespaces)
        guard !trimmed.isEmpty else { return }
        cachedBaseUrl = trimmed
        prefs.set(trimmed, forKey: Self.prefLastGoodKey)
        if !Self.isLoopback(trimmed) {
            markLanHealthy()
        }
    }

    /// 当前地址已失效，强制下次重新选路
    public func invalidateBaseUrl() {
        cachedBaseUrl = nil
    }

    /// 自检并自动切换：依次尝试「当前地址 → 信标地址 → 最近可用 → 回环」，
    /// 全部失败时清掉失效的手填局域网地址，避免陈旧 IP 永久卡死。
    public func checkConnection(completion: @escaping (Bool) -> Void) {
        tryCandidates(orderedDirectCandidates(), index: 0) { [weak self] ok in
            guard let self = self else { return }
            if !ok {
                let manual = self.prefs.string(forKey: Self.prefManualUrlKey)?
                    .trimmingCharacters(in: .whitespaces) ?? ""
                if let custom = self.prefs.string(forKey: self.prefCustomUrlKey)?
                    .trimmingCharacters(in: .whitespaces),
                   !custom.isEmpty, !Self.isLoopback(custom), custom != manual {
                    // 清掉失效的「自动发现」地址；用户手填的地址保留（尊重明确意图）
                    self.prefs.set("", forKey: self.prefCustomUrlKey)
                }
                self.cachedBaseUrl = nil
            }
            DispatchQueue.main.async { completion(ok) }
        }
    }

    private func tryCandidates(_ list: [String], index: Int, completion: @escaping (Bool) -> Void) {
        guard index < list.count else {
            completion(false)
            return
        }
        let baseUrl = list[index]
        guard let url = URL(string: "\(baseUrl)/api/online/status") else {
            tryCandidates(list, index: index + 1, completion: completion)
            return
        }
        var request = galleryRead(url)
        request.timeoutInterval = 3
        session.dataTask(with: galleryTimedRequest(request)) { [weak self] data, response, _ in
            let ok = (response as? HTTPURLResponse)?.statusCode == 200
            if ok {
                if let data = data,
                   let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] {
                    self?.ingestStatusHostMetadata(baseUrl: baseUrl, json: json)
                }
                self?.cachedBaseUrl = baseUrl
                self?.markBaseUrlGood(baseUrl)
                completion(true)
            } else {
                self?.tryCandidates(list, index: index + 1, completion: completion)
            }
        }.resumeGalleryDirect()
    }

    /// 跨端视图模式实时联动回调（当电脑端或其他手机切换图标/列表/对比视图时触发）
    public var onRemoteViewStateChanged: ((OnlineViewState) -> Void)?
    private var lastKnownViewStateUpdatedAt: Double = 0

    private func consumeRemoteViewState(_ dict: [String: Any]?) {
        guard let vs = dict,
              let vm = vs["viewMode"] as? String, !vm.isEmpty else { return }
        let updatedAt = (vs["updatedAt"] as? Double) ?? Double((vs["updatedAt"] as? Int) ?? 0)
        let updatedBy = (vs["updatedBy"] as? String) ?? ""
        if updatedAt > lastKnownViewStateUpdatedAt {
            lastKnownViewStateUpdatedAt = updatedAt
            let state = OnlineViewState(viewMode: vm, updatedAt: updatedAt, updatedBy: updatedBy)
            DispatchQueue.main.async { [weak self] in
                self?.onRemoteViewStateChanged?(state)
            }
        }
    }

    public func fetchViewState(completion: ((OnlineViewState?) -> Void)? = nil) {
        let baseUrl = resolveBaseUrl()
        guard let url = URL(string: "\(baseUrl)/api/online/view-state") else {
            completion?(nil)
            return
        }
        var request = galleryRead(url)
        request.timeoutInterval = 3
        session.dataTask(with: galleryTimedRequest(request)) { [weak self] data, _, _ in
            guard let data = data,
                  let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                  let vm = json["viewMode"] as? String else {
                DispatchQueue.main.async { completion?(nil) }
                return
            }
            let updatedAt = (json["updatedAt"] as? Double) ?? Double((json["updatedAt"] as? Int) ?? 0)
            let updatedBy = (json["updatedBy"] as? String) ?? ""
            let state = OnlineViewState(viewMode: vm, updatedAt: updatedAt, updatedBy: updatedBy)
            self?.consumeRemoteViewState(json)
            DispatchQueue.main.async { completion?(state) }
        }.resumeGalleryDirect()
    }

    public func pushViewState(viewMode: String, completion: ((OnlineViewState?) -> Void)? = nil) {
        let baseUrl = resolveBaseUrl()
        guard let url = URL(string: "\(baseUrl)/api/online/view-state") else {
            completion?(nil)
            return
        }
        // 先预推进本地时间戳，防止本机上报的状态在下一拍心跳里回弹
        let nowMs = Date().timeIntervalSince1970 * 1000
        if nowMs > lastKnownViewStateUpdatedAt {
            lastKnownViewStateUpdatedAt = nowMs
        }
        let payload: [String: Any] = [
            "viewMode": viewMode,
            "device": UIDevice.current.name
        ]
        guard let bodyData = try? JSONSerialization.data(withJSONObject: payload) else {
            completion?(nil)
            return
        }
        var request = galleryRead(url, body: bodyData)
        request.timeoutInterval = 3
        session.dataTask(with: galleryTimedRequest(request)) { [weak self] data, _, _ in
            guard let data = data,
                  let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                  let vm = json["viewMode"] as? String else {
                DispatchQueue.main.async { completion?(nil) }
                return
            }
            let updatedAt = (json["updatedAt"] as? Double) ?? Double((json["updatedAt"] as? Int) ?? 0)
            let updatedBy = (json["updatedBy"] as? String) ?? ""
            if let self = self, updatedAt > self.lastKnownViewStateUpdatedAt {
                self.lastKnownViewStateUpdatedAt = updatedAt
            }
            let state = OnlineViewState(viewMode: vm, updatedAt: updatedAt, updatedBy: updatedBy)
            DispatchQueue.main.async { completion?(state) }
        }.resumeGalleryDirect()
    }

    /// DSH-111：轻量探测「电脑端的作品有没有变」——只请求 `/api/online/status`，
    /// 用 `totalWorks` + `watchdog.lastChangeAt` 拼成一个指纹串。
    ///
    /// 为什么需要它：在线相册如果每隔几十秒直接调 loadOnlineData()，列表会整份重建，
    /// 用户正在滑动或搜索时会被拽回顶部。有了指纹就能先问一句「变了吗」，
    /// 没变就完全不动 UI —— 自动刷新对用户零打扰（与安卓端同口径）。
    ///
    /// 用 lastChangeAt 而不是只看 totalWorks：加了 1 套又删了 1 套时总数不变，
    /// 但 lastChangeAt 会变，能抓到这种「内容变了」的情况。
    ///
    /// - Returns: 形如 "472|1790293067.11" 的指纹；watchdog 缺失时形如 "472|"（调用方会保守刷新）
    public func fetchServerFingerprint(completion: @escaping (Result<String, Error>) -> Void) {
        let baseUrl = resolveBaseUrl()
        guard let url = URL(string: "\(baseUrl)/api/online/status") else {
            completion(.failure(NSError(domain: "OnlineGallery", code: -1,
                                        userInfo: [NSLocalizedDescriptionKey: "无效的服务器地址"])))
            return
        }
        var request = URLRequest(url: url)
        request.timeoutInterval = 2.5
        session.dataTask(with: galleryTimedRequest(request)) { [weak self] data, _, error in
            if let error = error {
                DispatchQueue.main.async { completion(.failure(error)) }
                return
            }
            guard let data = data,
                  let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
                DispatchQueue.main.async {
                    completion(.failure(NSError(domain: "OnlineGallery", code: -2,
                                                userInfo: [NSLocalizedDescriptionKey: "返回数据为空"])))
                }
                return
            }
            self?.ingestStatusHostMetadata(baseUrl: baseUrl, json: json)
            if let vs = json["viewState"] as? [String: Any] {
                self?.consumeRemoteViewState(vs)
            }
            let total = json["totalWorks"] as? Int ?? -1
            // watchdog 缺字段时留空，调用方见空串会保守地照常刷新（宁可多刷，不可漏刷）
            var changeAt = ""
            if let wd = json["watchdog"] as? [String: Any],
               let ts = wd["lastChangeAt"] as? Double {
                changeAt = String(ts)
            }
            let scan = json["scan"] as? [String: Any]
            let scanRevisionValue = scan?["revision"] as? Int ?? -1
            let scanRevision = scanRevisionValue >= 0 ? String(scanRevisionValue) : ""
            self?.recordObservedServerScanRevision(scanRevisionValue)
            DispatchQueue.main.async { completion(.success("\(total)|\(changeAt)|\(scanRevision)")) }
        }.resumeGalleryDirect()
    }

    private static func remoteCatalogThumbKey(workId: String, fileName: String) -> String {
        var state = SHA256.State()
        state.update(Data("\(workId)/\(fileName)".utf8))
        let hex = state.finalize().map { String(format: "%02x", $0) }.joined()
        return "th_" + String(hex.prefix(20))
    }

    private func fetchRemoteCatalogWorks() throws -> [OnlineWorkEntry] {
        let session = try RemoteRelayClient.ensureSession()
        let manifest = try RemoteRelayClient.fetchCatalogManifest(session)
        let rawWorks = (manifest["works"] as? [[String: Any]]) ?? []
        var entries: [OnlineWorkEntry] = []
        var catCounts: [String: Int] = [:]
        for w in rawWorks {
            guard let id = w["id"] as? String, !id.isEmpty else { continue }
            let cat = (w["category"] as? String) ?? "其他"
            var norm = w
            if norm["title"] == nil, let name = w["name"] as? String { norm["title"] = name }
            if norm["destination"] == nil { norm["destination"] = cat }
            norm["stage"] = "已发送0次（云端浏览）"
            if let entry = OnlineWorkEntry.from(dict: norm) {
                entries.append(entry)
                catCounts[cat, default: 0] += 1
            }
        }
        let cats = catCounts.map { OnlineCategoryItem(name: $0.key, count: $0.value) }
        lastRemoteCategoriesResult = OnlineCategoriesResult(categories: cats, stages: [], total: entries.count)
        return entries
    }

    private static func downloadRelayThumbnail(_ session: RemoteRelayClient.Session, workId: String,
                                               fileName: String, diskURL: URL) -> Data? {
        let key = remoteCatalogThumbKey(workId: workId, fileName: fileName)
        do {
            return try RemoteRelayClient.downloadCatalogThumb(session, thumbKey: key)
        } catch RemoteRelayError.catalogThumbnailMissing where fileName.hasPrefix("__src__:") {
            let temporary = diskURL.deletingLastPathComponent().appendingPathComponent(UUID().uuidString)
            defer { try? FileManager.default.removeItem(at: temporary) }
            guard (try? RemoteRelayClient.pullCatalogOriginal(session, workId: workId,
                    fileName: "__preview__:" + fileName, destination: temporary)) != nil,
                  let size = (try? temporary.resourceValues(forKeys: [.fileSizeKey]))?.fileSize,
                  size > 0, size <= 768 * 1024 else { return nil }
            return try? Data(contentsOf: temporary)
        } catch {
            return nil
        }
    }

    private static func queryParam(_ name: String, from url: URL) -> String? {
        guard let items = URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems else { return nil }
        return items.first(where: { $0.name == name })?.value
    }

    public func fetchFilterOptions(completion: @escaping (Result<OnlineFilterOptionsResult, Error>) -> Void) {
        let candidates = orderedDirectCandidates()
        guard !candidates.isEmpty else {
            completion(.failure(NSError(domain: "OnlineGallery", code: -1, userInfo: [NSLocalizedDescriptionKey: "无效的服务器地址"])))
            return
        }
        performFetchFilterOptionsLanTask(candidates: candidates, candidateIndex: 0, lastError: nil, completion: completion)
    }

    private func performFetchFilterOptionsLanTask(
        candidates: [String],
        candidateIndex: Int,
        lastError: Error? = nil,
        completion: @escaping (Result<OnlineFilterOptionsResult, Error>) -> Void
    ) {
        guard candidateIndex < candidates.count else {
            let err = lastError ?? NSError(domain: "OnlineGallery", code: -1, userInfo: [NSLocalizedDescriptionKey: "无法获取筛选维度"])
            DispatchQueue.main.async { completion(.failure(err)) }
            return
        }
        let baseUrl = candidates[candidateIndex]
        guard let url = URL(string: "\(baseUrl)/api/online/filter-options") else {
            performFetchFilterOptionsLanTask(candidates: candidates, candidateIndex: candidateIndex + 1, lastError: lastError, completion: completion)
            return
        }
        var request = galleryRead(url)
        request.timeoutInterval = 8.0
        session.dataTask(with: galleryTimedRequest(request)) { [weak self] data, response, error in
            guard let self = self else { return }
            let statusCode = (response as? HTTPURLResponse)?.statusCode
            let httpOK = statusCode.map { (200..<300).contains($0) } ?? false
            if statusCode == 403 {
                let err = Self.parse403Error(data: data)
                DispatchQueue.main.async { completion(.failure(err)) }
                return
            }
            if let error = error ?? (httpOK ? nil : URLError(.badServerResponse)) {
                if Self.isLoopback(baseUrl) {
                    self.markLoopbackFailed()
                }
                if candidateIndex + 1 < candidates.count {
                    self.performFetchFilterOptionsLanTask(candidates: candidates, candidateIndex: candidateIndex + 1, lastError: error, completion: completion)
                    return
                }
                DispatchQueue.main.async { completion(.failure(error)) }
                return
            }
            guard let data = data,
                  let decoded = try? JSONDecoder().decode(OnlineFilterOptionsResult.self, from: data) else {
                let decodeErr = NSError(domain: "OnlineGallery", code: -2, userInfo: [NSLocalizedDescriptionKey: "筛选维度解析失败"])
                if candidateIndex + 1 < candidates.count {
                    self.performFetchFilterOptionsLanTask(candidates: candidates, candidateIndex: candidateIndex + 1, lastError: decodeErr, completion: completion)
                    return
                }
                DispatchQueue.main.async { completion(.failure(decodeErr)) }
                return
            }
            OnlineListCache.saveFilterOptions(data)
            DispatchQueue.main.async { completion(.success(decoded)) }
        }.resume()
    }

    public func fetchCategories(refresh: Bool = false, completion: @escaping (Result<OnlineCategoriesResult, Error>) -> Void) {
        let requestID = beginCategoriesRequest()
        let candidates = orderedDirectCandidates()
        guard !candidates.isEmpty else {
            completion(.failure(NSError(domain: "OnlineGallery", code: -1, userInfo: [NSLocalizedDescriptionKey: "无效的服务器地址"])))
            return
        }
        if shouldTryRemoteFirst() {
            DispatchQueue.global(qos: .userInitiated).async { [weak self] in
                if let self = self, (try? self.fetchRemoteCatalogWorks()) != nil,
                   let cached = self.lastRemoteCategoriesResult {
                    self.isUsingRemoteCatalog = true
                    DispatchQueue.main.async { completion(.success(cached)) }
                    return
                }
                self?.performFetchCategoriesLanTask(candidates: candidates, candidateIndex: 0, refresh: refresh, requestID: requestID, completion: completion)
            }
            return
        }
        performFetchCategoriesLanTask(candidates: candidates, candidateIndex: 0, refresh: refresh, requestID: requestID, completion: completion)
    }

    private func performFetchCategoriesLanTask(
        candidates: [String],
        candidateIndex: Int,
        refresh: Bool,
        requestID: UInt64,
        lastError: Error? = nil,
        completion: @escaping (Result<OnlineCategoriesResult, Error>) -> Void
    ) {
        guard candidateIndex < candidates.count else {
            if let cached = lastRemoteCategoriesResult {
                DispatchQueue.main.async { completion(.success(cached)) }
                return
            }
            let err = lastError ?? NSError(domain: "OnlineGallery", code: -1, userInfo: [NSLocalizedDescriptionKey: "无法连接电脑在线相册"])
            DispatchQueue.main.async { completion(.failure(err)) }
            return
        }
        let baseUrl = candidates[candidateIndex]
        let path = refresh ? "\(baseUrl)/api/online/categories?refresh=1" : "\(baseUrl)/api/online/categories"
        guard let url = URL(string: path) else {
            performFetchCategoriesLanTask(candidates: candidates, candidateIndex: candidateIndex + 1, refresh: refresh, requestID: requestID, lastError: lastError, completion: completion)
            return
        }
        var request = galleryRead(url)
        request.timeoutInterval = 8
        session.dataTask(with: galleryTimedRequest(request)) { [weak self] data, response, error in
            guard let self = self else { return }
            let statusCode = (response as? HTTPURLResponse)?.statusCode
            let httpOK = statusCode.map { (200..<300).contains($0) } ?? false
            if statusCode == 403 {
                let err = Self.parse403Error(data: data)
                DispatchQueue.main.async { completion(.failure(err)) }
                return
            }
            if let error = error ?? (httpOK ? nil : URLError(.badServerResponse)) {
                if Self.isLoopback(baseUrl) {
                    self.markLoopbackFailed()
                }
                if candidateIndex + 1 < candidates.count {
                    self.performFetchCategoriesLanTask(candidates: candidates, candidateIndex: candidateIndex + 1, refresh: refresh, requestID: requestID, lastError: error, completion: completion)
                    return
                }
                if let cached = self.lastRemoteCategoriesResult {
                    DispatchQueue.main.async { completion(.success(cached)) }
                    return
                }
                DispatchQueue.main.async { completion(.failure(error)) }
                return
            }
            guard let data = data else {
                let emptyErr = NSError(domain: "OnlineGallery", code: -2, userInfo: [NSLocalizedDescriptionKey: "返回数据为空"])
                if candidateIndex + 1 < candidates.count {
                    self.performFetchCategoriesLanTask(candidates: candidates, candidateIndex: candidateIndex + 1, refresh: refresh, requestID: requestID, lastError: emptyErr, completion: completion)
                    return
                }
                DispatchQueue.main.async { completion(.failure(emptyErr)) }
                return
            }
            // A slow earlier response must not replace the cache from a newer refresh.
            self.saveCategoriesSnapshotIfLatest(data, requestID: requestID)
            do {
                let json = try JSONSerialization.jsonObject(with: data) as? [String: Any] ?? [:]
                var categories: [OnlineCategoryItem] = []
                if let catArr = json["categories"] as? [[String: Any]] {
                    for item in catArr {
                        if let name = item["name"] as? String, let count = item["count"] as? Int {
                            categories.append(OnlineCategoryItem(name: name, count: count))
                        }
                    }
                }
                var stages: [OnlineCategoryItem] = []
                if let stageArr = json["stages"] as? [[String: Any]] {
                    for item in stageArr {
                        if let name = item["name"] as? String, let count = item["count"] as? Int {
                            stages.append(OnlineCategoryItem(name: name, count: count))
                        }
                    }
                }
                let total = (json["total"] as? Int) ?? 0
                let result = OnlineCategoriesResult(categories: categories, stages: stages, total: total)
                if candidateIndex > 0 && !Self.isLoopback(baseUrl) {
                    self.applyDiscoveredBaseUrl(baseUrl)
                } else {
                    self.cachedBaseUrl = baseUrl
                    self.markBaseUrlGood(baseUrl)
                }
                if !Self.isLoopback(baseUrl) {
                    self.markLanHealthy()
                }
                DispatchQueue.main.async { completion(.success(result)) }
            } catch {
                NSLog("[OnlineGalleryClient] fetchCategories failed: %@", error.localizedDescription)
                DispatchQueue.main.async { completion(.failure(error)) }
            }
        }.resumeGalleryDirect()
    }

    private func buildWorksURL(baseUrl: String, category: String?, query: String?, sortKey: String?, refresh: Bool) -> URL? {
        var components = URLComponents(string: "\(baseUrl)/api/online/works")
        var queryItems: [URLQueryItem] = []
        if refresh {
            queryItems.append(URLQueryItem(name: "refresh", value: "1"))
        }
        if let cat = category, !cat.isEmpty {
            queryItems.append(URLQueryItem(name: "category", value: cat))
        }
        if let q = query, !q.isEmpty {
            queryItems.append(URLQueryItem(name: "query", value: q))
        }
        // DSH-112：排序键上报（与安卓同口径，服务端 SORT_KEYS 早就支持 ?sort=）
        if let sk = sortKey, !sk.isEmpty {
            queryItems.append(URLQueryItem(name: "sort", value: sk))
        }
        if !queryItems.isEmpty {
            components?.queryItems = queryItems
        }
        return components?.url
    }

    public func fetchWorks(category: String? = nil, query: String? = nil,
                           sortKey: String? = nil,
                           refresh: Bool = false,
                           completion: @escaping (Result<[OnlineWorkEntry], Error>) -> Void) {
        let requestID = beginWorksRequest()
        let candidates = orderedDirectCandidates()
        guard !candidates.isEmpty,
              candidates.contains(where: { buildWorksURL(baseUrl: $0, category: category, query: query, sortKey: sortKey, refresh: refresh) != nil }) else {
            completion(.failure(NSError(domain: "OnlineGallery", code: -1, userInfo: [NSLocalizedDescriptionKey: "URL 构造失败"])))
            return
        }

        if shouldTryRemoteFirst() {
            DispatchQueue.global(qos: .userInitiated).async { [weak self] in
                guard let self = self else { return }
                do {
                    let remoteWorks = try self.fetchRemoteCatalogWorks()
                    let filtered = self.filterRemoteWorks(remoteWorks, category: category, query: query)
                    DispatchQueue.main.async {
                        self.isUsingRemoteCatalog = true
                        completion(.success(filtered))
                    }
                } catch {
                    self.performFetchWorksLanTask(
                        candidates: candidates, candidateIndex: 0,
                        category: category, query: query, sortKey: sortKey, refresh: refresh,
                        requestID: requestID, deniedRemotely: Self.requiresApproval(error), completion: completion
                    )
                }
            }
            return
        }
        performFetchWorksLanTask(
            candidates: candidates, candidateIndex: 0,
            category: category, query: query, sortKey: sortKey, refresh: refresh,
            requestID: requestID, completion: completion
        )
    }

    static func requiresApproval(_ error: Error) -> Bool {
        guard let relayError = error as? RemoteRelayError else { return false }
        switch relayError {
        case .approvalRequired, .deviceBanned:
            return true
        default:
            return false
        }
    }

    static func isBanned(_ error: Error) -> Bool {
        guard let relayError = error as? RemoteRelayError else { return false }
        if case .deviceBanned = relayError { return true }
        return false
    }

    static func parse403Error(data: Data?) -> RemoteRelayError {
        let json = data.flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] }
        let code = ((json?["code"] as? String) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        let msg = ((json?["message"] as? String) ?? (json?["error"] as? String) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        if code == "device_readonly" {
            return .deviceReadonly(msg.isEmpty ? "本机当前为「只读」权限，请在电脑「设备权限」改为「可读可写」" : msg)
        }
        if code == "device_banned" || code == "device_revoked" {
            return .deviceBanned(msg)
        }
        return .approvalRequired
    }

    static func parseFriendly403Message(data: Data?, defaultMessage: String) -> String {
        let json = data.flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] }
        let code = ((json?["code"] as? String) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        let serverMsg = ((json?["message"] as? String) ?? (json?["error"] as? String) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        if code == "device_readonly" {
            return serverMsg.isEmpty ? "本机当前为「只读」权限，请在电脑「设备权限」改为「可读可写」后重试" : serverMsg
        }
        if code == "device_banned" || code == "device_revoked" || code == "device_approval_required"
            || code == "device_key_mismatch" || code == "approval_pending" || code.isEmpty {
            return serverMsg.isEmpty ? "需在电脑相册「设备权限」批准本机为「可读可写」后重试" : serverMsg
        }
        return serverMsg.isEmpty ? defaultMessage : serverMsg
    }

    private func performFetchWorksLanTask(
        candidates: [String],
        candidateIndex: Int,
        category: String?,
        query: String?,
        sortKey: String?,
        refresh: Bool,
        requestID: UInt64,
        deniedRemotely: Bool = false,
        lastError: Error? = nil,
        completion: @escaping (Result<[OnlineWorkEntry], Error>) -> Void
    ) {
        guard candidateIndex < candidates.count else {
            let err = deniedRemotely ? RemoteRelayError.approvalRequired : (lastError ?? URLError(.cannotConnectToHost))
            DispatchQueue.main.async { completion(.failure(err)) }
            return
        }
        let baseUrl = candidates[candidateIndex]
        guard let url = buildWorksURL(baseUrl: baseUrl, category: category, query: query, sortKey: sortKey, refresh: refresh) else {
            performFetchWorksLanTask(
                candidates: candidates, candidateIndex: candidateIndex + 1,
                category: category, query: query, sortKey: sortKey, refresh: refresh,
                requestID: requestID, deniedRemotely: deniedRemotely, lastError: lastError, completion: completion
            )
            return
        }
        var request = galleryRead(url)
        request.timeoutInterval = 8
        session.dataTask(with: galleryTimedRequest(request)) { [weak self] data, response, error in
            guard let self = self else { return }
            let statusCode = (response as? HTTPURLResponse)?.statusCode
            let httpOK = statusCode.map { (200..<300).contains($0) } ?? false
            if statusCode != 403 && (error != nil || !httpOK) && (candidateIndex + 1 < candidates.count) {
                let candidateErr = error ?? URLError(.badServerResponse)
                self.performFetchWorksLanTask(
                    candidates: candidates, candidateIndex: candidateIndex + 1,
                    category: category, query: query, sortKey: sortKey, refresh: refresh,
                    requestID: requestID, deniedRemotely: deniedRemotely, lastError: candidateErr, completion: completion
                )
                return
            }
            if let error = error ?? (httpOK ? nil : URLError(.badServerResponse)) {
                if Self.isLoopback(baseUrl) {
                    self.markLoopbackFailed()
                }
                let deniedLocally = statusCode == 403
                let lanError: Error = deniedLocally
                    ? Self.parse403Error(data: data)
                    : (deniedRemotely ? RemoteRelayError.approvalRequired : error)
                if deniedLocally {
                    DispatchQueue.main.async { completion(.failure(lanError)) }
                    return
                }
                if RemoteRelayProfile.load() != nil {
                    DispatchQueue.global(qos: .userInitiated).async {
                        do {
                            let remoteWorks = try self.fetchRemoteCatalogWorks()
                            DispatchQueue.main.async {
                                self.isUsingRemoteCatalog = true
                                completion(.success(remoteWorks))
                            }
                        } catch {
                            let failure = Self.requiresApproval(error) ? error : lanError
                            DispatchQueue.main.async { completion(.failure(failure)) }
                        }
                    }
                    return
                }
                DispatchQueue.main.async { completion(.failure(lanError)) }
                return
            }
            guard let data = data else {
                DispatchQueue.main.async { completion(.failure(URLError(.badServerResponse))) }
                return
            }
            // 只有「全量列表」才值得做快照：带分类/关键词的响应是子集，
            // 存下去会让下次秒开时看到一个不完整的列表（与 Android 同步）。
            let isFullList = (category ?? "").isEmpty && (query ?? "").isEmpty
            do {
                guard let json = try JSONSerialization.jsonObject(with: data) as? [String: Any],
                      let works = json["works"] as? [[String: Any]] else {
                    throw URLError(.cannotParseResponse)
                }
                if isFullList { self.saveWorksSnapshotIfLatest(data, requestID: requestID) }
                if candidateIndex > 0 && !Self.isLoopback(baseUrl) {
                    self.applyDiscoveredBaseUrl(baseUrl)
                } else {
                    self.cachedBaseUrl = baseUrl
                    self.markBaseUrlGood(baseUrl)
                }
                let viewState = json["viewState"] as? [String: Any]
                let scanRevision = json["scanRevision"] as? Int ?? -1
                var entries: [OnlineWorkEntry] = []
                for work in works {
                    if let entry = OnlineWorkEntry.from(dict: work) { entries.append(entry) }
                }
                DispatchQueue.main.async { [weak self] in
                    guard let self = self, self.isLatestWorksRequest(requestID) else { return }
                    self.isUsingRemoteCatalog = false
                    if !Self.isLoopback(baseUrl) {
                        self.markLanHealthy()
                    }
                    if let viewState = viewState {
                        self.consumeRemoteViewState(viewState)
                    }
                    self.recordAppliedWorksScanRevision(scanRevision, requestID: requestID)
                    completion(.success(entries))
                }
            } catch {
                NSLog("[OnlineGalleryClient] fetchWorks failed category=%@ query=%@ error=%@",
                      category ?? "<nil>", query ?? "<nil>", error.localizedDescription)
                DispatchQueue.main.async { completion(.failure(error)) }
            }
        }.resumeGalleryDirect()
    }

    /// DSH-102：加 `workId` 参数（默认 nil 保留旧契约）。
    /// 同名文件通过 id+file 定位作品目录，避免跨作品共用文件名时命中错误素材。
    @discardableResult
    public func loadImage(path: String, workId: String? = nil, isThumbnail: Bool = true, maxPixel: CGFloat = 200, completion: @escaping (UIImage?) -> Void) -> ImageLoadRequest {
        loadImageWithProgress(path: path, workId: workId, isThumbnail: isThumbnail, maxPixel: maxPixel, onProgress: nil, completion: completion)
    }

    /// 支持实时下载进度回调和按页面取消的原图/缩略图拉取。
    @discardableResult
    public func loadImageWithProgress(
        path: String,
        workId: String? = nil,
        isThumbnail: Bool = true,
        maxPixel: CGFloat = 200,
        serverWidth: Int? = nil,
        onProgress: ((Int) -> Void)? = nil,
        completion: @escaping (UIImage?) -> Void
    ) -> ImageLoadRequest {
        let request = ImageLoadRequest()
        let prefix = (workId ?? "").isEmpty ? "" : "\(workId!)_"
        let cacheKey = "\(prefix)\(path)_\(isThumbnail ? "thumb" : "full")" as NSString
        if let memoryCached = imageCache.object(forKey: cacheKey) {
            if !request.isCancelled {
                onProgress?(100)
                completion(memoryCached)
            }
            return request
        }

        let baseUrl = resolveBaseUrl()
        var components = URLComponents(string: "\(baseUrl)/api/online/image")
        var queryItems: [URLQueryItem] = [URLQueryItem(name: "thumb", value: isThumbnail ? "1" : "0")]
        // DSH-186：非缩略图查看路径默认请求服务端缩放图（w=1600 长边，实测 2.7MB→492KB），
        // 显著加快「高清原图加载中」；原图只保留给下载/分享链路（独立构造 URL，不经此函数）。
        // DSH-194：缩略图同样按显示长边像素要图（112pt × scale；2x=224、3x=336）。
        // 服务端 1.2.2 起 thumb=1&w=N 按 N 缩放（64..320 夹紧），旧服务端忽略该参数。
        if isThumbnail {
            let thumbW = max(64, Int((112 * UIScreen.main.scale).rounded()))
            queryItems.append(URLQueryItem(name: "w", value: String(thumbW)))
        } else {
            queryItems.append(URLQueryItem(name: "w", value: String(serverWidth ?? 1600)))
        }
        if let workId = workId, !workId.isEmpty {
            let bn = path.hasPrefix("__src__:") ? path : (path as NSString).lastPathComponent
            queryItems.append(URLQueryItem(name: "id", value: workId))
            queryItems.append(URLQueryItem(name: "file", value: bn))
        } else {
            queryItems.append(URLQueryItem(name: "path", value: path))
        }
        components?.queryItems = queryItems
        guard let url = components?.url else {
            NSLog("[OnlineGalleryClient] loadImage failed: path=%@ isThumbnail=%d reason=invalid-url",
                  (path as NSString).lastPathComponent, isThumbnail ? 1 : 0)
            if !request.isCancelled { completion(nil) }
            return request
        }

        let safeFileName = cacheKey
            .replacingOccurrences(of: "/", with: "_")
            .replacingOccurrences(of: "\\", with: "_")
            .replacingOccurrences(of: ":", with: "_")
        let diskURL = diskCacheURL.appendingPathComponent("\(safeFileName).jpg")
        let preferRemoteImage = isUsingRemoteCatalog || shouldTryRemoteFirst()
        imageIOQueue.async { [weak self] in
            guard let self = self, !request.isCancelled else { return }
            if let diskData = try? Data(contentsOf: diskURL), let diskImage = UIImage(data: diskData) {
                guard !request.isCancelled else { return }
                self.imageCache.setObject(diskImage, forKey: cacheKey)
                DispatchQueue.main.async {
                    guard !request.isCancelled else { return }
                    onProgress?(100)
                    completion(diskImage)
                }
                return
            }
            guard !request.isCancelled else { return }
            if preferRemoteImage,
               let wid = Self.queryParam("id", from: url),
               let file = Self.queryParam("file", from: url) {
                if let relaySession = try? RemoteRelayClient.ensureSession() {
                    if isThumbnail {
                        if let jpg = Self.downloadRelayThumbnail(relaySession, workId: wid, fileName: file, diskURL: diskURL),
                           let img = UIImage(data: jpg) {
                            self.imageCache.setObject(img, forKey: cacheKey)
                            try? jpg.write(to: diskURL)
                            DispatchQueue.main.async {
                                guard !request.isCancelled else { return }
                                onProgress?(100)
                                completion(img)
                            }
                            return
                        }
                    } else if (try? RemoteRelayClient.pullCatalogOriginal(relaySession, workId: wid, fileName: file, destination: diskURL)) != nil,
                              let img = UIImage(contentsOfFile: diskURL.path) {
                        self.imageCache.setObject(img, forKey: cacheKey)
                        DispatchQueue.main.async {
                            guard !request.isCancelled else { return }
                            onProgress?(100)
                            completion(img)
                        }
                        return
                    }
                }
            }
            self.loadRemoteImageAttempt(
                url: url,
                path: path,
                isThumbnail: isThumbnail,
                cacheKey: cacheKey,
                diskURL: diskURL,
                attempt: 1,
                maxAttempts: isThumbnail ? self.thumbnailMaxAttempts : self.originalMaxAttempts,
                request: request,
                onProgress: onProgress,
                completion: completion
            )
        }
        return request
    }

    private func loadRemoteImageAttempt(
        url: URL,
        path: String,
        isThumbnail: Bool,
        cacheKey: NSString,
        diskURL: URL,
        attempt: Int,
        maxAttempts: Int,
        request: ImageLoadRequest,
        onProgress: ((Int) -> Void)?,
        completion: @escaping (UIImage?) -> Void,
        didRediscover: Bool = false
    ) {
        guard !request.isCancelled else { return }
        let attemptStartedAt = Date()
        var observation: NSKeyValueObservation?
        let task = session.dataTask(with: galleryTimedRequest(galleryRead(url))) { [weak self] data, response, error in
            observation?.invalidate()
            request.clearTask()
            guard let self = self, !request.isCancelled else { return }

            let statusCode = (response as? HTTPURLResponse)?.statusCode
            let statusOK = statusCode.map { (200..<300).contains($0) } ?? false
            let image = (error == nil && statusOK) ? data.flatMap { UIImage(data: $0) } : nil
            if let image = image, let data = data {
                guard !request.isCancelled else { return }
                self.imageCache.setObject(image, forKey: cacheKey)
                do {
                    try data.write(to: diskURL)
                    maybeTrimAfterWrite()   // DSH-188
                } catch {
                    NSLog("[OnlineGalleryClient] loadImage disk write failed: path=%@ error=%@",
                          (path as NSString).lastPathComponent, error.localizedDescription)
                }
                DispatchQueue.main.async {
                    guard !request.isCancelled else { return }
                    onProgress?(100)
                    completion(image)
                }
                return
            }

            guard !request.isCancelled else { return }
            let networkError = error as NSError?
            let statusText = statusCode.map { String($0) } ?? "none"
            let errorText: String
            if let networkError = networkError {
                errorText = "\(networkError.domain)/\(networkError.code): \(networkError.localizedDescription)"
            } else if statusCode == nil {
                errorText = "missing-http-response"
            } else if !statusOK {
                errorText = "http-\(statusText)"
            } else if data == nil {
                errorText = "empty-response"
            } else {
                errorText = "image-decode-failed"
            }
            let retryableStatus = statusCode == 408 || statusCode == 429 || (statusCode.map { $0 >= 500 } ?? false)
            let invalidImage = statusOK && data != nil && image == nil
            let shouldRetry = attempt < maxAttempts &&
                (networkError != nil || statusCode == nil || retryableStatus || invalidImage)
            let elapsedMs = Int(Date().timeIntervalSince(attemptStartedAt) * 1000)
            let message = "[OnlineGalleryClient] loadImage failed: path=\((path as NSString).lastPathComponent)"
                + " isThumbnail=\(isThumbnail ? 1 : 0) attempt=\(attempt)/\(maxAttempts)"
                + " httpStatus=\(statusText) bytes=\(data?.count ?? 0) durationMs=\(elapsedMs)"
                + " retry=\(shouldRetry ? 1 : 0) error=\(errorText)"
            NSLog("%@", message)

            guard shouldRetry else {
                if Self.isLoopback(url.absoluteString) {
                    self.markLoopbackFailed()
                }
                // 缩略图/原图在「中继失败 + 当前地址全部试完」后仍可能白屏：
                // 根因是电脑换网段后本机缓存的 baseUrl 过期，重试用的一直是同一个失效 host。
                // 放弃前做一次信标重发现（UDP 45832，电脑秒回当前地址），拿到不同 host 就换 host 再试一轮。
                // didRediscover 守卫保证最多多试一轮；调用方再要求 host 确实变了，不会无限递归。
                if !didRediscover, let host = url.host, !host.isEmpty {
                    NSLog("[OnlineGalleryClient] image exhausted on %@, rediscovering PC via beacon",
                          url.host ?? "?")
                    LanDiscovery.shared.probeBeacon { [weak self] found in
                        guard let self = self, !request.isCancelled else { completion(nil); return }
                        guard let newBase = found,
                              let newURL = Self.rebaseImageURL(url, newBase: newBase),
                              newURL.host != url.host else {
                            completion(nil)
                            return
                        }
                        // probeBeacon 内部已 applyDiscoveredBaseUrl 更新 cachedBaseUrl/prefs，这里不再重复写
                        self.imageIOQueue.async {
                            guard !request.isCancelled else { completion(nil); return }
                            self.loadRemoteImageAttempt(
                                url: newURL,
                                path: path,
                                isThumbnail: isThumbnail,
                                cacheKey: cacheKey,
                                diskURL: diskURL,
                                attempt: 1,
                                maxAttempts: maxAttempts,
                                request: request,
                                onProgress: onProgress,
                                completion: completion,
                                didRediscover: true
                            )
                        }
                    }
                    return
                }
                if TransferChannelPreferences.isEnabled(.r2),
                   RemoteRelayProfile.load() != nil,
                   let wid = Self.queryParam("id", from: url),
                   let file = Self.queryParam("file", from: url) {
                    self.imageIOQueue.async { [weak self] in
                        guard let self = self, !request.isCancelled else { return }
                        if let relaySession = try? RemoteRelayClient.ensureSession() {
                            if isThumbnail {
                                if let jpg = Self.downloadRelayThumbnail(relaySession, workId: wid, fileName: file, diskURL: diskURL),
                                   let img = UIImage(data: jpg) {
                                    self.imageCache.setObject(img, forKey: cacheKey)
                                    try? jpg.write(to: diskURL)
                                    DispatchQueue.main.async {
                                        guard !request.isCancelled else { return }
                                        onProgress?(100)
                                        completion(img)
                                    }
                                    return
                                }
                            } else {
                                if (try? RemoteRelayClient.pullCatalogOriginal(relaySession, workId: wid, fileName: file, destination: diskURL)) != nil,
                                   let img = UIImage(contentsOfFile: diskURL.path) {
                                    self.imageCache.setObject(img, forKey: cacheKey)
                                    DispatchQueue.main.async {
                                        guard !request.isCancelled else { return }
                                        onProgress?(100)
                                        completion(img)
                                    }
                                    return
                                }
                            }
                        }
                        DispatchQueue.main.async {
                            guard !request.isCancelled else { return }
                            completion(nil)
                        }
                    }
                    return
                }
                DispatchQueue.main.async {
                    guard !request.isCancelled else { return }
                    completion(nil)
                }
                return
            }
            let delay = isThumbnail ? self.thumbnailRetryDelay : (self.originalRetryDelay * Double(attempt))
            DispatchQueue.global(qos: .utility).asyncAfter(deadline: .now() + delay) { [weak self] in
                guard let self = self, !request.isCancelled else { return }
                self.loadRemoteImageAttempt(
                    url: url,
                    path: path,
                    isThumbnail: isThumbnail,
                    cacheKey: cacheKey,
                    diskURL: diskURL,
                    attempt: attempt + 1,
                    maxAttempts: maxAttempts,
                    request: request,
                    onProgress: onProgress,
                    completion: completion,
                    didRediscover: didRediscover
                )
            }
        }
        request.attach(task)
        if let onProgress = onProgress {
            observation = task.progress.observe(\.fractionCompleted) { progress, _ in
                guard !request.isCancelled else { return }
                let percent = min(99, Int(progress.fractionCompleted * 100))
                DispatchQueue.main.async {
                    guard !request.isCancelled else { return }
                    onProgress(percent)
                }
            }
        }
        guard !request.isCancelled else { return }
        task.resumeGalleryDirect()
    }

    /// 同步快速获取缓存图片（若内存或磁盘命中直接返回，0毫秒无缝秒开）
    public func getFastCachedImage(path: String, workId: String? = nil, isThumbnail: Bool = true) -> UIImage? {
        let prefix = (workId ?? "").isEmpty ? "" : "\(workId!)_"
        let cacheKey = "\(prefix)\(path)_\(isThumbnail ? "thumb" : "full")" as NSString
        if let mem = imageCache.object(forKey: cacheKey) {
            return mem
        }
        let safeFileName = cacheKey
            .replacingOccurrences(of: "/", with: "_")
            .replacingOccurrences(of: "\\", with: "_")
            .replacingOccurrences(of: ":", with: "_")
        let diskURL = diskCacheURL.appendingPathComponent("\(safeFileName).jpg")
        if let diskData = try? Data(contentsOf: diskURL), let diskImage = UIImage(data: diskData) {
            imageCache.setObject(diskImage, forKey: cacheKey)
            return diskImage
        }
        return nil
    }

    /// 检查指定路径的高清原画是否已在内存或本地磁盘就绪
    public func hasFullImageCached(path: String, workId: String? = nil) -> Bool {
        let prefix = (workId ?? "").isEmpty ? "" : "\(workId!)_"
        let cacheKey = "\(prefix)\(path)_full" as NSString
        if imageCache.object(forKey: cacheKey) != nil {
            return true
        }
        let safeFileName = cacheKey
            .replacingOccurrences(of: "/", with: "_")
            .replacingOccurrences(of: "\\", with: "_")
            .replacingOccurrences(of: ":", with: "_")
        let diskURL = diskCacheURL.appendingPathComponent("\(safeFileName).jpg")
        return fileManager.fileExists(atPath: diskURL.path)
    }

    /// 2026-10-22 预缓存：点开作品预览时后台静默并发预下载全部原图到磁盘缓存，
    /// 使点平台分享时命中 areAllWorkImagesCachedLocally 快路径（0 毫秒唤起，不再等下载）。
    private var prewarmedWorkIDs = Set<String>()
    private let prewarmLock = NSLock()
    public func prewarmWorkImages(_ entry: OnlineWorkEntry) {
        guard !entry.images.isEmpty else { return }
        prewarmLock.lock()
        if prewarmedWorkIDs.contains(entry.id) {
            prewarmLock.unlock()
            return
        }
        prewarmedWorkIDs.insert(entry.id)
        prewarmLock.unlock()
        if areAllWorkImagesCachedLocally(entry) { return }
        downloadWorkImages(entry: entry, onProgress: { _, _, _ in }, completion: { _ in })
    }

    /// 检查某作品的所有原画图片是否均已在本地就绪
    public func areAllWorkImagesCachedLocally(_ entry: OnlineWorkEntry) -> Bool {
        guard !entry.images.isEmpty else { return true }
        for img in entry.images {
            if !hasFullImageCached(path: img, workId: entry.id) {
                return false
            }
        }
        return true
    }

    /// DSH-170: 极速获取已缓存原画的本地文件 URL 列表（0 解码，0 重压缩，0 拷贝，秒开秒发）
    public func getCachedLocalWorkImages(_ entry: OnlineWorkEntry) -> [URL] {
        guard !entry.images.isEmpty else { return [] }
        var urls: [URL] = []
        for img in entry.images {
            let prefix = entry.id.isEmpty ? "" : "\(entry.id)_"
            let cacheKey = "\(prefix)\(img)_full" as NSString
            let safeFileName = cacheKey
                .replacingOccurrences(of: "/", with: "_")
                .replacingOccurrences(of: "\\", with: "_")
                .replacingOccurrences(of: ":", with: "_")
            let diskURL = diskCacheURL.appendingPathComponent("\(safeFileName).jpg")
            if fileManager.fileExists(atPath: diskURL.path) {
                urls.append(diskURL)
            } else {
                return []
            }
        }
        return urls
    }

    private func downloadSingleImageAttempt(
        url: URL,
        diskURL: URL,
        attempt: Int,
        maxAttempts: Int,
        cancellationToken: ImageLoadRequest? = nil,
        didRecoverBase: Bool = false,
        completion: @escaping (Result<Void, Error>) -> Void
    ) {
        if cancellationToken?.isCancelled == true {
            completion(.failure(URLError(.cancelled)))
            return
        }
        if attempt == 1 && shouldTryRemoteFirst(),
           let wid = Self.queryParam("id", from: url),
           let file = Self.queryParam("file", from: url) {
            DispatchQueue.global(qos: .userInitiated).async { [weak self] in
                if let relaySession = try? RemoteRelayClient.ensureSession(),
                   (try? RemoteRelayClient.pullCatalogOriginal(relaySession, workId: wid, fileName: file, destination: diskURL)) != nil {
                    completion(.success(()))
                    return
                }
                self?.performSingleImageLanTask(url: url, diskURL: diskURL, attempt: attempt, maxAttempts: maxAttempts, cancellationToken: cancellationToken, didRecoverBase: didRecoverBase, completion: completion)
            }
            return
        }
        performSingleImageLanTask(url: url, diskURL: diskURL, attempt: attempt, maxAttempts: maxAttempts, cancellationToken: cancellationToken, didRecoverBase: didRecoverBase, completion: completion)
    }

    private func recoverDirectBaseUrl(excluding failedBase: String?, completion: @escaping (String?) -> Void) {
        let candidates = orderedDirectCandidates().filter { $0 != failedBase }
        func tryNext(_ idx: Int) {
            if idx >= candidates.count {
                LanDiscovery.shared.probeBeacon(timeout: 2.5) { found in
                    completion(found != failedBase ? found : nil)
                }
                return
            }
            let cand = candidates[idx]
            guard let pingUrl = URL(string: "\(cand)/api/online/ping") else {
                tryNext(idx + 1)
                return
            }
            var req = URLRequest(url: pingUrl)
            req.timeoutInterval = 1.8
            req.cachePolicy = .reloadIgnoringLocalCacheData
            session.dataTask(with: req) { [weak self] _, resp, err in
                if err == nil, (resp as? HTTPURLResponse)?.statusCode == 200 {
                    if !Self.isLoopback(cand) {
                        self?.applyDiscoveredBaseUrl(cand)
                    } else {
                        self?.cachedBaseUrl = cand
                    }
                    completion(cand)
                } else {
                    tryNext(idx + 1)
                }
            }.resumeGalleryDirect()
        }
        tryNext(0)
    }

    private func performSingleImageLanTask(
        url: URL,
        diskURL: URL,
        attempt: Int,
        maxAttempts: Int,
        cancellationToken: ImageLoadRequest? = nil,
        didRecoverBase: Bool = false,
        completion: @escaping (Result<Void, Error>) -> Void
    ) {
        if cancellationToken?.isCancelled == true {
            completion(.failure(URLError(.cancelled)))
            return
        }
        // DSH-201：原图走 fullImageSession（180 秒资源超时 / 3 条并发）；单次连接/首包限 15s 避免死 IP 长时间卡 0%。
        var req = galleryRead(url)
        req.timeoutInterval = 15
        let task = fullImageSession.dataTask(with: galleryTimedRequest(req)) { [weak self] data, response, error in
            guard let self = self else { return }
            if cancellationToken?.isCancelled == true {
                completion(.failure(URLError(.cancelled)))
                return
            }
            let statusCode = (response as? HTTPURLResponse)?.statusCode
            let isRetryable = error != nil || statusCode == nil || statusCode == 408 || statusCode == 429 || (statusCode.map { $0 >= 500 } ?? false) || (data != nil && (data?.count ?? 0) <= 1024)
            if let error = error {
                if !didRecoverBase {
                    let failedBase = url.scheme.flatMap { sch in url.host.map { h in "\(sch)://\(h):\(url.port ?? Self.defaultPort)" } }
                    self.recoverDirectBaseUrl(excluding: failedBase) { [weak self] newBase in
                        guard let self = self else { return }
                        if let newBase = newBase, let rebased = Self.rebaseImageURL(url, newBase: newBase) ?? URL(string: newBase + url.path + (url.query.map { "?" + $0 } ?? "")) {
                            self.downloadSingleImageAttempt(url: rebased, diskURL: diskURL, attempt: 1, maxAttempts: maxAttempts, cancellationToken: cancellationToken, didRecoverBase: true, completion: completion)
                            return
                        }
                        if attempt < maxAttempts && isRetryable {
                            let delay = self.originalRetryDelay * Double(attempt)
                            DispatchQueue.global(qos: .utility).asyncAfter(deadline: .now() + delay) { [weak self] in
                                self?.downloadSingleImageAttempt(url: url, diskURL: diskURL, attempt: attempt + 1, maxAttempts: maxAttempts, cancellationToken: cancellationToken, didRecoverBase: true, completion: completion)
                            }
                            return
                        }
                        completion(.failure(error))
                    }
                    return
                }
                if attempt < maxAttempts && isRetryable {
                    let delay = self.originalRetryDelay * Double(attempt)
                    DispatchQueue.global(qos: .utility).asyncAfter(deadline: .now() + delay) { [weak self] in
                        self?.downloadSingleImageAttempt(url: url, diskURL: diskURL, attempt: attempt + 1, maxAttempts: maxAttempts, cancellationToken: cancellationToken, didRecoverBase: didRecoverBase, completion: completion)
                    }
                    return
                }
                if TransferChannelPreferences.isEnabled(.r2), RemoteRelayProfile.load() != nil,
                   let wid = Self.queryParam("id", from: url),
                   let file = Self.queryParam("file", from: url) {
                    DispatchQueue.global(qos: .userInitiated).async {
                        if let relaySession = try? RemoteRelayClient.ensureSession(),
                           (try? RemoteRelayClient.pullCatalogOriginal(relaySession, workId: wid, fileName: file, destination: diskURL)) != nil {
                            completion(.success(()))
                            return
                        }
                        completion(.failure(error))
                    }
                    return
                }
                completion(.failure(error))
                return
            }
            if let http = response as? HTTPURLResponse, !(200...299).contains(http.statusCode) {
                if attempt < maxAttempts && isRetryable {
                    let delay = self.originalRetryDelay * Double(attempt)
                    DispatchQueue.global(qos: .utility).asyncAfter(deadline: .now() + delay) { [weak self] in
                        self?.downloadSingleImageAttempt(url: url, diskURL: diskURL, attempt: attempt + 1, maxAttempts: maxAttempts, cancellationToken: cancellationToken, didRecoverBase: didRecoverBase, completion: completion)
                    }
                    return
                }
                let serverMsg = data.flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] }
                    .flatMap { ($0["message"] as? String) ?? ($0["error"] as? String) }
                let msg = (http.statusCode == 403)
                    ? (serverMsg ?? "请先在电脑相册批准此设备后再下载原图")
                    : (serverMsg ?? "HTTP \(http.statusCode)")
                completion(.failure(NSError(domain: "OnlineGalleryClient", code: http.statusCode, userInfo: [NSLocalizedDescriptionKey: msg])))
                return
            }
            guard let data = data, data.count > 1024 else {
                if attempt < maxAttempts {
                    let delay = self.originalRetryDelay * Double(attempt)
                    DispatchQueue.global(qos: .utility).asyncAfter(deadline: .now() + delay) { [weak self] in
                        self?.downloadSingleImageAttempt(url: url, diskURL: diskURL, attempt: attempt + 1, maxAttempts: maxAttempts, cancellationToken: cancellationToken, didRecoverBase: didRecoverBase, completion: completion)
                    }
                    return
                }
                completion(.failure(NSError(domain: "OnlineGalleryClient", code: -2, userInfo: [NSLocalizedDescriptionKey: "下载图片为空或无效"])))
                return
            }
            do {
                try data.write(to: diskURL)
                maybeTrimAfterWrite()   // DSH-188
                TransferUsageHistory.shared.record(bytes: Int64(data.count), channel: TransferUsageHistory.albumChannel(for: url))
                reportTransferStats(channel: TransferUsageHistory.albumChannel(for: url) == .usb ? "usb" : "lan",
                                    bytes: data.count, objects: 1)
                completion(.success(()))
            } catch {
                completion(.failure(error))
            }
        }
        cancellationToken?.attach(task)
        task.resumeGalleryDirect()
    }

    public static func normalizeCoverFilename(_ coverFilename: String?) -> String? {
        guard let raw = coverFilename?.trimmingCharacters(in: .whitespacesAndNewlines),
              !raw.isEmpty,
              !raw.contains(":"),
              !raw.contains("\0") else {
            return nil
        }
        let normalized = raw.replacingOccurrences(of: "\\", with: "/")
        let segments = normalized.split(separator: "/", omittingEmptySubsequences: false)
        if segments.contains("..") {
            return nil
        }
        let base = String(segments.last ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        guard !base.isEmpty,
              !base.contains(".."),
              !base.contains("/"),
              !base.contains("\\"),
              !base.contains(":") else {
            return nil
        }
        let lc = base.lowercased()
        guard lc.hasSuffix(".png") || lc.hasSuffix(".jpg") || lc.hasSuffix(".jpeg") || lc.hasSuffix(".webp") else {
            return nil
        }
        return base
    }

    public func downloadWorkVideo(entry: OnlineWorkEntry, coverFilename: String? = nil, completion: @escaping (Result<URL, Error>) -> Void) {
        let filename = entry.videoFilename
        var components = URLComponents(string: "\(resolveBaseUrl())/api/online/video")
        var items = [URLQueryItem(name: "id", value: entry.id)]
        if let safeCover = Self.normalizeCoverFilename(coverFilename) {
            items.append(URLQueryItem(name: "cover", value: safeCover))
        }
        components?.queryItems = items
        guard let url = components?.url,
              filename.lowercased().hasSuffix(".mp4"),
              !filename.contains("/"), !filename.contains("\\") else {
            completion(.failure(URLError(.badURL)))
            return
        }

        var request = galleryRead(url)
        request.timeoutInterval = 120
        fullImageSession.downloadTask(with: galleryTimedRequest(request)) { [self] location, response, error in
            let result = Result {
                if let error = error { throw error }
                guard let location = location,
                      let http = response as? HTTPURLResponse,
                      http.statusCode == 200, http.mimeType == "video/mp4",
                      let size = try location.resourceValues(forKeys: [.fileSizeKey]).fileSize,
                      size > 0, Int64(size) == http.expectedContentLength else {
                    throw URLError(.badServerResponse)
                }
                let folder = fileManager.temporaryDirectory.appendingPathComponent(UUID().uuidString, isDirectory: true)
                try fileManager.createDirectory(at: folder, withIntermediateDirectories: true)
                let destination = folder.appendingPathComponent(filename)
                do {
                    try fileManager.moveItem(at: location, to: destination)
                } catch {
                    try? fileManager.removeItem(at: folder)
                    throw error
                }
                TransferUsageHistory.shared.record(bytes: Int64(size), channel: TransferUsageHistory.albumChannel(for: url))
                return destination
            }
            DispatchQueue.main.async { completion(result) }
        }.resumeGalleryDirect()
    }

    public struct DownloadedLiveAsset {
        public let imageURL: URL
        public let videoURL: URL?
    }

    public struct LiveAssetsDownloadResult {
        public let directory: URL
        public let assets: [DownloadedLiveAsset]
    }

    public func downloadWorkLiveAssets(
        entry: OnlineWorkEntry,
        autoLive: Bool = false,
        liveMode: String? = nil,
        onProgress: @escaping (Int, Int, String) -> Void,
        completion: @escaping (Result<LiveAssetsDownloadResult, Error>) -> Void
    ) {
        let images = entry.images
        guard !images.isEmpty else {
            completion(.success(LiveAssetsDownloadResult(
                directory: fileManager.temporaryDirectory,
                assets: []
            )))
            return
        }
        let baseUrl = resolveBaseUrl()
        let total = images.count
        let stageDir = fileManager.temporaryDirectory
            .appendingPathComponent("online-live-\(UUID().uuidString)", isDirectory: true)
        do {
            try fileManager.createDirectory(at: stageDir, withIntermediateDirectories: true)
        } catch {
            completion(.failure(error))
            return
        }

        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            guard let self = self else { return }
            var assets: [DownloadedLiveAsset] = []
            var firstError: Error?

            for (index, imgPath) in images.enumerated() {
                let rawName = (imgPath as NSString).lastPathComponent
                let safeName = rawName.isEmpty ? "image.jpg" : rawName
                let stem = ((safeName as NSString).deletingPathExtension.isEmpty
                    ? String(format: "%02d", index + 1)
                    : (safeName as NSString).deletingPathExtension)
                let companion = entry.liveVideoFilename(for: imgPath)
                let shouldAutoSynth = autoLive && companion == nil
                let ext: String
                if shouldAutoSynth {
                    ext = "jpg"
                } else {
                    let rawExt = (safeName as NSString).pathExtension
                    ext = rawExt.isEmpty ? "jpg" : rawExt
                }
                let indexedStem = String(format: "%02d_%@", index + 1, stem)
                let imgDest = stageDir.appendingPathComponent("\(indexedStem).\(ext)")

                var imgItems = [
                    URLQueryItem(name: "path", value: imgPath),
                    URLQueryItem(name: "id", value: entry.id),
                    URLQueryItem(name: "file", value: safeName),
                    URLQueryItem(name: "thumb", value: "0"),
                    URLQueryItem(name: "live", value: "raw"),
                ]
                if shouldAutoSynth {
                    imgItems.append(URLQueryItem(name: "auto_live", value: "1"))
                    if let mode = liveMode?.trimmingCharacters(in: .whitespacesAndNewlines), !mode.isEmpty {
                        imgItems.append(URLQueryItem(name: "live_mode", value: mode))
                    }
                }
                var imgComp = URLComponents(string: "\(baseUrl)/api/online/image")
                imgComp?.queryItems = imgItems
                guard let imgURL = imgComp?.url else { continue }

                do {
                    try self.downloadFileSync(url: imgURL, destination: imgDest)
                    var videoDest: URL? = nil
                    if let compName = companion, compName != "__embedded__" {
                        let vExt = (compName as NSString).pathExtension.lowercased()
                        let targetExt = vExt.isEmpty ? "mov" : vExt
                        let vDest = stageDir.appendingPathComponent("\(indexedStem).\(targetExt)")
                        var vidComp = URLComponents(string: "\(baseUrl)/api/online/live-video")
                        vidComp?.queryItems = [
                            URLQueryItem(name: "id", value: entry.id),
                            URLQueryItem(name: "file", value: imgPath),
                        ]
                        if let vidURL = vidComp?.url {
                            try? self.downloadFileSync(url: vidURL, destination: vDest)
                            if self.fileManager.fileExists(atPath: vDest.path) {
                                videoDest = vDest
                            }
                        }
                    } else if shouldAutoSynth {
                        let vDest = stageDir.appendingPathComponent("\(indexedStem).mov")
                        var vidComp = URLComponents(string: "\(baseUrl)/api/online/live-video")
                        var vidItems = [
                            URLQueryItem(name: "id", value: entry.id),
                            URLQueryItem(name: "file", value: imgPath),
                            URLQueryItem(name: "auto_live", value: "1"),
                        ]
                        if let mode = liveMode?.trimmingCharacters(in: .whitespacesAndNewlines), !mode.isEmpty {
                            vidItems.append(URLQueryItem(name: "live_mode", value: mode))
                        }
                        vidComp?.queryItems = vidItems
                        if let vidURL = vidComp?.url {
                            try? self.downloadFileSync(url: vidURL, destination: vDest)
                            if self.fileManager.fileExists(atPath: vDest.path) {
                                videoDest = vDest
                            }
                        }
                    }
                    assets.append(DownloadedLiveAsset(imageURL: imgDest, videoURL: videoDest))
                    let doneCount = index + 1
                    DispatchQueue.main.async {
                        onProgress(doneCount, total, safeName)
                    }
                } catch {
                    if firstError == nil { firstError = error }
                }
            }

            DispatchQueue.main.async {
                if !assets.isEmpty {
                    completion(.success(LiveAssetsDownloadResult(directory: stageDir, assets: assets)))
                } else {
                    try? self.fileManager.removeItem(at: stageDir)
                    completion(.failure(firstError ?? URLError(.cannotLoadFromNetwork)))
                }
            }
        }
    }

    private func downloadFileSync(url: URL, destination: URL) throws {
        let sem = DispatchSemaphore(value: 0)
        var capturedError: Error?
        var request = galleryRead(url)
        request.timeoutInterval = 120
        fullImageSession.downloadTask(with: galleryTimedRequest(request)) { [self] location, response, error in
            defer { sem.signal() }
            if let error = error {
                capturedError = error
                return
            }
            guard let location = location,
                  let http = response as? HTTPURLResponse,
                  (200...299).contains(http.statusCode),
                  let size = try? location.resourceValues(forKeys: [.fileSizeKey]).fileSize,
                  size > 0,
                  http.expectedContentLength <= 0 || Int64(size) == http.expectedContentLength else {
                capturedError = URLError(.badServerResponse)
                return
            }
            do {
                if fileManager.fileExists(atPath: destination.path) {
                    try fileManager.removeItem(at: destination)
                }
                try fileManager.moveItem(at: location, to: destination)
                TransferUsageHistory.shared.record(bytes: Int64(size), channel: TransferUsageHistory.albumChannel(for: url))
            } catch {
                capturedError = error
            }
        }.resumeGalleryDirect()
        sem.wait()
        if let err = capturedError {
            throw err
        }
    }

    public func downloadSingleOriginalFile(
        workId: String,
        imagePath: String,
        completion: @escaping (Result<URL, Error>) -> Void
    ) {
        let prefix = workId.isEmpty ? "" : "\(workId)_"
        let cacheKey = "\(prefix)\(imagePath)_full" as NSString
        let safeFileName = cacheKey
            .replacingOccurrences(of: "/", with: "_")
            .replacingOccurrences(of: "\\", with: "_")
            .replacingOccurrences(of: ":", with: "_")
        let diskURL = diskCacheURL.appendingPathComponent("\(safeFileName).jpg")
        if fileManager.fileExists(atPath: diskURL.path),
           let size = try? diskURL.resourceValues(forKeys: [.fileSizeKey]).fileSize, size > 1024 {
            DispatchQueue.main.async { completion(.success(diskURL)) }
            return
        }
        let baseUrl = resolveBaseUrl()
        var components = URLComponents(string: "\(baseUrl)/api/online/image")
        components?.queryItems = [
            URLQueryItem(name: "path", value: imagePath),
            URLQueryItem(name: "id", value: workId),
            URLQueryItem(name: "file", value: (imagePath as NSString).lastPathComponent),
            URLQueryItem(name: "thumb", value: "0")
        ]
        guard let url = components?.url else {
            DispatchQueue.main.async {
                completion(.failure(NSError(domain: "OnlineGalleryClient", code: -1, userInfo: [NSLocalizedDescriptionKey: "图片地址无效"])))
            }
            return
        }
        downloadSingleImageAttempt(url: url, diskURL: diskURL, attempt: 1, maxAttempts: originalMaxAttempts) { res in
            DispatchQueue.main.async {
                switch res {
                case .success:
                    completion(.success(diskURL))
                case .failure(let err):
                    completion(.failure(err))
                }
            }
        }
    }

    public func downloadWorkImages(
        entry: OnlineWorkEntry,
        cancellationToken: ImageLoadRequest? = nil,
        onProgress: @escaping (Int, Int, String) -> Void,
        completion: @escaping (Result<[URL], Error>) -> Void
    ) {
        let images = entry.images
        guard !images.isEmpty else {
            completion(.success([]))
            return
        }
        let startWithBase: (String) -> Void = { [weak self] baseUrl in
            guard let self = self else { return }
            if cancellationToken?.isCancelled == true {
                DispatchQueue.main.async { completion(.failure(URLError(.cancelled))) }
                return
            }
            let total = images.count
            var collected = [URL?](repeating: nil, count: total)
            let group = DispatchGroup()
            let lock = NSLock()
            let fullGate = DispatchSemaphore(value: Self.fullImageConcurrency)
            var firstError: Error?
            var completedCount = 0

            for (index, imgPath) in images.enumerated() {
                let prefix = entry.id.isEmpty ? "" : "\(entry.id)_"
                let cacheKey = "\(prefix)\(imgPath)_full" as NSString
                let safeFileName = cacheKey
                    .replacingOccurrences(of: "/", with: "_")
                    .replacingOccurrences(of: "\\", with: "_")
                    .replacingOccurrences(of: ":", with: "_")
                let diskURL = self.diskCacheURL.appendingPathComponent("\(safeFileName).jpg")

                if self.fileManager.fileExists(atPath: diskURL.path),
                   let size = try? diskURL.resourceValues(forKeys: [.fileSizeKey]).fileSize, size > 1024 {
                    lock.lock()
                    collected[index] = diskURL
                    completedCount += 1
                    let c = completedCount
                    lock.unlock()
                    DispatchQueue.main.async {
                        onProgress(c, total, (imgPath as NSString).lastPathComponent)
                    }
                    continue
                }

                var components = URLComponents(string: "\(baseUrl)/api/online/image")
                components?.queryItems = [
                    URLQueryItem(name: "path", value: imgPath),
                    URLQueryItem(name: "id", value: entry.id),
                    URLQueryItem(name: "file", value: (imgPath as NSString).lastPathComponent),
                    URLQueryItem(name: "thumb", value: "0")
                ]
                guard let url = components?.url else { continue }

                group.enter()
                DispatchQueue.global(qos: .userInitiated).async {
                    fullGate.wait()
                    if cancellationToken?.isCancelled == true {
                        fullGate.signal()
                        group.leave()
                        return
                    }
                    self.downloadSingleImageAttempt(
                        url: url,
                        diskURL: diskURL,
                        attempt: 1,
                        maxAttempts: self.originalMaxAttempts,
                        cancellationToken: cancellationToken
                    ) { res in
                        fullGate.signal()
                        defer { group.leave() }
                        switch res {
                        case .success:
                            lock.lock()
                            collected[index] = diskURL
                            completedCount += 1
                            let c = completedCount
                            lock.unlock()
                            DispatchQueue.main.async {
                                onProgress(c, total, (imgPath as NSString).lastPathComponent)
                            }
                        case .failure(let err):
                            lock.lock()
                            if firstError == nil { firstError = err }
                            lock.unlock()
                        }
                    }
                }
            }

            group.notify(queue: .main) {
                if cancellationToken?.isCancelled == true {
                    completion(.failure(URLError(.cancelled)))
                    return
                }
                let valid = collected.compactMap { $0 }
                if !valid.isEmpty {
                    completion(.success(valid))
                } else if let err = firstError {
                    completion(.failure(err))
                } else {
                    completion(.failure(NSError(domain: "OnlineGalleryClient", code: -3,
                                                userInfo: [NSLocalizedDescriptionKey: "未拉取到原图，请确认手机和电脑在同一 Wi-Fi 并已授权"])))
                }
            }
        }

        let initialBase = resolveBaseUrl()
        if (initialBase.isEmpty || Self.isLoopback(initialBase)) && TransferChannelPreferences.isEnabled(.lan) {
            recoverDirectBaseUrl(excluding: nil) { recovered in
                let chosen = (recovered?.isEmpty == false) ? recovered! : initialBase
                startWithBase(chosen)
            }
        } else {
            startWithBase(initialBase)
        }
    }

    public func recordUse(workId: String, platform: String? = nil, retentionDurationMs: Double = 3600000, versionTag: String? = nil, completion: ((OnlineUseResult) -> Void)? = nil) {
        let baseUrl = resolveBaseUrl()
        guard let url = URL(string: "\(baseUrl)/api/online/use-work") else {
            completion?(OnlineUseResult(ok: false, workId: workId, useCount: 0, remainingUses: 0, moved: false, message: "URL 错误"))
            return
        }
        var payload: [String: Any] = [
            "workId": workId,
            "device": DeviceIdentity.name,
            "retentionDurationMs": retentionDurationMs
        ]
        if let p = platform { payload["platform"] = p }
        if let vt = versionTag, !vt.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            payload["versionTag"] = vt.trimmingCharacters(in: .whitespacesAndNewlines)
        }
        guard let bodyData = try? JSONSerialization.data(withJSONObject: payload) else {
            completion?(OnlineUseResult(ok: false, workId: workId, useCount: 0, remainingUses: 0, moved: false, message: "请求构造失败"))
            return
        }
        let request = galleryRead(url, body: bodyData)

        if shouldTryRemoteFirst() {
            DispatchQueue.global(qos: .utility).async { [weak self] in
                if let session = try? RemoteRelayClient.ensureSession(),
                   (try? RemoteRelayClient.recordCatalogWorkUsed(session, workId: workId)) != nil {
                    let res = OnlineUseResult(ok: true, workId: workId, useCount: 1, remainingUses: 1,
                                              moved: false, message: "已通过 R2 云端中转记录使用（待电脑同步写入标签）",
                                              firstSharedAtMs: 0, expireAtMs: 0, originDevice: "")
                    DispatchQueue.main.async { completion?(res) }
                    return
                }
                self?.sendRecordUseAttempt(request: request, workId: workId, attempt: 1, maxAttempts: 3, completion: completion)
            }
            return
        }
        sendRecordUseAttempt(request: request, workId: workId, attempt: 1, maxAttempts: 3, completion: completion)
    }

    private func sendRecordUseAttempt(request: URLRequest, workId: String, attempt: Int, maxAttempts: Int, completion: ((OnlineUseResult) -> Void)?) {
        session.dataTask(with: galleryTimedRequest(request)) { [weak self] data, response, error in
            guard let self = self else { return }
            let statusCode = (response as? HTTPURLResponse)?.statusCode
            let isRetryable = error != nil || statusCode == nil || statusCode == 408 || statusCode == 429 || (statusCode.map { $0 >= 500 } ?? false)
            if isRetryable && attempt < maxAttempts {
                let delay = 0.5 * Double(attempt)
                DispatchQueue.global(qos: .utility).asyncAfter(deadline: .now() + delay) { [weak self] in
                    self?.sendRecordUseAttempt(request: request, workId: workId, attempt: attempt + 1, maxAttempts: maxAttempts, completion: completion)
                }
                return
            }
            if error != nil && RemoteRelayProfile.load() != nil {
                DispatchQueue.global(qos: .utility).async {
                    if let session = try? RemoteRelayClient.ensureSession(),
                       (try? RemoteRelayClient.recordCatalogWorkUsed(session, workId: workId)) != nil {
                        let res = OnlineUseResult(ok: true, workId: workId, useCount: 1, remainingUses: 1,
                                                  moved: false, message: "已通过云端中转记录使用（待电脑同步写入标签）",
                                                  firstSharedAtMs: 0, expireAtMs: 0, originDevice: "")
                        DispatchQueue.main.async { completion?(res) }
                        return
                    }
                    DispatchQueue.main.async {
                        completion?(OnlineUseResult(ok: false, workId: workId, useCount: 0, remainingUses: 0, moved: false, message: "请求失败"))
                    }
                }
                return
            }
            let json = data.flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] }
            guard let json = json else {
                let httpErr = statusCode.map { "HTTP \($0)" } ?? "请求失败"
                DispatchQueue.main.async {
                    completion?(OnlineUseResult(ok: false, workId: workId, useCount: 0, remainingUses: 0, moved: false, message: httpErr))
                }
                return
            }
            let ok = ((json["ok"] as? Bool) ?? false) && (statusCode.map { (200...299).contains($0) } ?? true)
            let useCount = (json["useCount"] as? Int) ?? (ok ? 1 : 0)
            let remaining = (json["remainingUses"] as? Int) ?? 0
            let moved = (json["moved"] as? Bool) ?? false
            let msg = (json["message"] as? String) ?? (json["error"] as? String) ?? (ok ? "" : "电脑拒绝记录使用")
            let firstShared = (json["firstSharedAtMs"] as? Double) ?? 0
            let expire = (json["expireAtMs"] as? Double) ?? 0
            let dev = (json["originDevice"] as? String) ?? ""
            let res = OnlineUseResult(ok: ok, workId: workId, useCount: useCount, remainingUses: remaining, moved: moved, message: msg,
                                      firstSharedAtMs: firstShared, expireAtMs: expire, originDevice: dev)
            DispatchQueue.main.async { completion?(res) }
        }.resumeGalleryDirect()
    }

    /// DSH-179: 跨设备剪贴板同步至电脑 Windows 剪贴板
    public func syncClipboard(_ text: String, completion: ((Bool) -> Void)? = nil) {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else {
            completion?(false)
            return
        }
        let baseUrl = resolveBaseUrl()
        guard let url = URL(string: "\(baseUrl)/api/online/clipboard") else {
            completion?(false)
            return
        }
        let payload: [String: Any] = ["text": trimmed]
        guard let bodyData = try? JSONSerialization.data(withJSONObject: payload) else {
            completion?(false)
            return
        }
        let request = galleryRead(url, body: bodyData)

        session.dataTask(with: galleryTimedRequest(request)) { data, _, _ in
            guard let data = data,
                  let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                  let ok = json["ok"] as? Bool, ok else {
                DispatchQueue.main.async { completion?(false) }
                return
            }
            DispatchQueue.main.async { completion?(true) }
        }.resumeGalleryDirect()
    }

    /// DSH-138: 手机端在线修改文案同步写回电脑真源文案.txt
    public func updateCopy(workId: String, updatedCopy: String, device: String? = nil, versionTag: String? = nil, completion: ((Bool, String) -> Void)? = nil) {
        let baseUrl = resolveBaseUrl()
        guard let url = URL(string: "\(baseUrl)/api/online/update-copy") else {
            completion?(false, "URL 无效")
            return
        }
        var payload: [String: Any] = [
            "workId": workId,
            "updatedCopy": updatedCopy,
            "device": device ?? DeviceIdentity.name
        ]
        if let vt = versionTag, !vt.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            payload["versionTag"] = vt.trimmingCharacters(in: .whitespacesAndNewlines)
        }
        guard let bodyData = try? JSONSerialization.data(withJSONObject: payload) else {
            completion?(false, "请求构造失败")
            return
        }
        let request = galleryRead(url, body: bodyData)

        session.dataTask(with: galleryTimedRequest(request)) { data, response, err in
            let code = (response as? HTTPURLResponse)?.statusCode
            if code == 403 {
                let msg = Self.parseFriendly403Message(data: data, defaultMessage: "需在电脑相册「设备权限」批准本机为「可读可写」后重试")
                DispatchQueue.main.async { completion?(false, msg) }
                return
            }
            guard let data = data,
                  let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
                let errMsg = code.map { "HTTP \($0)" } ?? (err?.localizedDescription ?? "网络请求失败")
                DispatchQueue.main.async { completion?(false, errMsg) }
                return
            }
            let ok = ((json["ok"] as? Bool) ?? false) && (code.map { (200...299).contains($0) } ?? true)
            let msg = (json["message"] as? String) ?? (json["error"] as? String) ?? (ok ? "文案已成功同步至电脑" : "保存失败")
            DispatchQueue.main.async { completion?(ok, msg) }
        }.resumeGalleryDirect()
    }

    public func deleteWork(workId: String, remark: String? = nil, completion: ((Bool, String) -> Void)? = nil) {
        let baseUrl = resolveBaseUrl()
        guard let url = URL(string: "\(baseUrl)/api/online/delete-work") else {
            completion?(false, "URL 错误")
            return
        }
        var payload: [String: Any] = ["workId": workId, "deviceName": DeviceIdentity.name]
        if let remark = remark, !remark.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            payload["remark"] = remark.trimmingCharacters(in: .whitespacesAndNewlines)
        }
        guard let bodyData = try? JSONSerialization.data(withJSONObject: payload) else {
            completion?(false, "删除请求格式无效")
            return
        }
        let request = galleryRead(url, body: bodyData)

        session.dataTask(with: galleryTimedRequest(request)) { data, response, err in
            let code = (response as? HTTPURLResponse)?.statusCode
            if code == 403 {
                let msg = Self.parseFriendly403Message(data: data, defaultMessage: "请确认这台手机已获电脑相册「可读可写」授权")
                DispatchQueue.main.async { completion?(false, msg) }
                return
            }
            guard let data = data,
                  let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
                let fallback = code.map { "HTTP \($0)" } ?? (err?.localizedDescription ?? "请求失败")
                DispatchQueue.main.async { completion?(false, fallback) }
                return
            }
            let ok = ((json["ok"] as? Bool) ?? false) && (code.map { (200...299).contains($0) } ?? true)
            let msg = (json["message"] as? String) ?? (json["error"] as? String) ?? (ok ? "已归档" : "电脑端拒绝归档")
            DispatchQueue.main.async { completion?(ok, msg) }
        }.resumeGalleryDirect()
    }

    /// DSH-141: 删除单张图片（安全移入 _垃圾作品样本/_deleted_images/ 零丢失备份）
    public func deleteOnlineImage(workId: String, image: String, completion: ((Bool, String, [String]) -> Void)? = nil) {
        let baseUrl = resolveBaseUrl()
        guard let url = URL(string: "\(baseUrl)/api/online/delete-image") else {
            completion?(false, "URL 错误", [])
            return
        }
        let payload: [String: Any] = [
            "workId": workId,
            "image": image,
            "deviceName": DeviceIdentity.name
        ]
        guard let bodyData = try? JSONSerialization.data(withJSONObject: payload) else {
            completion?(false, "请求构造失败", [])
            return
        }
        let request = galleryRead(url, body: bodyData)

        session.dataTask(with: galleryTimedRequest(request)) { data, response, err in
            let code = (response as? HTTPURLResponse)?.statusCode
            if code == 403 {
                let msg = Self.parseFriendly403Message(data: data, defaultMessage: "请确认这台手机已获电脑相册「可读可写」授权")
                DispatchQueue.main.async { completion?(false, msg, []) }
                return
            }
            guard let data = data,
                  let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
                let fallback = code.map { "HTTP \($0)" } ?? (err?.localizedDescription ?? "请求失败")
                DispatchQueue.main.async { completion?(false, fallback, []) }
                return
            }
            let ok = ((json["ok"] as? Bool) ?? false) && (code.map { (200...299).contains($0) } ?? true)
            let msg = (json["message"] as? String) ?? (json["error"] as? String) ?? ""
            let remaining = (json["remainingImages"] as? [String]) ?? []
            DispatchQueue.main.async { completion?(ok, msg, remaining) }
        }.resumeGalleryDirect()
    }

    public func resetWork(workId: String, completion: ((Bool, String) -> Void)? = nil) {
        let baseUrl = resolveBaseUrl()
        guard let url = URL(string: "\(baseUrl)/api/online/reset-work") else {
            completion?(false, "URL 错误")
            return
        }
        guard let body = try? JSONSerialization.data(withJSONObject: ["workId": workId]) else {
            completion?(false, "重置请求格式无效")
            return
        }
        session.dataTask(with: galleryTimedRequest(galleryRead(url, body: body))) { data, response, err in
            let code = (response as? HTTPURLResponse)?.statusCode
            let json = data.flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] }
            if code == 403 {
                let friendly = Self.parseFriendly403Message(data: data, defaultMessage: "请在电脑相册的「设备权限」中批准这台手机，再重试重置")
                DispatchQueue.main.async { completion?(false, friendly) }
                return
            }
            guard let json = json else {
                DispatchQueue.main.async { completion?(false, err?.localizedDescription ?? "请求失败") }
                return
            }
            let ok = ((json["ok"] as? Bool) ?? false) && (code.map { (200...299).contains($0) } ?? true)
            let msg = (json["message"] as? String) ?? (json["error"] as? String) ?? (ok ? "已重置为待首发状态" : "重置失败")
            DispatchQueue.main.async { completion?(ok, msg) }
        }.resumeGalleryDirect()
    }

    /// 长按「复制路径」1.5 秒：在电脑端打开对应作品文件夹。
    public func openWorkFolder(workId: String, path: String = "", completion: ((Bool, String) -> Void)? = nil) {
        let baseUrl = resolveBaseUrl()
        guard let url = URL(string: "\(baseUrl)/api/online/open-work-folder") else {
            completion?(false, "URL 错误")
            return
        }
        guard let body = try? JSONSerialization.data(withJSONObject: [
            "workId": workId,
            "path": path
        ]) else {
            completion?(false, "请求格式无效")
            return
        }
        session.dataTask(with: galleryTimedRequest(galleryRead(url, body: body))) { data, response, err in
            let code = (response as? HTTPURLResponse)?.statusCode
            let json = data.flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] }
            if code == 403 {
                let friendly = Self.parseFriendly403Message(data: data, defaultMessage: "请先在电脑相册批准这台手机")
                DispatchQueue.main.async { completion?(false, friendly) }
                return
            }
            guard let json = json else {
                DispatchQueue.main.async { completion?(false, err?.localizedDescription ?? "请求失败") }
                return
            }
            let ok = ((json["ok"] as? Bool) ?? false) && (code.map { (200...299).contains($0) } ?? true)
            let msg = (json["message"] as? String) ?? (json["error"] as? String) ?? (ok ? "已在电脑打开文件夹" : "打开电脑文件夹失败")
            DispatchQueue.main.async { completion?(ok, msg) }
        }.resumeGalleryDirect()
    }

    // ==================================================================
    // 在线回收站（与安卓严格对齐）：已使用 / 已标记垃圾 双 Tab
    //   已使用    -> _已发送
    //   已标记垃圾 -> _垃圾作品（后续参考分析），永久保留
    // ==================================================================

    public struct OnlineRecycleResult {
        public let ok: Bool
        public let tab: String
        public let label: String
        public let total: Int
        public let sentCount: Int
        public let garbageCount: Int
        public let works: [OnlineWorkEntry]
    }

    /// 拉取在线回收站某个 Tab 的列表；counts 里同时带两个 Tab 的角标数字。
    public func fetchRecycle(tab: String, completion: @escaping (Result<OnlineRecycleResult, Error>) -> Void) {
        let baseUrl = resolveBaseUrl()
        let wantTab = tab.isEmpty ? "sent" : tab
        var components = URLComponents(string: "\(baseUrl)/api/online/recycle")
        components?.queryItems = [
            URLQueryItem(name: "tab", value: wantTab),
            URLQueryItem(name: "refresh", value: "1")
        ]
        guard let url = components?.url else {
            completion(.failure(NSError(domain: "OnlineGallery", code: -1,
                                        userInfo: [NSLocalizedDescriptionKey: "URL 构造失败"])))
            return
        }
        session.dataTask(with: galleryTimedRequest(galleryRead(url))) { data, response, error in
            if let error = error {
                DispatchQueue.main.async { completion(.failure(error)) }
                return
            }
            let statusCode = (response as? HTTPURLResponse)?.statusCode
            if statusCode == 403 {
                DispatchQueue.main.async { completion(.failure(Self.parse403Error(data: data))) }
                return
            }
            if let code = statusCode, !(200..<300).contains(code) {
                DispatchQueue.main.async {
                    completion(.failure(NSError(domain: "OnlineGallery", code: code,
                                                userInfo: [NSLocalizedDescriptionKey: "HTTP \(code)"])))
                }
                return
            }
            guard let data = data,
                  let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
                DispatchQueue.main.async {
                    completion(.failure(NSError(domain: "OnlineGallery", code: -2,
                                                userInfo: [NSLocalizedDescriptionKey: "响应解析失败"])))
                }
                return
            }
            var works: [OnlineWorkEntry] = []
            if let arr = json["works"] as? [[String: Any]] {
                for dict in arr {
                    if let entry = OnlineWorkEntry.from(dict: dict) { works.append(entry) }
                }
            }
            let counts = json["counts"] as? [String: Any]
            let result = OnlineRecycleResult(
                ok: (json["ok"] as? Bool) ?? false,
                tab: (json["tab"] as? String) ?? wantTab,
                label: (json["label"] as? String) ?? "",
                total: (json["total"] as? Int) ?? works.count,
                sentCount: (counts?["sent"] as? Int) ?? 0,
                garbageCount: (counts?["garbage"] as? Int) ?? 0,
                works: works
            )
            self.markBaseUrlGood(baseUrl)
            DispatchQueue.main.async { completion(.success(result)) }
        }.resumeGalleryDirect()
    }

    /// 回收站「恢复」：移回「已发送0次」+ 次数归零 + 撤销垃圾标记。
    public func restoreWork(workId: String, completion: ((Bool, String) -> Void)? = nil) {
        postWorkAction(path: "/api/online/restore",
                       payload: ["workId": workId, "device": UIDevice.current.model],
                       completion: completion)
    }

    /// 垃圾样本库备注：写入 quality_tag.json + manifest.json。
    public func remarkGarbage(workId: String, remark: String, completion: ((Bool, String) -> Void)? = nil) {
        postWorkAction(path: "/api/online/remark-garbage",
                       payload: ["workId": workId,
                                 "remark": remark,
                                 "device": UIDevice.current.model],
                       completion: completion)
    }

    private func postWorkAction(path: String,
                                payload: [String: Any],
                                completion: ((Bool, String) -> Void)?) {
        let baseUrl = resolveBaseUrl()
        guard let url = URL(string: "\(baseUrl)\(path)") else {
            completion?(false, "URL 错误")
            return
        }
        guard let bodyData = try? JSONSerialization.data(withJSONObject: payload) else {
            completion?(false, "请求格式无效")
            return
        }
        let request = galleryRead(url, body: bodyData)

        session.dataTask(with: galleryTimedRequest(request)) { data, response, err in
            let code = (response as? HTTPURLResponse)?.statusCode
            if code == 403 {
                let msg = Self.parseFriendly403Message(data: data, defaultMessage: "请确认这台手机已获电脑相册「可读可写」授权")
                DispatchQueue.main.async { completion?(false, msg) }
                return
            }
            guard let data = data,
                  let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
                let fallback = code.map { "HTTP \($0)" } ?? (err?.localizedDescription ?? "请求失败")
                DispatchQueue.main.async { completion?(false, fallback) }
                return
            }
            let ok = ((json["ok"] as? Bool) ?? false) && (code.map { (200...299).contains($0) } ?? true)
            let msg = (json["message"] as? String) ?? (json["error"] as? String) ?? ""
            DispatchQueue.main.async { completion?(ok, msg) }
        }.resumeGalleryDirect()
    }

    public func syncLiveMotionMode(_ mode: String) {
        let trimmed = mode.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return }
        let baseUrl = resolveBaseUrl()
        guard let url = URL(string: "\(baseUrl)/api/online/live-config") else { return }
        guard let bodyData = try? JSONSerialization.data(withJSONObject: ["mode": trimmed]) else { return }
        let request = galleryRead(url, body: bodyData)
        session.dataTask(with: galleryTimedRequest(request)) { _, _, _ in }.resumeGalleryDirect()
    }

    public struct LiveEngineStatusSnapshot {
        public let reachable: Bool
        public let zhipuReady: Bool
        public let zhipuMasked: String
        public let flowReady: Bool
        public let flowCredits: Int
        public let flowReason: String

        public static let offline = LiveEngineStatusSnapshot(
            reachable: false, zhipuReady: false, zhipuMasked: "",
            flowReady: false, flowCredits: 0, flowReason: "未连接电脑服务端"
        )
    }

    public func probeLiveEngineStatusSync(forceRefresh: Bool = false) -> LiveEngineStatusSnapshot {
        let baseUrl = resolveBaseUrl()
        let urlStr = "\(baseUrl)/api/online/live-engine-status" + (forceRefresh ? "?refresh=1" : "")
        guard let url = URL(string: urlStr) else { return .offline }
        var req = galleryRead(url)
        req.timeoutInterval = 35
        let sem = DispatchSemaphore(value: 0)
        var out: LiveEngineStatusSnapshot = .offline
        session.dataTask(with: galleryTimedRequest(req)) { data, _, _ in
            defer { sem.signal() }
            guard let data = data,
                  let root = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                  let engines = root["engines"] as? [String: Any] else { return }
            let zp = engines["zhipu"] as? [String: Any]
            let fl = engines["google_flow"] as? [String: Any]
            out = LiveEngineStatusSnapshot(
                reachable: true,
                zhipuReady: (zp?["ready"] as? Bool) ?? false,
                zhipuMasked: (zp?["keyMasked"] as? String) ?? "",
                flowReady: (fl?["ready"] as? Bool) ?? false,
                flowCredits: (fl?["credits"] as? Int) ?? 0,
                flowReason: (fl?["reason"] as? String) ?? ""
            )
        }.resumeGalleryDirect()
        _ = sem.wait(timeout: .now() + 36)
        return out
    }

    public func fetchLiveEngineStatus(forceRefresh: Bool = false, completion: @escaping (LiveEngineStatusSnapshot) -> Void) {
        DispatchQueue.global(qos: .utility).async { [weak self] in
            let snap = self?.probeLiveEngineStatusSync(forceRefresh: forceRefresh) ?? .offline
            DispatchQueue.main.async { completion(snap) }
        }
    }

    public func saveZhipuApiKey(_ apiKey: String, completion: @escaping (Result<LiveEngineStatusSnapshot, Error>) -> Void) {
        let baseUrl = resolveBaseUrl()
        guard let url = URL(string: "\(baseUrl)/api/online/live-engine-config") else {
            completion(.failure(NSError(domain: "OnlineGallery", code: -1, userInfo: [NSLocalizedDescriptionKey: "无效地址"])))
            return
        }
        guard let bodyData = try? JSONSerialization.data(withJSONObject: ["zhipuApiKey": apiKey.trimmingCharacters(in: .whitespacesAndNewlines)]) else {
            completion(.failure(NSError(domain: "OnlineGallery", code: -1, userInfo: [NSLocalizedDescriptionKey: "请求构造失败"])))
            return
        }
        var req = galleryRead(url, body: bodyData)
        req.timeoutInterval = 15
        session.dataTask(with: galleryTimedRequest(req)) { data, _, error in
            if let error = error {
                DispatchQueue.main.async { completion(.failure(error)) }
                return
            }
            guard let data = data,
                  let root = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                  (root["ok"] as? Bool) == true,
                  let engines = root["engines"] as? [String: Any] else {
                DispatchQueue.main.async {
                    completion(.failure(NSError(domain: "OnlineGallery", code: -2, userInfo: [NSLocalizedDescriptionKey: "保存失败"])))
                }
                return
            }
            let zp = engines["zhipu"] as? [String: Any]
            let fl = engines["google_flow"] as? [String: Any]
            let snap = LiveEngineStatusSnapshot(
                reachable: true,
                zhipuReady: (zp?["ready"] as? Bool) ?? false,
                zhipuMasked: (zp?["keyMasked"] as? String) ?? "",
                flowReady: (fl?["ready"] as? Bool) ?? false,
                flowCredits: (fl?["credits"] as? Int) ?? 0,
                flowReason: (fl?["reason"] as? String) ?? ""
            )
            DispatchQueue.main.async { completion(.success(snap)) }
        }.resumeGalleryDirect()
    }

    func requestPcAiLiveConvertSync(
        imageData: Data,
        fileName: String,
        preference: LiveEnginePreference,
        mode: String,
        duration: Double
    ) -> Data? {
        guard preference != .localOnly, !imageData.isEmpty else { return nil }
        let baseUrl = resolveBaseUrl()
        guard let url = URL(string: "\(baseUrl)/api/online/live-generate") else { return nil }
        let body: [String: Any] = [
            "engine": preference.rawValue,
            "imageBase64": imageData.base64EncodedString(),
            "name": fileName,
            "mode": mode,
            "duration": duration
        ]
        guard let bodyData = try? JSONSerialization.data(withJSONObject: body) else { return nil }
        var req = galleryRead(url, body: bodyData)
        req.timeoutInterval = 185
        let sem = DispatchSemaphore(value: 0)
        var mp4Out: Data?
        fullImageSession.dataTask(with: galleryTimedRequest(req)) { data, _, _ in
            defer { sem.signal() }
            guard let data = data,
                  let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                  (json["ok"] as? Bool) == true,
                  let b64 = json["mp4Base64"] as? String else { return }
            mp4Out = Data(base64Encoded: b64)
        }.resumeGalleryDirect()
        _ = sem.wait(timeout: .now() + 190)
        return mp4Out
    }

    public func reportTransferStats(channel: String, bytes: Int, objects: Int) {
        let baseUrl = resolveBaseUrl()
        guard let url = URL(string: "\(baseUrl)/api/online/transfer-stats/report") else { return }
        let payload: [String: Any] = [
            "deviceId": DeviceIdentity.id,
            "deviceName": DeviceIdentity.name,
            "channel": channel,
            "bytes": max(0, bytes),
            "objects": max(0, objects)
        ]
        guard let body = try? JSONSerialization.data(withJSONObject: payload) else { return }
        var req = galleryRead(url, body: body)
        req.timeoutInterval = 4
        session.dataTask(with: galleryTimedRequest(req)) { _, _, _ in }.resumeGalleryDirect()
    }

    public func fetchPcTransferStats(completion: @escaping ([String: Any]?) -> Void) {
        let baseUrl = resolveBaseUrl()
        guard let url = URL(string: "\(baseUrl)/api/online/transfer-stats") else {
            DispatchQueue.main.async { completion(nil) }
            return
        }
        var req = galleryRead(url)
        req.timeoutInterval = 6
        session.dataTask(with: galleryTimedRequest(req)) { data, response, _ in
            guard let data = data,
                  let status = (response as? HTTPURLResponse)?.statusCode, (200..<300).contains(status),
                  let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
                DispatchQueue.main.async { completion(nil) }
                return
            }
            DispatchQueue.main.async { completion(obj) }
        }.resumeGalleryDirect()
    }

    // MARK: - T15 对比参考相似度（只读提示）

    public func fetchCompareSimilarity(workId: String, completion: @escaping ([String: Any]?) -> Void) {
        let baseUrl = resolveBaseUrl()
        var components = URLComponents(string: "\(baseUrl)/api/online/compare-similarity")
        components?.queryItems = [URLQueryItem(name: "id", value: workId)]
        guard let url = components?.url else {
            DispatchQueue.main.async { completion(nil) }
            return
        }
        var req = galleryRead(url)
        req.timeoutInterval = 15
        session.dataTask(with: galleryTimedRequest(req)) { data, response, _ in
            guard let data = data,
                  let status = (response as? HTTPURLResponse)?.statusCode, (200..<300).contains(status),
                  let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
                DispatchQueue.main.async { completion(nil) }
                return
            }
            DispatchQueue.main.async { completion(obj) }
        }.resumeGalleryDirect()
    }

    // MARK: - T16 手机端 AI 对话改图与确认替换

    public func importLocalAiEditImage(
        image: UIImage,
        filename: String,
        title: String,
        deviceName: String,
        completion: @escaping ([String: Any]?, String?) -> Void
    ) {
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            guard let self = self else { return }
            let maxSide: CGFloat = 1600
            let w = image.size.width
            let h = image.size.height
            let scale = min(1.0, maxSide / max(1.0, max(w, h)))
            let targetSize = CGSize(width: max(1, (w * scale).rounded()), height: max(1, (h * scale).rounded()))
            let format = UIGraphicsImageRendererFormat()
            format.scale = 1.0
            let scaled = UIGraphicsImageRenderer(size: targetSize, format: format).image { _ in
                image.draw(in: CGRect(origin: .zero, size: targetSize))
            }
            guard let jpegData = scaled.jpegData(compressionQuality: 0.88) else {
                DispatchQueue.main.async { completion(nil, "图片编码失败") }
                return
            }
            let baseUrl = self.resolveBaseUrl()
            let payload: [String: Any] = [
                "imageBase64": jpegData.base64EncodedString(),
                "filename": filename.isEmpty ? "local.jpg" : filename,
                "title": title.isEmpty ? "本地照片" : title,
                "device": deviceName
            ]
            guard let url = URL(string: "\(baseUrl)/api/online/ai-edit/import-local"),
                  let bodyData = try? JSONSerialization.data(withJSONObject: payload) else {
                DispatchQueue.main.async { completion(nil, "请求参数无效") }
                return
            }
            var req = self.galleryRead(url, body: bodyData)
            req.timeoutInterval = 20
            self.session.dataTask(with: galleryTimedRequest(req)) { data, response, err in
                let code = (response as? HTTPURLResponse)?.statusCode
                if code == 403 {
                    let msg = Self.parseFriendly403Message(data: data, defaultMessage: "需在电脑相册「设备权限」批准本机为「可读可写」后重试")
                    DispatchQueue.main.async { completion(nil, msg) }
                    return
                }
                guard let data = data,
                      let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
                    let fallback = code.map { "HTTP \($0)" } ?? (err?.localizedDescription ?? "无法连接电脑局域网服务（请确认电脑相册已启动且在同一 Wi-Fi）")
                    DispatchQueue.main.async { completion(nil, fallback) }
                    return
                }
                let ok = ((json["ok"] as? Bool) ?? false) && (code.map { (200...299).contains($0) } ?? true)
                let errMsg = ok ? nil : ((json["message"] as? String) ?? (json["error"] as? String) ?? "上传失败")
                DispatchQueue.main.async { completion(ok ? json : nil, errMsg) }
            }.resumeGalleryDirect()
        }
    }

    public func fetchAiEditPresets(completion: @escaping ([String: Any]?) -> Void) {
        fetchAiEditPresetsAttempt(allowRecover: true, completion: completion)
    }

    public func fetchAiEditPresetsResult(completion: @escaping ([String: Any]?, String?) -> Void) {
        fetchAiEditPresetsAttempt(allowRecover: true, resultCompletion: completion)
    }

    private func fetchAiEditPresetsAttempt(
        allowRecover: Bool,
        completion: (([String: Any]?) -> Void)? = nil,
        resultCompletion: (([String: Any]?, String?) -> Void)? = nil
    ) {
        let baseUrl = resolveBaseUrl()
        guard let url = URL(string: "\(baseUrl)/api/online/ai-edit/presets") else {
            DispatchQueue.main.async {
                completion?(nil)
                resultCompletion?(nil, "地址无效")
            }
            return
        }
        var req = galleryRead(url)
        req.timeoutInterval = 8
        session.dataTask(with: galleryTimedRequest(req)) { [weak self] data, response, err in
            guard let self = self else { return }
            let status = (response as? HTTPURLResponse)?.statusCode
            if status == 403 {
                let msg = Self.parseFriendly403Message(data: data, defaultMessage: "需在电脑相册「设备权限」批准本机为「可读可写」后重试")
                DispatchQueue.main.async {
                    completion?(nil)
                    resultCompletion?(nil, msg)
                }
                return
            }
            if let data = data,
               let st = status, (200..<300).contains(st),
               let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any] {
                DispatchQueue.main.async {
                    completion?(obj)
                    resultCompletion?(obj, nil)
                }
                return
            }
            if allowRecover {
                self.recoverDirectBaseUrl(excluding: baseUrl) { [weak self] newBase in
                    if newBase != nil {
                        self?.fetchAiEditPresetsAttempt(allowRecover: false, completion: completion, resultCompletion: resultCompletion)
                    } else {
                        let fallback = err?.localizedDescription ?? "无法连接电脑改图服务（请确认电脑在同一 Wi-Fi）"
                        DispatchQueue.main.async {
                            completion?(nil)
                            resultCompletion?(nil, fallback)
                        }
                    }
                }
                return
            }
            let fallback = status.map { "HTTP \($0)" } ?? (err?.localizedDescription ?? "无法连接电脑改图服务（请确认电脑在同一 Wi-Fi）")
            DispatchQueue.main.async {
                completion?(nil)
                resultCompletion?(nil, fallback)
            }
        }.resumeGalleryDirect()
    }

    public func saveAiEditPresets(payload: [String: Any], completion: @escaping ([String: Any]?, String?) -> Void) {
        let baseUrl = resolveBaseUrl()
        guard let url = URL(string: "\(baseUrl)/api/online/ai-edit/presets"),
              let bodyData = try? JSONSerialization.data(withJSONObject: payload) else {
            DispatchQueue.main.async { completion(nil, "预设请求格式无效") }
            return
        }
        var req = galleryRead(url, body: bodyData)
        req.timeoutInterval = 12
        session.dataTask(with: galleryTimedRequest(req)) { data, response, err in
            let code = (response as? HTTPURLResponse)?.statusCode
            if code == 403 {
                let msg = Self.parseFriendly403Message(data: data, defaultMessage: "需在电脑相册「设备权限」批准本机为「可读可写」后重试")
                DispatchQueue.main.async { completion(nil, msg) }
                return
            }
            guard let data = data,
                  let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
                let fallback = code.map { "HTTP \($0)" } ?? (err?.localizedDescription ?? "请求失败")
                DispatchQueue.main.async { completion(nil, fallback) }
                return
            }
            let ok = ((json["ok"] as? Bool) ?? false) && (code.map { (200...299).contains($0) } ?? true)
            let errMsg = ok ? nil : ((json["message"] as? String) ?? (json["error"] as? String) ?? "保存失败")
            DispatchQueue.main.async { completion(ok ? json : nil, errMsg) }
        }.resumeGalleryDirect()
    }

    public func fetchAiEditSession(workId: String, pageIndex: Int, completion: @escaping ([String: Any]?) -> Void) {
        let baseUrl = resolveBaseUrl()
        var components = URLComponents(string: "\(baseUrl)/api/online/ai-edit/session")
        components?.queryItems = [
            URLQueryItem(name: "workId", value: workId),
            URLQueryItem(name: "page", value: String(pageIndex))
        ]
        guard let url = components?.url else {
            DispatchQueue.main.async { completion(nil) }
            return
        }
        var req = galleryRead(url)
        req.timeoutInterval = 15
        session.dataTask(with: galleryTimedRequest(req)) { data, response, _ in
            guard let data = data,
                  let status = (response as? HTTPURLResponse)?.statusCode, (200..<300).contains(status),
                  let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
                DispatchQueue.main.async { completion(nil) }
                return
            }
            DispatchQueue.main.async { completion(obj) }
        }.resumeGalleryDirect()
    }

    public func startAiEditGenerate(
        workId: String,
        pageIndex: Int,
        prompt: String,
        baseCandidateId: String?,
        deviceName: String,
        completion: @escaping ([String: Any]?, String?) -> Void
    ) {
        let baseUrl = resolveBaseUrl()
        var payload: [String: Any] = [
            "workId": workId,
            "page": pageIndex,
            "prompt": prompt,
            "device": deviceName
        ]
        if let baseId = baseCandidateId, !baseId.isEmpty {
            payload["baseCandidateId"] = baseId
        }
        guard let url = URL(string: "\(baseUrl)/api/online/ai-edit/generate"),
              let bodyData = try? JSONSerialization.data(withJSONObject: payload) else {
            DispatchQueue.main.async { completion(nil, "生成请求格式无效") }
            return
        }
        var req = galleryRead(url, body: bodyData)
        req.timeoutInterval = 20
        session.dataTask(with: galleryTimedRequest(req)) { data, response, err in
            let code = (response as? HTTPURLResponse)?.statusCode
            if code == 403 {
                let msg = Self.parseFriendly403Message(data: data, defaultMessage: "需在电脑相册「设备权限」批准本机为「可读可写」后重试")
                DispatchQueue.main.async { completion(nil, msg) }
                return
            }
            guard let data = data,
                  let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
                let fallback = code.map { "HTTP \($0)" } ?? (err?.localizedDescription ?? "请求失败")
                DispatchQueue.main.async { completion(nil, fallback) }
                return
            }
            let ok = ((json["ok"] as? Bool) ?? true) && (code.map { (200...299).contains($0) } ?? true)
            let errMsg = ok ? nil : ((json["message"] as? String) ?? (json["error"] as? String) ?? "提交失败")
            DispatchQueue.main.async { completion(ok ? json : nil, errMsg) }
        }.resumeGalleryDirect()
    }

    public func pollAiEditTask(taskId: String, completion: @escaping ([String: Any]?) -> Void) {
        let baseUrl = resolveBaseUrl()
        var components = URLComponents(string: "\(baseUrl)/api/online/ai-edit/task")
        components?.queryItems = [URLQueryItem(name: "taskId", value: taskId)]
        guard let url = components?.url else {
            DispatchQueue.main.async { completion(nil) }
            return
        }
        var req = galleryRead(url)
        req.timeoutInterval = 10
        session.dataTask(with: galleryTimedRequest(req)) { data, response, _ in
            guard let data = data,
                  let status = (response as? HTTPURLResponse)?.statusCode, (200..<300).contains(status),
                  let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
                DispatchQueue.main.async { completion(nil) }
                return
            }
            DispatchQueue.main.async { completion(obj) }
        }.resumeGalleryDirect()
    }

    public func confirmAiEditReplace(
        workId: String,
        pageIndex: Int,
        candidateId: String,
        expectedBaseFile: String,
        deviceName: String,
        completion: @escaping ([String: Any]?, String?) -> Void
    ) {
        let baseUrl = resolveBaseUrl()
        var payload: [String: Any] = [
            "workId": workId,
            "page": pageIndex,
            "candidateId": candidateId,
            "device": deviceName
        ]
        if !expectedBaseFile.isEmpty {
            payload["expectedBaseFile"] = expectedBaseFile
        }
        guard let url = URL(string: "\(baseUrl)/api/online/ai-edit/confirm"),
              let bodyData = try? JSONSerialization.data(withJSONObject: payload) else {
            DispatchQueue.main.async { completion(nil, "确认替换格式无效") }
            return
        }
        var req = galleryRead(url, body: bodyData)
        req.timeoutInterval = 20
        session.dataTask(with: galleryTimedRequest(req)) { data, response, err in
            let code = (response as? HTTPURLResponse)?.statusCode
            if code == 403 {
                let msg = Self.parseFriendly403Message(data: data, defaultMessage: "需在电脑相册「设备权限」批准本机为「可读可写」后重试")
                DispatchQueue.main.async { completion(nil, msg) }
                return
            }
            guard let data = data,
                  let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
                let fallback = code.map { "HTTP \($0)" } ?? (err?.localizedDescription ?? "请求失败")
                DispatchQueue.main.async { completion(nil, fallback) }
                return
            }
            let ok = ((json["ok"] as? Bool) ?? false) && (code.map { (200...299).contains($0) } ?? true)
            let errMsg = ok ? nil : ((json["message"] as? String) ?? (json["error"] as? String) ?? "确认替换失败")
            DispatchQueue.main.async { completion(ok ? json : nil, errMsg) }
        }.resumeGalleryDirect()
    }

    public func loadAiEditCandidateImage(sessionId: String, candidateId: String, completion: @escaping (UIImage?) -> Void) {
        let baseUrl = resolveBaseUrl()
        var components = URLComponents(string: "\(baseUrl)/api/online/ai-edit/candidate")
        components?.queryItems = [
            URLQueryItem(name: "sessionId", value: sessionId),
            URLQueryItem(name: "candidateId", value: candidateId)
        ]
        guard let url = components?.url else {
            DispatchQueue.main.async { completion(nil) }
            return
        }
        var req = galleryRead(url)
        req.timeoutInterval = 20
        session.dataTask(with: galleryTimedRequest(req)) { data, response, _ in
            guard let data = data,
                  let status = (response as? HTTPURLResponse)?.statusCode, (200..<300).contains(status),
                  let image = UIImage(data: data) else {
                DispatchQueue.main.async { completion(nil) }
                return
            }
            DispatchQueue.main.async { completion(image) }
        }.resumeGalleryDirect()
    }

    public func clearMemoryImageCache() {
        imageCache.removeAllObjects()
    }

    public func invalidateImageCache(workId: String, imagePath: String) {
        let prefix = workId.isEmpty ? "" : "\(workId)_"
        for suffix in ["thumb", "full"] {
            let cacheKey = "\(prefix)\(imagePath)_\(suffix)" as NSString
            imageCache.removeObject(forKey: cacheKey)
            let safeFileName = cacheKey
                .replacingOccurrences(of: "/", with: "_")
                .replacingOccurrences(of: "\\", with: "_")
                .replacingOccurrences(of: ":", with: "_")
            let diskURL = diskCacheURL.appendingPathComponent("\(safeFileName).jpg")
            try? fileManager.removeItem(at: diskURL)
        }
    }
}

private extension URLSessionTask {
    func resumeGalleryDirect() { GalleryDirectGate.shared.start(self) }
}

private final class GalleryDirectGate {
    static let shared = GalleryDirectGate()
    private let lock = NSLock()
    private let tasks = NSHashTable<URLSessionTask>.weakObjects()
    private var observer: NSObjectProtocol?

    private init() {
        observer = NotificationCenter.default.addObserver(forName: TransferChannelPreferences.didChange,
            object: nil, queue: nil) { [weak self] notification in
            guard let channel = notification.object as? TransferChannel,
                  !TransferChannelPreferences.isEnabled(channel) else { return }
            self?.cancel(channel)
        }
    }

    private func channel(for task: URLSessionTask) -> TransferChannel? {
        guard let url = task.originalRequest?.url else { return nil }
        return galleryChannel(for: url)
    }

    func start(_ task: URLSessionTask) {
        lock.lock()
        defer { lock.unlock() }
        guard let channel = channel(for: task), TransferChannelPreferences.isEnabled(channel) else {
            task.cancel()
            return
        }
        tasks.add(task)
        task.resume()
    }

    private func cancel(_ channel: TransferChannel) {
        lock.lock()
        defer { lock.unlock() }
        for task in tasks.allObjects where self.channel(for: task) == channel {
            task.cancel()
        }
    }
}

private func galleryChannel(for url: URL) -> TransferChannel {
    TransferUsageHistory.albumChannel(for: url) == .usb ? .usb : .lan
}

private func galleryTimedRequest(_ request: URLRequest) -> URLRequest {
    guard let url = request.url,
          let timeout = TransferChannelPreferences.configuredTimeout(for: galleryChannel(for: url)) else { return request }
    var result = request
    result.timeoutInterval = timeout
    return result
}
