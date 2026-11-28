import UIKit

final class ProcessingSettingsView: UIViewController {
    private var draft = ImageProcessing.settings
    private let rows = UIStackView()
    private let processed = UIImageView()
    private let feedback = UILabel()
    private let previewButton = UIButton(type: .system)

    override func viewDidLoad() {
        super.viewDidLoad()
        title = "图片加工"
        view.backgroundColor = AppColors.background
        navigationItem.leftBarButtonItem = UIBarButtonItem(barButtonSystemItem: .cancel, target: self, action: #selector(cancel))
        navigationItem.rightBarButtonItem = UIBarButtonItem(barButtonSystemItem: .save, target: self, action: #selector(save))

        let scroll = UIScrollView()
        rows.axis = .vertical
        rows.spacing = 8
        scroll.translatesAutoresizingMaskIntoConstraints = false
        rows.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(scroll)
        scroll.addSubview(rows)
        let safe = view.safeAreaLayoutGuide
        NSLayoutConstraint.activate([
            scroll.leadingAnchor.constraint(equalTo: safe.leadingAnchor),
            scroll.trailingAnchor.constraint(equalTo: safe.trailingAnchor),
            scroll.topAnchor.constraint(equalTo: safe.topAnchor),
            scroll.bottomAnchor.constraint(equalTo: safe.bottomAnchor),
            rows.topAnchor.constraint(equalTo: scroll.contentLayoutGuide.topAnchor, constant: 12),
            rows.bottomAnchor.constraint(equalTo: scroll.contentLayoutGuide.bottomAnchor, constant: -16),
            rows.leadingAnchor.constraint(equalTo: scroll.contentLayoutGuide.leadingAnchor, constant: 16),
            rows.trailingAnchor.constraint(equalTo: scroll.contentLayoutGuide.trailingAnchor, constant: -16),
            rows.widthAnchor.constraint(equalTo: scroll.frameLayoutGuide.widthAnchor, constant: -32)
        ])
        addSwitch("分享时加工图片", draft.enabled, tag: -2)
        addSlider("加工强度", value: draft.strength, min: 0, max: 100, tag: 0)
        let groups = [(0..<3, "色彩和亮度"), (3..<7, "画面细节"), (7..<11, "镜头和成像效果")]
        for (indices, heading) in groups {
            rows.addArrangedSubview(text(heading, .headline))
            for i in indices {
                let (id, label) = ImageProcessing.operators[i]
                addSwitch(label, draft.selected.contains(id), tag: i)
            }
        }
        rows.addArrangedSubview(text("高级设置", .headline))
        addSwitch("保留原有拍摄地点", draft.keepLocation, tag: -1)
        addSlider("传感器噪点", value: draft.readNoise, min: 0, max: 100, tag: 1)
        addSlider("亮度细节调整", value: draft.frequencyGain, min: -40, max: 40, tag: 2)
        rows.addArrangedSubview(text("效果预览", .headline))
        let source = UIImageView(image: Self.sample())
        for (name, image) in [("示例原图", source), ("加工结果", processed)] {
            rows.addArrangedSubview(text(name, .subheadline))
            image.heightAnchor.constraint(equalToConstant: 126).isActive = true
            image.contentMode = .scaleAspectFit
            image.accessibilityLabel = name
            rows.addArrangedSubview(image)
        }
        previewButton.setTitle("预览当前设置", for: .normal)
        previewButton.addTarget(self, action: #selector(preview), for: .touchUpInside)
        rows.addArrangedSubview(previewButton)
        feedback.textColor = AppColors.secondaryText
        feedback.numberOfLines = 0
        rows.addArrangedSubview(feedback)
    }

    private func text(_ value: String, _ style: UIFont.TextStyle) -> UILabel {
        let label = UILabel()
        label.text = value
        label.numberOfLines = 0
        label.textColor = AppColors.text
        label.font = UIFont.preferredFont(forTextStyle: style)
        label.adjustsFontForContentSizeCategory = true
        return label
    }

    private func addSwitch(_ name: String, _ isOn: Bool, tag: Int) {
        let control = UISwitch()
        control.tag = tag
        control.isOn = isOn
        control.accessibilityLabel = name
        control.addTarget(self, action: #selector(switchChanged(_:)), for: .valueChanged)
        let row = UIStackView(arrangedSubviews: [text(name, .body), control])
        row.spacing = 8
        row.alignment = .center
        row.heightAnchor.constraint(greaterThanOrEqualToConstant: 44).isActive = true
        rows.addArrangedSubview(row)
    }

    private func addSlider(_ name: String, value: Int, min: Int, max: Int, tag: Int) {
        rows.addArrangedSubview(text(name, .body))
        let slider = UISlider()
        slider.tag = tag
        slider.minimumValue = Float(min)
        slider.maximumValue = Float(max)
        slider.value = Float(value)
        slider.accessibilityLabel = name
        slider.accessibilityValue = String(value)
        slider.addTarget(self, action: #selector(slide(_:)), for: .valueChanged)
        rows.addArrangedSubview(slider)
    }

    @objc private func switchChanged(_ source: UISwitch) {
        switch source.tag {
        case -2: draft.enabled = source.isOn
        case -1: draft.keepLocation = source.isOn
        default:
            let id = ImageProcessing.operators[source.tag].0
            draft.selected.removeAll { $0 == id }
            if source.isOn { draft.selected.append(id) }
        }
    }

    @objc private func slide(_ source: UISlider) {
        let value = Int(source.value.rounded())
        source.accessibilityValue = String(value)
        if source.tag == 0 { draft.strength = value }
        if source.tag == 1 { draft.readNoise = value }
        if source.tag == 2 { draft.frequencyGain = value }
    }

    @objc private func preview() {
        guard let sample = Self.sample().pngData() else { return }
        var options = draft
        options.enabled = true
        let frozen = options
        previewButton.isEnabled = false
        feedback.text = "正在生成预览…"
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            let output = (try? ImageProcessing.prepare(sample, using: frozen)).flatMap { UIImage(data: $0) }
            DispatchQueue.main.async {
                self?.processed.image = output
                self?.feedback.text = output == nil ? "预览失败，请重试" : "预览已更新，保存后应用于分享"
                self?.previewButton.isEnabled = true
            }
        }
    }

    private static func sample() -> UIImage {
        let format = UIGraphicsImageRendererFormat()
        format.scale = 1
        return UIGraphicsImageRenderer(size: CGSize(width: 480, height: 260), format: format).image { context in
            UIColor(red: 0.23, green: 0.37, blue: 0.51, alpha: 1).setFill()
            context.fill(CGRect(x: 0, y: 0, width: 480, height: 260))
            UIColor(red: 0.90, green: 0.73, blue: 0.45, alpha: 1).setFill()
            context.cgContext.fillEllipse(in: CGRect(x: 175, y: 38, width: 136, height: 136))
            UIColor(red: 0.82, green: 0.89, blue: 0.87, alpha: 1).setFill()
            for x in stride(from: 28, to: 440, by: 7) { context.fill(CGRect(x: x, y: 184, width: 2, height: 38)) }
        }
    }

    @objc private func cancel() { dismiss(animated: true) }
    @objc private func save() {
        ImageProcessing.settings = draft
        dismiss(animated: true)
    }
}
