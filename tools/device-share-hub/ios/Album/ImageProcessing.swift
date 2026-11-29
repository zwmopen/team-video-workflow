import Foundation
import UIKit

enum ImageProcessing {
    private static let defaults = UserDefaults.standard
    private static let settingsKey = "imageProcessing.v1"
    private static let lock = NSLock()
    static let operators: [(String, String)] = [
        ("exposure", "曝光"), ("white_balance", "白平衡"), ("crf", "色调曲线"),
        ("texture", "纹理"), ("edges", "边缘"), ("denoise", "降噪"), ("sharpen", "锐化"),
        ("sensor", "传感器拟真"), ("vignette", "镜头暗角"), ("lens", "镜头畸变与色散"),
        ("luma_frequency", "亮度频域")
    ]

    struct Settings {
        var enabled = false
        var strength = 45
        var keepLocation = true
        var selected: [String] = ["exposure", "crf"]
        var readNoise = 8
        var frequencyGain = 8
        var active: Bool { enabled && strength > 0 && !selected.isEmpty }
    }

    static var settings: Settings {
        get {
            let saved = defaults.dictionary(forKey: settingsKey) ?? [:]
            return Settings(enabled: saved["enabled"] as? Bool ?? false,
                            strength: saved["strength"] as? Int ?? 45,
                            keepLocation: saved["keepLocation"] as? Bool ?? true,
                            selected: saved["selected"] as? [String] ?? ["exposure", "crf"],
                            readNoise: saved["readNoise"] as? Int ?? 8,
                            frequencyGain: saved["frequencyGain"] as? Int ?? 8)
        }
        set {
            defaults.set(["enabled": newValue.enabled, "strength": newValue.strength,
                          "keepLocation": newValue.keepLocation, "selected": newValue.selected,
                          "readNoise": newValue.readNoise, "frequencyGain": newValue.frequencyGain], forKey: settingsKey)
        }
    }

    static func prepare(_ source: URL, using options: Settings) throws -> URL {
        guard options.active else { return source }
        guard !source.lastPathComponent.lowercased().hasSuffix(".live.jpg") else { return source }
        lock.lock()
        defer { lock.unlock() }
        let fileLimit = 12 * 1024 * 1024
        let manager = FileManager.default
        let size = try source.resourceValues(forKeys: [.fileSizeKey]).fileSize ?? 0
        guard size > 0, size <= fileLimit else { throw failure("图片超出手机加工大小限制") }
        let input = try Data(contentsOf: source, options: [.mappedIfSafe])
        guard input.count <= fileLimit else { throw failure("图片超出手机加工大小限制") }
        let stages: [[String: Any]] = operators.compactMap { pair in
            let (id, _) = pair
            guard options.selected.contains(id) else { return nil }
            var op: [String: Any] = ["id": id, "amount": id == "exposure" ? 8 : 12]
            if id == "white_balance" { op["red"] = 104; op["blue"] = 96 }
            if id == "sensor" { op["readNoise"] = options.readNoise }
            if id == "lens" { op["radial"] = 5; op["dispersion"] = 3 }
            if id == "luma_frequency" { op["gain"] = options.frequencyGain }
            return op
        }
        let recipe = try JSONSerialization.data(withJSONObject: [
            "pipelineVersion": "1.1.0", "presetSchemaVersion": 1, "seed": 18031, "format": "png",
            "metadata": "preserve", "preserveSourceLocation": options.keepLocation,
            "strength": options.strength, "operators": stages
        ], options: [.sortedKeys])
        let preset = String(decoding: recipe, as: UTF8.self)
        var result = ipc_result()
        var limits = ipc_limits(max_pixels: 13_000_000, timeout_ms: 25_000, is_cancelled: nil, context: nil)
        defer { ipc_release_result(&result) }
        let status = preset.withCString { json in
            input.withUnsafeBytes { (buffer: UnsafeRawBufferPointer) in
                ipc_process(buffer.bindMemory(to: UInt8.self).baseAddress, buffer.count, json, &limits, &result)
            }
        }
        guard status == IPC_OK, let data = result.data, let manifestPointer = result.manifest_json else {
            throw failure(status == IPC_TIMEOUT ? "图片加工超时" : "图片格式或配置超出当前加工能力")
        }
        let manifestData = Data(String(cString: manifestPointer).utf8)
        guard let manifest = try JSONSerialization.jsonObject(with: manifestData) as? [String: Any],
              let outputHash = manifest["outputSha256"] as? String,
              let sourceHash = manifest["sourceSha256"] as? String else { throw failure("图片加工校验失败") }
        guard try SHA256.fileHex(source) == sourceHash else { throw failure("原图在加工期间发生变动") }
        let root = try manager.url(for: .cachesDirectory, in: .userDomainMask, appropriateFor: nil, create: true)
            .appendingPathComponent("image-processing-v1", isDirectory: true)
        try manager.createDirectory(at: root, withIntermediateDirectories: true)
        let target = root.appendingPathComponent(outputHash + ".png")
        if manager.fileExists(atPath: target.path) {
            try manager.setAttributes([.modificationDate: Date()], ofItemAtPath: target.path)
            return target
        }
        let keys: [URLResourceKey] = [.fileSizeKey, .contentModificationDateKey]
        let files = try manager.contentsOfDirectory(at: root, includingPropertiesForKeys: keys)
        let entries = try files.map { file -> (URL, Int, Date) in
            let values = try file.resourceValues(forKeys: Set(keys))
            return (file, values.fileSize ?? 0, values.contentModificationDate ?? .distantPast)
        }.sorted { $0.2 < $1.2 }
        var total = result.size + entries.reduce(0) { $0 + $1.1 }
        for entry in entries where total > 500_000_000 {
            try manager.removeItem(at: entry.0)
            total -= entry.1
        }
        guard total <= 500_000_000 else { throw failure("加工缓存空间不足") }
        try Data(bytes: data, count: result.size).write(to: target, options: .atomic)
        return target
    }

    static func prepare(_ data: Data, using options: Settings) throws -> Data {
        guard options.active else { return data }
        guard data.count <= 12 * 1024 * 1024 else { throw failure("图片超出手机加工大小限制") }
        let temporary = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString + ".image")
        defer { try? FileManager.default.removeItem(at: temporary) }
        try data.write(to: temporary)
        let output = try prepare(temporary, using: options)
        return try Data(contentsOf: output, options: [.mappedIfSafe])
    }

    private static func failure(_ message: String) -> NSError {
        return NSError(domain: "ImageProcessing", code: 1, userInfo: [NSLocalizedDescriptionKey: message])
    }
}
