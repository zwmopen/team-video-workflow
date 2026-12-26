import UIKit
import Photos

/// Shared floating overlay chrome for all full-screen single-image previews across Online Gallery,
/// Phone Gallery, and Local Works:
/// Top-left counter/loading pill, top-right [✦ AI] [LIVE] [🗑️] [✕],
/// side ‹ / › pills, and bottom [存图] [分享].
final class UnifiedPreviewChrome: NSObject {
    var onPrev: (() -> Void)?
    var onNext: (() -> Void)?
    var onClose: (() -> Void)?
    var onAiEdit: (() -> Void)?
    var onDelete: (() -> Void)?
    var onSave: ((Bool) -> Void)?
    var onShare: ((Bool) -> Void)?
    var onRetryLoad: (() -> Void)?
    var onLiveToggled: ((Bool) -> Void)?
    var onLiveFrame: ((CGFloat, CGFloat, CGFloat) -> Void)?
    var onLiveStop: (() -> Void)?

    private weak var hostView: UIView?
    private let counterLabel = UILabel()
    private let statusBadge = UIControl()
    private let badgeSpinner: UIActivityIndicatorView = {
        if #available(iOS 13.0, *) {
            return UIActivityIndicatorView(style: .medium)
        } else {
            return UIActivityIndicatorView(style: .white)
        }
    }()
    private let badgeLabel = UILabel()

    let aiEditBtn = UIButton(type: .system)
    let liveBtn = UIButton(type: .system)
    let trashBtn = UIButton(type: .system)
    let closeBtn = UIButton(type: .system)
    let sidePrevBtn = UIButton(type: .system)
    let sideNextBtn = UIButton(type: .system)
    let saveBtn = UIButton(type: .system)
    let shareBtn = UIButton(type: .system)

    private(set) var isLiveOn: Bool = false
    private var liveDisplayLink: CADisplayLink?
    private var liveAnimStart: CFTimeInterval = 0

    init(hostView: UIView, isSourceMode: Bool) {
        self.hostView = hostView
        super.init()
        buildUI(in: hostView, isSourceMode: isSourceMode)
    }

    deinit {
        stopLive()
    }

    private func buildUI(in view: UIView, isSourceMode: Bool) {
        // 1. Top-left counter & optional loading pill
        counterLabel.textAlignment = .center
        counterLabel.textColor = .white
        counterLabel.font = .systemFont(ofSize: 12, weight: .bold)
        counterLabel.backgroundColor = UIColor(red: 22/255, green: 22/255, blue: 26/255, alpha: 0.65)
        counterLabel.layer.cornerRadius = 16
        counterLabel.clipsToBounds = true
        counterLabel.translatesAutoresizingMaskIntoConstraints = false

        statusBadge.backgroundColor = UIColor(red: 22/255, green: 22/255, blue: 26/255, alpha: 0.65)
        statusBadge.layer.cornerRadius = 16
        statusBadge.clipsToBounds = true
        statusBadge.isHidden = true
        statusBadge.translatesAutoresizingMaskIntoConstraints = false
        statusBadge.addTarget(self, action: #selector(retryTapped), for: .touchUpInside)

        let badgeStack = UIStackView()
        badgeStack.axis = .horizontal
        badgeStack.alignment = .center
        badgeStack.spacing = 5
        badgeStack.isUserInteractionEnabled = false
        badgeStack.translatesAutoresizingMaskIntoConstraints = false
        badgeSpinner.color = .white
        badgeSpinner.hidesWhenStopped = true
        badgeSpinner.transform = CGAffineTransform(scaleX: 0.7, y: 0.7)
        badgeLabel.font = .systemFont(ofSize: 11, weight: .semibold)
        badgeLabel.textColor = .white
        badgeStack.addArrangedSubview(badgeSpinner)
        badgeStack.addArrangedSubview(badgeLabel)
        statusBadge.addSubview(badgeStack)

        let topLeftStack = UIStackView(arrangedSubviews: [counterLabel, statusBadge])
        topLeftStack.axis = .horizontal
        topLeftStack.alignment = .center
        topLeftStack.spacing = 6
        topLeftStack.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(topLeftStack)

        // 2. Top-right controls: [✦ AI] [LIVE] [🗑️] [✕]
        aiEditBtn.setTitle("✦ AI", for: .normal)
        aiEditBtn.setTitleColor(UIColor(red: 141/255, green: 186/255, blue: 255/255, alpha: 1.0), for: .normal)
        aiEditBtn.titleLabel?.font = .systemFont(ofSize: 12, weight: .bold)
        aiEditBtn.backgroundColor = UIColor(red: 25/255, green: 35/255, blue: 55/255, alpha: 0.78)
        aiEditBtn.layer.cornerRadius = 16
        aiEditBtn.clipsToBounds = true
        aiEditBtn.contentEdgeInsets = UIEdgeInsets(top: 0, left: 10, bottom: 0, right: 10)
        aiEditBtn.accessibilityLabel = "AI 改图"
        aiEditBtn.isHidden = isSourceMode
        aiEditBtn.translatesAutoresizingMaskIntoConstraints = false
        aiEditBtn.addTarget(self, action: #selector(aiTapped), for: .touchUpInside)

        liveBtn.titleLabel?.font = .systemFont(ofSize: 11, weight: .bold)
        liveBtn.layer.cornerRadius = 16
        liveBtn.clipsToBounds = true
        liveBtn.contentEdgeInsets = UIEdgeInsets(top: 0, left: 10, bottom: 0, right: 10)
        liveBtn.accessibilityLabel = "切换实况动图预览"
        liveBtn.translatesAutoresizingMaskIntoConstraints = false
        liveBtn.addTarget(self, action: #selector(liveTapped), for: .touchUpInside)

        trashBtn.setTitle("🗑️", for: .normal)
        trashBtn.titleLabel?.font = .systemFont(ofSize: 15)
        trashBtn.backgroundColor = UIColor(red: 25/255, green: 25/255, blue: 28/255, alpha: 0.65)
        trashBtn.layer.cornerRadius = 16
        trashBtn.clipsToBounds = true
        trashBtn.accessibilityLabel = "删除当前图片"
        trashBtn.isHidden = isSourceMode
        trashBtn.translatesAutoresizingMaskIntoConstraints = false
        trashBtn.addTarget(self, action: #selector(trashTapped), for: .touchUpInside)

        closeBtn.setTitle("✕", for: .normal)
        closeBtn.setTitleColor(.white, for: .normal)
        closeBtn.titleLabel?.font = .systemFont(ofSize: 17, weight: .bold)
        closeBtn.backgroundColor = UIColor(red: 25/255, green: 25/255, blue: 28/255, alpha: 0.65)
        closeBtn.layer.cornerRadius = 16
        closeBtn.clipsToBounds = true
        closeBtn.accessibilityLabel = "关闭全屏预览"
        closeBtn.translatesAutoresizingMaskIntoConstraints = false
        closeBtn.addTarget(self, action: #selector(closeTapped), for: .touchUpInside)

        let topRightStack = UIStackView(arrangedSubviews: [aiEditBtn, liveBtn, trashBtn, closeBtn])
        topRightStack.axis = .horizontal
        topRightStack.alignment = .center
        topRightStack.spacing = 8
        topRightStack.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(topRightStack)

        // 3. Side ‹ / › pills
        sidePrevBtn.setTitle("‹", for: .normal)
        sidePrevBtn.setTitleColor(.white, for: .normal)
        sidePrevBtn.titleLabel?.font = .systemFont(ofSize: 22, weight: .bold)
        sidePrevBtn.backgroundColor = UIColor.black.withAlphaComponent(0.45)
        sidePrevBtn.layer.cornerRadius = 18
        sidePrevBtn.clipsToBounds = true
        sidePrevBtn.translatesAutoresizingMaskIntoConstraints = false
        sidePrevBtn.addTarget(self, action: #selector(prevTapped), for: .touchUpInside)
        view.addSubview(sidePrevBtn)

        sideNextBtn.setTitle("›", for: .normal)
        sideNextBtn.setTitleColor(.white, for: .normal)
        sideNextBtn.titleLabel?.font = .systemFont(ofSize: 22, weight: .bold)
        sideNextBtn.backgroundColor = UIColor.black.withAlphaComponent(0.45)
        sideNextBtn.layer.cornerRadius = 18
        sideNextBtn.clipsToBounds = true
        sideNextBtn.translatesAutoresizingMaskIntoConstraints = false
        sideNextBtn.addTarget(self, action: #selector(nextTapped), for: .touchUpInside)
        view.addSubview(sideNextBtn)

        // 4. Bottom 2-button bar: [存图] [分享]
        saveBtn.setTitle("存图", for: .normal)
        saveBtn.setTitleColor(.white, for: .normal)
        saveBtn.titleLabel?.font = .systemFont(ofSize: 15, weight: .bold)
        saveBtn.backgroundColor = UIColor(red: 36/255, green: 40/255, blue: 48/255, alpha: 0.88)
        saveBtn.layer.cornerRadius = 22
        saveBtn.clipsToBounds = true
        saveBtn.accessibilityLabel = "存图"
        saveBtn.addTarget(self, action: #selector(saveTapped), for: .touchUpInside)

        shareBtn.setTitle("分享", for: .normal)
        shareBtn.setTitleColor(.white, for: .normal)
        shareBtn.titleLabel?.font = .systemFont(ofSize: 15, weight: .bold)
        shareBtn.backgroundColor = UIColor(red: 38/255, green: 145/255, blue: 94/255, alpha: 1.0)
        shareBtn.layer.cornerRadius = 22
        shareBtn.clipsToBounds = true
        shareBtn.accessibilityLabel = "分享"
        shareBtn.addTarget(self, action: #selector(shareTapped), for: .touchUpInside)

        let bottomStack = UIStackView(arrangedSubviews: [saveBtn, shareBtn])
        bottomStack.axis = .horizontal
        bottomStack.spacing = 12
        bottomStack.distribution = .fillEqually
        bottomStack.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(bottomStack)

        NSLayoutConstraint.activate([
            topLeftStack.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor, constant: 10),
            topLeftStack.leadingAnchor.constraint(equalTo: view.leadingAnchor, constant: 14),
            topLeftStack.trailingAnchor.constraint(lessThanOrEqualTo: topRightStack.leadingAnchor, constant: -8),

            counterLabel.heightAnchor.constraint(equalToConstant: 32),
            counterLabel.widthAnchor.constraint(greaterThanOrEqualToConstant: 64),
            statusBadge.heightAnchor.constraint(equalToConstant: 32),
            badgeStack.leadingAnchor.constraint(equalTo: statusBadge.leadingAnchor, constant: 10),
            badgeStack.trailingAnchor.constraint(equalTo: statusBadge.trailingAnchor, constant: -10),
            badgeStack.centerYAnchor.constraint(equalTo: statusBadge.centerYAnchor),

            topRightStack.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor, constant: 10),
            topRightStack.trailingAnchor.constraint(equalTo: view.trailingAnchor, constant: -14),

            aiEditBtn.heightAnchor.constraint(equalToConstant: 32),
            liveBtn.heightAnchor.constraint(equalToConstant: 32),
            trashBtn.widthAnchor.constraint(equalToConstant: 32),
            trashBtn.heightAnchor.constraint(equalToConstant: 32),
            closeBtn.widthAnchor.constraint(equalToConstant: 32),
            closeBtn.heightAnchor.constraint(equalToConstant: 32),

            sidePrevBtn.leadingAnchor.constraint(equalTo: view.leadingAnchor, constant: 10),
            sidePrevBtn.centerYAnchor.constraint(equalTo: view.centerYAnchor),
            sidePrevBtn.widthAnchor.constraint(equalToConstant: 36),
            sidePrevBtn.heightAnchor.constraint(equalToConstant: 36),

            sideNextBtn.trailingAnchor.constraint(equalTo: view.trailingAnchor, constant: -10),
            sideNextBtn.centerYAnchor.constraint(equalTo: view.centerYAnchor),
            sideNextBtn.widthAnchor.constraint(equalToConstant: 36),
            sideNextBtn.heightAnchor.constraint(equalToConstant: 36),

            bottomStack.leadingAnchor.constraint(equalTo: view.leadingAnchor, constant: 24),
            bottomStack.trailingAnchor.constraint(equalTo: view.trailingAnchor, constant: -24),
            bottomStack.bottomAnchor.constraint(equalTo: view.safeAreaLayoutGuide.bottomAnchor, constant: -16),
            bottomStack.heightAnchor.constraint(equalToConstant: 44)
        ])

        setLiveState(false)
    }

    func updateCounter(_ text: String, hasPrev: Bool, hasNext: Bool) {
        counterLabel.text = "  \(text)  "
        sidePrevBtn.isEnabled = hasPrev
        sidePrevBtn.alpha = hasPrev ? 1.0 : 0.25
        sideNextBtn.isEnabled = hasNext
        sideNextBtn.alpha = hasNext ? 1.0 : 0.25
    }

    func setLoadingStatus(visible: Bool, spinning: Bool, text: String) {
        statusBadge.isHidden = !visible
        if spinning {
            badgeSpinner.startAnimating()
        } else {
            badgeSpinner.stopAnimating()
        }
        badgeLabel.text = text
    }

    func setLiveState(_ enabled: Bool) {
        isLiveOn = enabled
        stopLive()
        if enabled {
            liveBtn.setTitle("● LIVE", for: .normal)
            liveBtn.setTitleColor(UIColor(red: 167/255, green: 243/255, blue: 208/255, alpha: 1.0), for: .normal)
            liveBtn.backgroundColor = UIColor(red: 6/255, green: 95/255, blue: 70/255, alpha: 0.85)
            liveAnimStart = CACurrentMediaTime()
            let link = CADisplayLink(target: self, selector: #selector(handleLiveTick))
            link.add(to: .main, forMode: .common)
            liveDisplayLink = link
        } else {
            liveBtn.setTitle("LIVE", for: .normal)
            liveBtn.setTitleColor(UIColor(white: 0.9, alpha: 1.0), for: .normal)
            liveBtn.backgroundColor = UIColor(red: 30/255, green: 41/255, blue: 59/255, alpha: 0.72)
        }
    }

    func stopLive() {
        liveDisplayLink?.invalidate()
        liveDisplayLink = nil
        onLiveStop?()
    }

    func setShareTitle(_ title: String) {
        shareBtn.setTitle(title, for: .normal)
        shareBtn.accessibilityLabel = title
    }

    func setLiveControlsVisible(_ visible: Bool) {
        liveBtn.isHidden = !visible
    }

    @objc private func handleLiveTick() {
        let dur = max(1.0, AutoLivePreferences.motionDuration)
        let elapsed = CACurrentMediaTime() - liveAnimStart
        let cycle = elapsed.truncatingRemainder(dividingBy: dur * 2.0) / dur
        let progress = cycle <= 1.0 ? cycle : (2.0 - cycle)
        let frame = Int(round(progress * 59.0))
        let baseRatio = AutoLivePreferences.motionRatio
        let previewRatio = baseRatio < 1.028 ? 1.028 : baseRatio
        let tf = AutoLivePreferences.motionMode.computeFrame(ratio: previewRatio, frameIndex: frame, totalFrames: 60)
        onLiveFrame?(CGFloat(tf.zoom), CGFloat(tf.offsetX), CGFloat(tf.offsetY))
    }

    @objc private func prevTapped() { onPrev?() }
    @objc private func nextTapped() { onNext?() }
    @objc private func closeTapped() { stopLive(); onClose?() }
    @objc private func aiTapped() { onAiEdit?() }
    @objc private func trashTapped() { onDelete?() }
    @objc private func retryTapped() { onRetryLoad?() }

    @objc private func liveTapped() {
        setLiveState(!isLiveOn)
        onLiveToggled?(isLiveOn)
    }

    @objc private func saveTapped() { onSave?(isLiveOn) }
    @objc private func shareTapped() { onShare?(isLiveOn) }

    // MARK: - Shared Single-Image Save / Share / Toast Helpers

    static func showToast(_ text: String, in view: UIView) {
        let toast = UILabel()
        toast.text = "  \(text)  "
        toast.backgroundColor = UIColor(white: 0.1, alpha: 0.88)
        toast.textColor = .white
        toast.font = .systemFont(ofSize: 13, weight: .semibold)
        toast.textAlignment = .center
        toast.numberOfLines = 2
        toast.layer.cornerRadius = 14
        toast.clipsToBounds = true
        toast.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(toast)
        NSLayoutConstraint.activate([
            toast.centerXAnchor.constraint(equalTo: view.centerXAnchor),
            toast.bottomAnchor.constraint(equalTo: view.safeAreaLayoutGuide.bottomAnchor, constant: -74),
            toast.heightAnchor.constraint(greaterThanOrEqualToConstant: 34),
            toast.widthAnchor.constraint(lessThanOrEqualTo: view.widthAnchor, constant: -36)
        ])
        UIView.animate(withDuration: 0.25, delay: 1.5, options: .curveEaseOut, animations: {
            toast.alpha = 0
        }, completion: { _ in
            toast.removeFromSuperview()
        })
    }

    static func requestPhotoAddAuthorization(_ completion: @escaping (Bool) -> Void) {
        if #available(iOS 14, *) {
            PHPhotoLibrary.requestAuthorization(for: .addOnly) { status in
                DispatchQueue.main.async {
                    completion(status == .authorized || status == .limited)
                }
            }
        } else {
            PHPhotoLibrary.requestAuthorization { status in
                DispatchQueue.main.async {
                    completion(status == .authorized)
                }
            }
        }
    }

    static func saveFileToSystemAlbum(fileURL: URL, asLive: Bool, completion: @escaping (Bool, String?) -> Void) {
        requestPhotoAddAuthorization { granted in
            guard granted else {
                completion(false, "请在系统设置中允许相册写入权限")
                return
            }
            DispatchQueue.global(qos: .userInitiated).async {
                do {
                    if asLive {
                        let pair = try OnDeviceLivePhotoEngine.shared.convertFileToLivePair(
                            imageURL: fileURL,
                            preset: AutoLivePreferences.motionMode,
                            ratio: AutoLivePreferences.motionRatio,
                            duration: AutoLivePreferences.motionDuration
                        )
                        PHPhotoLibrary.shared().performChanges({
                            let req = PHAssetCreationRequest.forAsset()
                            req.addResource(with: .photo, fileURL: pair.imageURL, options: nil)
                            req.addResource(with: .pairedVideo, fileURL: pair.videoURL, options: nil)
                        }) { ok, err in
                            DispatchQueue.main.async { completion(ok, err?.localizedDescription) }
                        }
                    } else {
                        PHPhotoLibrary.shared().performChanges({
                            let req = PHAssetCreationRequest.forAsset()
                            req.addResource(with: .photo, fileURL: fileURL, options: nil)
                        }) { ok, err in
                            DispatchQueue.main.async { completion(ok, err?.localizedDescription) }
                        }
                    }
                } catch {
                    DispatchQueue.main.async { completion(false, error.localizedDescription) }
                }
            }
        }
    }

    static func saveUIImageToSystemAlbum(image: UIImage, completion: @escaping (Bool, String?, String?) -> Void) {
        requestPhotoAddAuthorization { granted in
            guard granted else {
                completion(false, nil, "请在系统设置中允许相册写入权限")
                return
            }
            var createdId: String?
            PHPhotoLibrary.shared().performChanges({
                let req = PHAssetCreationRequest.creationRequestForAsset(from: image)
                createdId = req.placeholderForCreatedAsset?.localIdentifier
            }) { ok, err in
                DispatchQueue.main.async { completion(ok, createdId, err?.localizedDescription) }
            }
        }
    }

    static func shareFile(from vc: UIViewController, sourceView: UIView, fileURL: URL, asLive: Bool) {
        if !asLive {
            let ac = UIActivityViewController(activityItems: [fileURL as NSURL], applicationActivities: nil)
            ac.popoverPresentationController?.sourceView = sourceView
            vc.present(ac, animated: true)
            return
        }
        showToast("正在生成实况图用于分享…", in: vc.view)
        DispatchQueue.global(qos: .userInitiated).async {
            do {
                let pair = try OnDeviceLivePhotoEngine.shared.convertFileToLivePair(
                    imageURL: fileURL,
                    preset: AutoLivePreferences.motionMode,
                    ratio: AutoLivePreferences.motionRatio,
                    duration: AutoLivePreferences.motionDuration
                )
                DispatchQueue.main.async {
                    let ac = UIActivityViewController(activityItems: [pair.imageURL as NSURL, pair.videoURL as NSURL], applicationActivities: nil)
                    ac.popoverPresentationController?.sourceView = sourceView
                    vc.present(ac, animated: true)
                }
            } catch {
                DispatchQueue.main.async {
                    showToast("实况转换失败，改为原图分享", in: vc.view)
                    let ac = UIActivityViewController(activityItems: [fileURL as NSURL], applicationActivities: nil)
                    ac.popoverPresentationController?.sourceView = sourceView
                    vc.present(ac, animated: true)
                }
            }
        }
    }
}
