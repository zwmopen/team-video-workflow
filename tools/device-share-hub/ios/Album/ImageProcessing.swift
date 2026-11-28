import Foundation
import UIKit

enum ImageProcessing {
    private static let defaults = UserDefaults.standard
    private static let settingsKey = "imageProcessing.v1"
    private static let lock = NSLock()
    private static let operators: [(String, String)] = [
        ("exposure", "曝光"), ("white_balance", "白平衡"), ("crf", "色调曲线"),
        ("texture", "纹理"), ("edges", "边缘"), ("denoise", "降噪"), ("sharpen", "锐化"),
        ("sensor", "传感器拟真"), ("vignette", "镜头暗角"), ("lens", "镜头畸变与色散"),
        ("luma_frequency", "亮度频域")
    ]

    struct Settings {
        var enabled = false
        var strength = 45
        var strip = false
        var selected: [String] = ["exposure", "crf"]
        var active: Bool { enabled && strength > 0 }
    }

    static var settings: Settings {
        get {
            let saved = defaults.dictionary(forKey: settingsKey) ?? [:]
            return Settings(enabled: saved["enabled"] as? Bool ?? false,
                            strength: saved["strength"] as? Int ?? 45,
                            strip: saved["strip"] as? Bool ?? false,
                            selected: saved["selected"] as? [String] ?? ["exposure", "crf"])
        }
        set {
            defaults.set(["enabled": newValue.enabled, "strength": newValue.strength,
                          "strip": newValue.strip, "selected": newValue.selected], forKey: settingsKey)
        }
    }

    static func configure(from controller: UIViewController, updated: @escaping () -> Void) {
        let current = settings
        let menu = UIAlertController(title: "图片加工", message: "当前强度 \(current.strength)%", preferredStyle: .alert)
        menu.addAction(UIAlertAction(title: "加工强度", style: .default) { _ in
            let prompt = UIAlertController(title: "加工强度", message: "输入 0–100", preferredStyle: .alert)
            prompt.addTextField { $0.keyboardType = .numberPad; $0.text = String(current.strength) }
            prompt.addAction(UIAlertAction(title: "取消", style: .cancel))
            prompt.addAction(UIAlertAction(title: "保存", style: .default) { _ in
                if let value = Int(prompt.textFields?.first?.text ?? ""), (0...100).contains(value) {
                    settings.strength = value
                    updated()
                }
            })
            controller.present(prompt, animated: true)
        })
        menu.addAction(UIAlertAction(title: (current.strip ? "✓ " : "") + "剥离元数据", style: .default) { _ in
            settings.strip.toggle()
            updated()
        })
        menu.addAction(UIAlertAction(title: "算子开关", style: .default) { _ in
            let choices = UIAlertController(title: "算子开关", message: nil, preferredStyle: .alert)
            for (id, title) in operators {
                let checked = settings.selected.contains(id)
                choices.addAction(UIAlertAction(title: (checked ? "✓ " : "") + title, style: .default) { _ in
                    if checked { settings.selected.removeAll { $0 == id } }
                    else { settings.selected.append(id) }
                    updated()
                })
            }
            choices.addAction(UIAlertAction(title: "完成", style: .cancel))
            controller.present(choices, animated: true)
        })
        menu.addAction(UIAlertAction(title: "关闭", style: .cancel))
        controller.present(menu, animated: true)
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
            if id == "lens" { op["radial"] = 5; op["dispersion"] = 3 }
            return op
        }
        let recipe = try JSONSerialization.data(withJSONObject: [
            "pipelineVersion": "1.0.0", "presetSchemaVersion": 1, "seed": 18031, "format": "png",
            "metadata": options.strip ? "strip" : "preserve", "strength": options.strength, "operators": stages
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
