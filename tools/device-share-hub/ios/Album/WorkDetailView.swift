import UIKit
import ImageIO
import QuickLook

final class WorkDetailViewController: UIViewController, UICollectionViewDataSource, UICollectionViewDelegateFlowLayout, UIGestureRecognizerDelegate {
    private let library: WorkLibrary
    private var work: WorkItem
    private var selected = Set<URL>()
    private var attachments: [URL] = []
    private var collection: UICollectionView!
    private let actions = UIStackView()
    private var toastLabel: UILabel?
    private var suppressNextSelection = false
    private let initialImageIndex: Int?
    private var hasPresentedInitialPreview = false

    init(library: WorkLibrary, work: WorkItem, initialImageIndex: Int? = nil) {
        self.library = library
        self.work = work
        self.initialImageIndex = initialImageIndex
        super.init(nibName: nil, bundle: nil)
    }
    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = AppColors.background
        configureNavigation()
        configureUI()
        render()
    }

    override func viewDidAppear(_ animated: Bool) {
        super.viewDidAppear(animated)
        if !hasPresentedInitialPreview, let index = initialImageIndex, index >= 0, index < work.imageURLs.count {
            hasPresentedInitialPreview = true
            openPreview(initialIndex: index)
        }
    }

    private func configureNavigation() {
        navigationItem.backBarButtonItem = UIBarButtonItem(title: "返回", style: .plain, target: nil, action: nil)
    }

    private func configureUI() {
        let layout = UICollectionViewFlowLayout()
        layout.minimumInteritemSpacing = 8
        layout.minimumLineSpacing = 10
        layout.sectionInset = UIEdgeInsets(top: 12, left: 16, bottom: 20, right: 16)
        
        collection = UICollectionView(frame: .zero, collectionViewLayout: layout)
        collection.backgroundColor = .clear
        collection.dataSource = self
        collection.delegate = self
        collection.allowsMultipleSelection = true
        collection.register(WorkTextCardCell.self, forCellWithReuseIdentifier: "textCard")
        collection.register(WorkImageCell.self, forCellWithReuseIdentifier: "image")
        collection.register(WorkFileCell.self, forCellWithReuseIdentifier: "file")
        collection.register(WorkTrashRestoreCell.self, forCellWithReuseIdentifier: "trashRestore")
        collection.translatesAutoresizingMaskIntoConstraints = false

        let longPress = UILongPressGestureRecognizer(target: self, action: #selector(longPressed(_:)))
        longPress.minimumPressDuration = 0.35
        longPress.cancelsTouchesInView = false
        longPress.delegate = self
        collection.addGestureRecognizer(longPress)
        view.addSubview(collection)

        actions.axis = .horizontal
        actions.spacing = 8
        actions.distribution = .fillEqually
        actions.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(actions)

        NSLayoutConstraint.activate([
            collection.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor),
            collection.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            collection.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            collection.bottomAnchor.constraint(equalTo: actions.topAnchor, constant: -8),
            actions.leadingAnchor.constraint(equalTo: view.leadingAnchor, constant: 16),
            actions.trailingAnchor.constraint(equalTo: view.trailingAnchor, constant: -16),
            actions.bottomAnchor.constraint(equalTo: view.safeAreaLayoutGuide.bottomAnchor, constant: -10),
            actions.heightAnchor.constraint(equalToConstant: 50)
        ])
    }

    private func render() {
        if let fresh = library.works.first(where: { $0.key == work.key }) { work = fresh }
        selected = Set(selected.filter { work.imageURLs.contains($0) })
        attachments = loadAttachments()
        title = "\(work.name)  ·  \(work.imageURLs.count) 图"
        collection.reloadData()
        renderActions()
    }

    private func renderActions() {
        actions.arrangedSubviews.forEach { actions.removeArrangedSubview($0); $0.removeFromSuperview() }
        if selected.isEmpty {
            // 【DSH-118】未选图状态对齐 Android：只给一行操作提示，不放任何按钮。
            // 此前这里是「🚀 一键直接发布（复制文案 + 分享全部）」大按钮，问题有二：
            //   ① Android 详情页在这一态下没有对应按钮（只有一行提示），两端口径不一致；
            //   ② 「直接发布」名不副实 —— iOS 只能拉起系统分享面板，并不能直接发到
            //      小红书/抖音，用户以为点一下就发完了，实际还要在面板里手动选目标 App。
            let hint = UILabel()
            hint.text = "点图片预览，长按可多选"
            hint.font = .systemFont(ofSize: 12)
            hint.textColor = .gray
            hint.textAlignment = .center
            actions.addArrangedSubview(hint)
            return
        }

        // 多选状态：呈现【移到回收站】、【分享所选 N 张】、【传送其他设备】（对齐 Android 三个入口）
        let deleteBtn = iconActionButton(.trash, label: "移到回收站",
                                         background: AppColors.albumCopyRedBackground,
                                         foreground: AppColors.albumCopyRedText,
                                         action: #selector(deleteImages))

        let publishBtn = actionButton("分享所选 \(selected.count) 张",
                                      background: AppColors.brandSolidBg,
                                      foreground: .white,
                                      action: #selector(publishSelectedImages))

        let sendBtn = iconActionButton(.plane, label: "传送其他设备",
                                       background: AppColors.secondaryBackground,
                                       foreground: AppColors.brandLightText,
                                       action: #selector(sendImages))

        actions.addArrangedSubview(deleteBtn)
        actions.addArrangedSubview(publishBtn)
        actions.addArrangedSubview(sendBtn)
    }

    private var trashCount: Int { library.imageTrashCount(work) }
    private var hasTrashRow: Bool { trashCount > 0 }

    func collectionView(_ collectionView: UICollectionView, numberOfItemsInSection section: Int) -> Int {
        var count = 1 + work.imageURLs.count + attachments.count
        if hasTrashRow { count += 1 }
        return count
    }

    func collectionView(_ collectionView: UICollectionView, cellForItemAt indexPath: IndexPath) -> UICollectionViewCell {
        if indexPath.item == 0 {
            let cell = collectionView.dequeueReusableCell(withReuseIdentifier: "textCard", for: indexPath) as! WorkTextCardCell
            cell.configure(work.textURL)
            return cell
        }
        
        let imageIndex = indexPath.item - 1
        if imageIndex < work.imageURLs.count {
            let cell = collectionView.dequeueReusableCell(withReuseIdentifier: "image", for: indexPath) as! WorkImageCell
            let url = work.imageURLs[imageIndex]
            cell.configureImage(url, selected: selected.contains(url))
            return cell
        }

        let attachIndex = imageIndex - work.imageURLs.count
        if attachIndex < attachments.count {
            let cell = collectionView.dequeueReusableCell(withReuseIdentifier: "file", for: indexPath) as! WorkFileCell
            cell.configureFile(attachments[attachIndex])
            return cell
        }

        let cell = collectionView.dequeueReusableCell(withReuseIdentifier: "trashRestore", for: indexPath) as! WorkTrashRestoreCell
        cell.configure(trashCount)
        return cell
    }

    func collectionView(_ collectionView: UICollectionView, didSelectItemAt indexPath: IndexPath) {
        if suppressNextSelection {
            suppressNextSelection = false
            return
        }
        if indexPath.item == 0 {
            copyText()
            return
        }
        
        let imageIndex = indexPath.item - 1
        if imageIndex < work.imageURLs.count {
            let url = work.imageURLs[imageIndex]
            if selected.isEmpty {
                openPreview(initialIndex: imageIndex)
            } else {
                toggle(url)
            }
            return
        }

        let attachIndex = imageIndex - work.imageURLs.count
        if attachIndex < attachments.count {
            let url = attachments[attachIndex]
            navigationController?.pushViewController(FilePreviewController(url: url), animated: true)
            return
        }

        restoreImages()
    }

    func collectionView(_ collectionView: UICollectionView, layout collectionViewLayout: UICollectionViewLayout,
                        sizeForItemAt indexPath: IndexPath) -> CGSize {
        let fullWidth = collectionView.bounds.width - 32
        if indexPath.item == 0 {
            return CGSize(width: fullWidth, height: 110)
        }
        let imageIndex = indexPath.item - 1
        if imageIndex < work.imageURLs.count {
            let halfWidth = floor((collectionView.bounds.width - 40) / 2)
            return CGSize(width: halfWidth, height: floor(halfWidth * 4 / 3))
        }
        return CGSize(width: fullWidth, height: 52)
    }

    @objc private func longPressed(_ gesture: UILongPressGestureRecognizer) {
        guard gesture.state == .began else { return }
        guard let index = collection.indexPathForItem(at: gesture.location(in: collection)),
              index.item > 0, (index.item - 1) < work.imageURLs.count else { return }
        suppressNextSelection = true
        toggle(work.imageURLs[index.item - 1])
        DispatchQueue.main.async { [weak self] in
            self?.suppressNextSelection = false
        }
    }

    func gestureRecognizer(_ gestureRecognizer: UIGestureRecognizer,
                           shouldRecognizeSimultaneouslyWith otherGestureRecognizer: UIGestureRecognizer) -> Bool {
        true
    }

    private func openPreview(initialIndex: Int) {
        let preview = ImagePreviewController(workName: work.name, urls: work.imageURLs, initialIndex: initialIndex)
        preview.onDelete = { [weak self] targetURL in
            guard let self = self else { return "作品已关闭，无法删除图片。" }
            return self.deletePreviewImage(targetURL)
        }
        preview.onImageUpdated = { [weak self] in
            self?.render()
        }
        preview.modalPresentationStyle = .fullScreen
        preview.modalTransitionStyle = .crossDissolve
        present(preview, animated: true)
    }

    private func toggle(_ url: URL) {
        if selected.contains(url) { selected.remove(url) } else { selected.insert(url) }
        render()
    }

    private func loadAttachments() -> [URL] {
        let imageSet = Set(work.imageURLs.map { $0.standardizedFileURL })
        let text = work.textURL.standardizedFileURL
        let keys: Set<URLResourceKey> = [.isRegularFileKey, .isHiddenKey]
        let children = (try? FileManager.default.contentsOfDirectory(at: work.folderURL,
                                                                      includingPropertiesForKeys: Array(keys),
                                                                      options: [])) ?? []
        return children.filter { url in
            let values = try? url.resourceValues(forKeys: keys)
            guard values?.isRegularFile == true, values?.isHidden != true else { return false }
            let normalized = url.standardizedFileURL
            return normalized != text && !imageSet.contains(normalized)
        }.sorted { $0.lastPathComponent.localizedStandardCompare($1.lastPathComponent) == .orderedAscending }
    }

    @objc private func copyText() {
        let content = (try? String(contentsOf: work.textURL, encoding: .utf8)) ?? ""
        let cleanedContent = PlatformCopyParser.normalizeCopyTextForClipboard(content)
        UIPasteboard.general.string = cleanedContent
        if #available(iOS 10.0, *) {
            let feedback = UIImpactFeedbackGenerator(style: .medium)
            feedback.impactOccurred()
        }
        showToast("✅ 文案已复制 (共 \(cleanedContent.utf16.count) 字)")
    }


    @objc private func publishSelectedImages() {
        copyText()
        let imagesToShare = Array(selected)
        if work.shareCount > 0 {
            let alert = UIAlertController(title: "该作品已发布/分享 \(work.shareCount) 次",
                                          message: "继续操作会再次记录分享。确认继续分享所选 \(imagesToShare.count) 张图片吗？",
                                          preferredStyle: .alert)
            alert.addAction(UIAlertAction(title: "取消", style: .cancel))
            alert.addAction(UIAlertAction(title: "继续分享", style: .default) { [weak self] _ in
                self?.executeShare(images: imagesToShare)
            })
            present(alert, animated: true)
            return
        }
        executeShare(images: imagesToShare)
    }

    private func executeShare(images: [URL]) {
        do {
            let items = try library.prepareShare(work, images: images)
            if !AutoLivePreferences.isEnabled {
                presentDetailShareSheet(items: items)
                return
            }
            let mode = AutoLivePreferences.motionMode
            let ratio = AutoLivePreferences.motionRatio
            let duration = AutoLivePreferences.motionDuration
            let loading = UIAlertController(title: "正在手机本地 1440P 生成实况图", message: "请稍候…", preferredStyle: .alert)
            present(loading, animated: true)

            DispatchQueue.global(qos: .userInitiated).async {
                var shareURLs: [NSURL] = []
                var firstErr: Error?
                for url in images {
                    do {
                        let pair = try OnDeviceLivePhotoEngine.shared.convertFileToLivePair(
                            imageURL: url, preset: mode, ratio: ratio, duration: duration
                        )
                        shareURLs.append(pair.imageURL as NSURL)
                        shareURLs.append(pair.videoURL as NSURL)
                    } catch {
                        firstErr = error
                        break
                    }
                }
                DispatchQueue.main.async { [weak self] in
                    loading.dismiss(animated: true) {
                        guard let self = self else { return }
                        if let err = firstErr {
                            self.showToast("实况转换失败：\(err.localizedDescription)，改为原图分享")
                            self.presentDetailShareSheet(items: items)
                            return
                        }
                        self.presentDetailShareSheet(items: shareURLs)
                    }
                }
            }
        } catch {
            showToast(error.localizedDescription)
        }
    }

    private func presentDetailShareSheet(items: [Any]) {
        let controller = UIActivityViewController(activityItems: items, applicationActivities: nil)
        controller.popoverPresentationController?.sourceView = actions
        controller.completionWithItemsHandler = { [weak self] _, completed, _, _ in
            guard let self = self else { return }
            if completed { self.showToast("🚀 分享完成") }
            self.render()
        }
        present(controller, animated: true)
    }

    @objc private func sendImages() {
        navigationController?.pushViewController(TransferViewController(pendingURLs: Array(selected)), animated: true)
    }

    @objc private func deleteImages() {
        let alert = UIAlertController(title: "移除 \(selected.count) 张图片？",
                                      message: "图片进入本作品的图片回收站，保留 7 天。", preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "取消", style: .cancel))
        alert.addAction(UIAlertAction(title: "移到回收站", style: .destructive) { [weak self] _ in
            guard let self = self else { return }
            do {
                _ = try self.library.moveImagesToTrash(self.work, images: Array(self.selected))
                self.selected.removeAll()
                self.render()
            } catch {
                self.showToast(error.localizedDescription)
            }
        })
        present(alert, animated: true)
    }

    private func deletePreviewImage(_ url: URL) -> String? {
        do {
            _ = try library.moveImagesToTrash(work, images: [url])
            selected.remove(url)
            render()
            return nil
        } catch {
            return error.localizedDescription
        }
    }

    @objc private func restoreImages() {
        do {
            let count = try library.restoreAllImages(work)
            render()
            showToast("✅ 已恢复 \(count) 张图片")
        } catch {
            showToast(error.localizedDescription)
        }
    }

    private func actionButton(_ title: String, background: UIColor, foreground: UIColor, action: Selector) -> UIButton {
        let button = UIButton(type: .system)
        button.setTitle(title, for: .normal)
        button.backgroundColor = background
        button.setTitleColor(foreground, for: .normal)
        button.titleLabel?.font = .boldSystemFont(ofSize: 15)
        button.layer.cornerRadius = 16
        button.addTarget(self, action: action, for: .touchUpInside)
        return button
    }

    private func iconActionButton(_ icon: AlbumToolbarSymbol, label: String, background: UIColor,
                                  foreground: UIColor, action: Selector) -> UIButton {
        let button = UIButton(type: .system)
        button.setImage(AlbumToolbarIcon.image(icon, color: foreground), for: .normal)
        button.tintColor = foreground
        button.backgroundColor = background
        button.layer.cornerRadius = 16
        button.accessibilityLabel = label
        button.addTarget(self, action: action, for: .touchUpInside)
        return button
    }

    private func showToast(_ text: String) {
        toastLabel?.removeFromSuperview()
        let label = UILabel()
        label.text = text
        label.font = .boldSystemFont(ofSize: 14)
        label.textColor = .white
        label.backgroundColor = UIColor.black.withAlphaComponent(0.85)
        label.textAlignment = .center
        label.layer.cornerRadius = 18
        label.clipsToBounds = true
        label.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(label)
        NSLayoutConstraint.activate([
            label.centerXAnchor.constraint(equalTo: view.centerXAnchor),
            label.bottomAnchor.constraint(equalTo: view.safeAreaLayoutGuide.bottomAnchor, constant: -70),
            label.heightAnchor.constraint(equalToConstant: 38),
            label.widthAnchor.constraint(greaterThanOrEqualToConstant: 160),
            label.widthAnchor.constraint(lessThanOrEqualTo: view.widthAnchor, constant: -40)
        ])
        toastLabel = label
        UIView.animate(withDuration: 0.3, delay: 1.8, options: [], animations: { label.alpha = 0 }) { _ in
            label.removeFromSuperview()
        }
    }
}

// MARK: - Custom Cells

private final class WorkTextCardCell: UICollectionViewCell {
    private let titleLabel = UILabel()
    private let hintLabel = UILabel()
    private let bodyLabel = UILabel()

    override init(frame: CGRect) {
        super.init(frame: frame)
        contentView.layer.cornerRadius = 18
        contentView.clipsToBounds = true
        contentView.backgroundColor = AppColors.secondaryBackground
        contentView.layer.borderWidth = 1
        refreshBorderColor()

        titleLabel.font = .boldSystemFont(ofSize: 15)
        titleLabel.textColor = AppColors.brandLightText
        titleLabel.text = "📝 文案.txt"

        hintLabel.font = .systemFont(ofSize: 12, weight: .medium)
        hintLabel.textColor = AppColors.secondaryText
        hintLabel.text = "(点按一键复制)"

        bodyLabel.font = .systemFont(ofSize: 13)
        bodyLabel.textColor = AppColors.text
        bodyLabel.numberOfLines = 3

        let headerStack = UIStackView(arrangedSubviews: [titleLabel, hintLabel])
        headerStack.axis = .horizontal
        headerStack.spacing = 6
        headerStack.alignment = .center

        let mainStack = UIStackView(arrangedSubviews: [headerStack, bodyLabel])
        mainStack.axis = .vertical
        mainStack.spacing = 6
        mainStack.translatesAutoresizingMaskIntoConstraints = false
        contentView.addSubview(mainStack)

        NSLayoutConstraint.activate([
            mainStack.leadingAnchor.constraint(equalTo: contentView.leadingAnchor, constant: 14),
            mainStack.trailingAnchor.constraint(equalTo: contentView.trailingAnchor, constant: -14),
            mainStack.topAnchor.constraint(equalTo: contentView.topAnchor, constant: 12),
            mainStack.bottomAnchor.constraint(lessThanOrEqualTo: contentView.bottomAnchor, constant: -12)
        ])
    }
    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    private func refreshBorderColor() {
        if #available(iOS 13.0, *) {
            contentView.layer.borderColor = AppColors.separator.resolvedColor(with: traitCollection).cgColor
        } else {
            contentView.layer.borderColor = AppColors.separator.cgColor
        }
    }

    override func traitCollectionDidChange(_ previousTraitCollection: UITraitCollection?) {
        super.traitCollectionDidChange(previousTraitCollection)
        if #available(iOS 13.0, *), traitCollection.hasDifferentColorAppearance(comparedTo: previousTraitCollection) {
            refreshBorderColor()
        }
    }

    func configure(_ url: URL) {
        let content = ((try? String(contentsOf: url, encoding: .utf8)) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        bodyLabel.text = content.isEmpty ? "没有文案内容" : content
    }
}

private final class WorkImageCell: UICollectionViewCell {
    private let image = UIImageView()
    private let badge = UILabel()

    override init(frame: CGRect) {
        super.init(frame: frame)
        contentView.layer.cornerRadius = 18
        contentView.clipsToBounds = true
        contentView.backgroundColor = AppColors.secondaryBackground
        image.contentMode = .scaleAspectFill
        image.clipsToBounds = true
        image.translatesAutoresizingMaskIntoConstraints = false

        badge.text = "✓"
        badge.textAlignment = .center
        badge.textColor = .white
        badge.font = .boldSystemFont(ofSize: 16)
        badge.layer.cornerRadius = 15
        badge.clipsToBounds = true
        badge.translatesAutoresizingMaskIntoConstraints = false
        badge.backgroundColor = UIColor(red: 0.15, green: 0.57, blue: 0.37, alpha: 1)

        contentView.addSubview(image)
        contentView.addSubview(badge)
        NSLayoutConstraint.activate([
            image.leadingAnchor.constraint(equalTo: contentView.leadingAnchor),
            image.trailingAnchor.constraint(equalTo: contentView.trailingAnchor),
            image.topAnchor.constraint(equalTo: contentView.topAnchor),
            image.bottomAnchor.constraint(equalTo: contentView.bottomAnchor),
            badge.trailingAnchor.constraint(equalTo: contentView.trailingAnchor, constant: -8),
            badge.topAnchor.constraint(equalTo: contentView.topAnchor, constant: 8),
            badge.widthAnchor.constraint(equalToConstant: 30),
            badge.heightAnchor.constraint(equalToConstant: 30)
        ])
    }
    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    func configureImage(_ url: URL, selected: Bool) {
        image.image = downsampledImage(at: url, maxPixel: 480)
        badge.isHidden = !selected
        contentView.layer.borderWidth = selected ? 4 : 0
        contentView.layer.borderColor = UIColor(red: 0.15, green: 0.57, blue: 0.37, alpha: 1).cgColor
    }
}

private final class WorkFileCell: UICollectionViewCell {
    private let typeBadge = UILabel()
    private let nameLabel = UILabel()
    private let sizeLabel = UILabel()

    override init(frame: CGRect) {
        super.init(frame: frame)
        contentView.layer.cornerRadius = 14
        contentView.clipsToBounds = true
        contentView.backgroundColor = AppColors.secondaryBackground

        typeBadge.font = .boldSystemFont(ofSize: 12)
        typeBadge.textAlignment = .center
        typeBadge.textColor = AppColors.brandLightText
        typeBadge.backgroundColor = AppColors.brandLightBg
        typeBadge.layer.cornerRadius = 10
        typeBadge.clipsToBounds = true
        typeBadge.translatesAutoresizingMaskIntoConstraints = false

        nameLabel.font = .boldSystemFont(ofSize: 14)
        nameLabel.textColor = AppColors.text
        nameLabel.numberOfLines = 1

        sizeLabel.font = .systemFont(ofSize: 12)
        sizeLabel.textColor = AppColors.secondaryText

        let infoStack = UIStackView(arrangedSubviews: [nameLabel, sizeLabel])
        infoStack.axis = .vertical
        infoStack.spacing = 2

        let rowStack = UIStackView(arrangedSubviews: [typeBadge, infoStack])
        rowStack.axis = .horizontal
        rowStack.spacing = 12
        rowStack.alignment = .center
        rowStack.translatesAutoresizingMaskIntoConstraints = false
        contentView.addSubview(rowStack)

        NSLayoutConstraint.activate([
            typeBadge.widthAnchor.constraint(equalToConstant: 44),
            typeBadge.heightAnchor.constraint(equalToConstant: 36),
            rowStack.leadingAnchor.constraint(equalTo: contentView.leadingAnchor, constant: 12),
            rowStack.trailingAnchor.constraint(equalTo: contentView.trailingAnchor, constant: -12),
            rowStack.centerYAnchor.constraint(equalTo: contentView.centerYAnchor)
        ])
    }
    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    func configureFile(_ url: URL) {
        let ext = url.pathExtension.isEmpty ? "文件" : url.pathExtension.uppercased()
        typeBadge.text = ext
        nameLabel.text = url.lastPathComponent
        let bytes = (try? url.resourceValues(forKeys: [.fileSizeKey]).fileSize).map(Int64.init) ?? 0
        sizeLabel.text = bytes > 0 ? ByteCountFormatter.string(fromByteCount: bytes, countStyle: .file) : "点按预览"
    }
}

private final class WorkTrashRestoreCell: UICollectionViewCell {
    private let titleLabel = UILabel()

    override init(frame: CGRect) {
        super.init(frame: frame)
        contentView.layer.cornerRadius = 14
        contentView.clipsToBounds = true
        contentView.backgroundColor = AppColors.secondaryBackground
        contentView.layer.borderWidth = 1
        if #available(iOS 13.0, *) {
            contentView.layer.borderColor = AppColors.separator.resolvedColor(with: traitCollection).cgColor
        } else {
            contentView.layer.borderColor = AppColors.separator.cgColor
        }

        titleLabel.font = .boldSystemFont(ofSize: 14)
        titleLabel.textColor = AppColors.brandLightText
        titleLabel.textAlignment = .center
        titleLabel.translatesAutoresizingMaskIntoConstraints = false
        contentView.addSubview(titleLabel)

        NSLayoutConstraint.activate([
            titleLabel.centerXAnchor.constraint(equalTo: contentView.centerXAnchor),
            titleLabel.centerYAnchor.constraint(equalTo: contentView.centerYAnchor)
        ])
    }
    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    func configure(_ count: Int) {
        titleLabel.text = "♻️ 图片回收站 · \(count) 张 · 点此全部恢复"
    }
}

final class ImagePreviewController: UIViewController, UIScrollViewDelegate, UIGestureRecognizerDelegate {
    private let workName: String
    private var urls: [URL]
    private var currentIndex: Int
    var onDelete: ((URL) -> String?)?
    var onImageUpdated: (() -> Void)?

    private let scrollView = UIScrollView()
    private let imageView = UIImageView()
    private var chrome: UnifiedPreviewChrome!
    private var userToggledLive = false
    private var swipeLeftRecognizer: UISwipeGestureRecognizer?
    private var swipeRightRecognizer: UISwipeGestureRecognizer?
    private var dismissPanGesture: UIPanGestureRecognizer?

    init(workName: String, urls: [URL], initialIndex: Int) {
        self.workName = workName
        self.urls = urls
        self.currentIndex = max(0, min(initialIndex, max(0, urls.count - 1)))
        super.init(nibName: nil, bundle: nil)
    }
    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    deinit { chrome?.stopLive() }

    override var prefersStatusBarHidden: Bool { false }
    override var preferredStatusBarStyle: UIStatusBarStyle { .lightContent }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = .black

        scrollView.frame = view.bounds
        scrollView.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        scrollView.backgroundColor = .black
        scrollView.minimumZoomScale = 1.0
        scrollView.maximumZoomScale = 3.5
        scrollView.showsHorizontalScrollIndicator = false
        scrollView.showsVerticalScrollIndicator = false
        scrollView.delegate = self
        view.addSubview(scrollView)

        imageView.frame = scrollView.bounds
        imageView.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        imageView.contentMode = .scaleAspectFit
        imageView.backgroundColor = .black
        imageView.clipsToBounds = true
        scrollView.addSubview(imageView)

        let swipeLeft = UISwipeGestureRecognizer(target: self, action: #selector(nextTapped))
        swipeLeft.direction = .left
        swipeLeft.delegate = self
        view.addGestureRecognizer(swipeLeft)
        self.swipeLeftRecognizer = swipeLeft

        let swipeRight = UISwipeGestureRecognizer(target: self, action: #selector(previousTapped))
        swipeRight.direction = .right
        swipeRight.delegate = self
        view.addGestureRecognizer(swipeRight)
        self.swipeRightRecognizer = swipeRight

        let dismissPan = UIPanGestureRecognizer(target: self, action: #selector(handleDismissPan(_:)))
        dismissPan.delegate = self
        view.addGestureRecognizer(dismissPan)
        self.dismissPanGesture = dismissPan

        scrollView.panGestureRecognizer.require(toFail: swipeLeft)
        scrollView.panGestureRecognizer.require(toFail: swipeRight)
        scrollView.panGestureRecognizer.require(toFail: dismissPan)

        let dbl = UITapGestureRecognizer(target: self, action: #selector(handleDoubleTap(_:)))
        dbl.numberOfTapsRequired = 2
        view.addGestureRecognizer(dbl)

        chrome = UnifiedPreviewChrome(hostView: view, isSourceMode: false)
        chrome.onPrev = { [weak self] in self?.previousTapped() }
        chrome.onNext = { [weak self] in self?.nextTapped() }
        chrome.onClose = { [weak self] in self?.closeTapped() }
        chrome.onLiveToggled = { [weak self] _ in self?.userToggledLive = true }
        chrome.onLiveFrame = { [weak self] zoom, ox, oy in
            guard let self = self, self.scrollView.zoomScale <= 1.03 else { return }
            let tx = (0.5 - ox) * self.view.bounds.width * max(0, zoom - 1.0)
            let ty = (0.5 - oy) * self.view.bounds.height * max(0, zoom - 1.0)
            self.imageView.transform = CGAffineTransform(translationX: tx, y: ty).scaledBy(x: zoom, y: zoom)
        }
        chrome.onLiveStop = { [weak self] in
            self?.imageView.transform = .identity
        }
        chrome.onDelete = { [weak self] in self?.confirmDeleteCurrent() }
        chrome.onAiEdit = { [weak self] in self?.aiEditCurrent() }
        chrome.onSave = { [weak self] liveOn in
            guard let self = self, self.currentIndex >= 0, self.currentIndex < self.urls.count else { return }
            let url = self.urls[self.currentIndex]
            UnifiedPreviewChrome.showToast(liveOn ? "正在保存实况图到相册…" : "正在保存图片到相册…", in: self.view)
            UnifiedPreviewChrome.saveFileToSystemAlbum(fileURL: url, asLive: liveOn) { ok, err in
                if ok {
                    UnifiedPreviewChrome.showToast(liveOn ? "✅ 已保存实况图到系统相册" : "✅ 已保存到系统相册", in: self.view)
                } else {
                    UnifiedPreviewChrome.showToast("存图失败：\(err ?? "请重试")", in: self.view)
                }
            }
        }
        chrome.onShare = { [weak self] liveOn in
            guard let self = self, self.currentIndex >= 0, self.currentIndex < self.urls.count else { return }
            UnifiedPreviewChrome.shareFile(from: self, sourceView: self.chrome.shareBtn, fileURL: self.urls[self.currentIndex], asLive: liveOn)
        }

        loadCurrentPage()
    }

    override func viewWillDisappear(_ animated: Bool) {
        super.viewWillDisappear(animated)
        chrome?.stopLive()
    }

    func viewForZooming(in scrollView: UIScrollView) -> UIView? { imageView }

    func scrollViewDidZoom(_ scrollView: UIScrollView) {
        if scrollView.zoomScale > 1.02 { imageView.transform = .identity }
    }

    func gestureRecognizerShouldBegin(_ gestureRecognizer: UIGestureRecognizer) -> Bool {
        if gestureRecognizer === swipeLeftRecognizer || gestureRecognizer === swipeRightRecognizer {
            return scrollView.zoomScale <= 1.05
        }
        if gestureRecognizer === dismissPanGesture {
            guard scrollView.zoomScale <= 1.05, let pan = dismissPanGesture else { return false }
            let vel = pan.velocity(in: view)
            return vel.y > abs(vel.x) * 1.25 && vel.y > 0
        }
        return true
    }

    @objc private func handleDismissPan(_ gesture: UIPanGestureRecognizer) {
        let trans = gesture.translation(in: view)
        let vel = gesture.velocity(in: view)
        switch gesture.state {
        case .changed:
            let dy = max(0, trans.y)
            scrollView.transform = CGAffineTransform(translationX: 0, y: dy)
            view.backgroundColor = UIColor.black.withAlphaComponent(max(0.25, 1.0 - dy / 340.0))
        case .ended, .cancelled:
            if trans.y > 100 || vel.y > 600 {
                closeTapped()
            } else {
                UIView.animate(withDuration: 0.2) {
                    self.scrollView.transform = .identity
                    self.view.backgroundColor = .black
                }
            }
        default:
            break
        }
    }

    @objc private func handleDoubleTap(_ gesture: UITapGestureRecognizer) {
        if scrollView.zoomScale > 1.05 {
            scrollView.setZoomScale(1.0, animated: true)
        } else {
            let pt = gesture.location(in: imageView)
            let w = imageView.frame.size.width / 2.5
            let h = imageView.frame.size.height / 2.5
            scrollView.zoom(to: CGRect(x: pt.x - w * 0.5, y: pt.y - h * 0.5, width: w, height: h), animated: true)
        }
    }

    private func loadCurrentPage() {
        guard !urls.isEmpty else { closeTapped(); return }
        currentIndex = max(0, min(currentIndex, urls.count - 1))
        scrollView.setZoomScale(1.0, animated: false)
        let url = urls[currentIndex]
        let longestSide = max(UIScreen.main.bounds.width, UIScreen.main.bounds.height) * UIScreen.main.scale
        imageView.image = downsampledImage(at: url, maxPixel: max(1200, longestSide))
        imageView.accessibilityLabel = url.lastPathComponent
        chrome.updateCounter("\(currentIndex + 1) / \(urls.count)", hasPrev: currentIndex > 0, hasNext: currentIndex < urls.count - 1)
        if !userToggledLive {
            chrome.setLiveState(AutoLivePreferences.isEnabled)
        }
    }

    private func confirmDeleteCurrent() {
        guard currentIndex >= 0, currentIndex < urls.count else { return }
        let idx = currentIndex
        let targetURL = urls[idx]
        let alert = UIAlertController(
            title: "移除第 \(idx + 1) 张图片？",
            message: "图片会进入本作品的图片回收站，保留 7 天。",
            preferredStyle: .alert
        )
        alert.addAction(UIAlertAction(title: "取消", style: .cancel))
        alert.addAction(UIAlertAction(title: "移到回收站", style: .destructive) { [weak self] _ in
            guard let self = self else { return }
            if let err = self.onDelete?(targetURL) {
                UnifiedPreviewChrome.showToast("删除失败：\(err)", in: self.view)
                return
            }
            UnifiedPreviewChrome.showToast("已移到回收站", in: self.view)
            self.urls.remove(at: idx)
            if self.urls.isEmpty {
                self.closeTapped()
            } else {
                self.currentIndex = max(0, min(idx, self.urls.count - 1))
                self.loadCurrentPage()
            }
        })
        present(alert, animated: true)
    }

    private func aiEditCurrent() {
        guard currentIndex >= 0, currentIndex < urls.count else { return }
        let targetURL = urls[currentIndex]
        guard let img = imageView.image ?? UIImage(contentsOfFile: targetURL.path) else {
            UnifiedPreviewChrome.showToast("无法读取图片", in: view)
            return
        }
        chrome.setLoadingStatus(visible: true, spinning: true, text: "连接电脑 AI…")
        OnlineGalleryClient.shared.importLocalAiEditImage(
            image: img,
            filename: targetURL.lastPathComponent,
            title: workName,
            deviceName: DeviceIdentity.name
        ) { [weak self] json, err in
            guard let self = self else { return }
            self.chrome.setLoadingStatus(visible: false, spinning: false, text: "")
            guard let json = json,
                  let wid = json["workId"] as? String, !wid.isEmpty else {
                UnifiedPreviewChrome.showToast(err ?? "请先连接电脑局域网以使用 AI 改图", in: self.view)
                return
            }
            let activeToken = (json["activeFile"] as? String) ?? targetURL.lastPathComponent
            let sheet = OnlineAiEditSheetController(
                workId: wid,
                workTitle: self.workName,
                pageIndex: 1,
                activeImageToken: activeToken,
                previewImage: img
            )
            sheet.modalPresentationStyle = .overFullScreen
            sheet.modalTransitionStyle = .crossDissolve
            sheet.onConfirmedImage = { [weak self] newImg in
                guard let self = self else { return }
                let isPng = targetURL.pathExtension.lowercased() == "png"
                let outData = isPng ? newImg.pngData() : newImg.jpegData(compressionQuality: 0.95)
                guard let data = outData else { return }
                do {
                    try data.write(to: targetURL, options: .atomic)
                    self.imageView.image = newImg
                    self.onImageUpdated?()
                    UnifiedPreviewChrome.showToast("✅ AI 改图已替换本地图片", in: self.view)
                } catch {
                    UnifiedPreviewChrome.showToast("写入失败：\(error.localizedDescription)", in: self.view)
                }
            }
            self.present(sheet, animated: true)
        }
    }

    @objc private func closeTapped() { chrome?.stopLive(); dismiss(animated: true) }

    @objc private func previousTapped() {
        if currentIndex > 0 { currentIndex -= 1; loadCurrentPage() }
    }

    @objc private func nextTapped() {
        if currentIndex + 1 < urls.count { currentIndex += 1; loadCurrentPage() }
    }
}


private final class FilePreviewController: QLPreviewController, QLPreviewControllerDataSource {
    private let url: URL
    init(url: URL) {
        self.url = url
        super.init(nibName: nil, bundle: nil)
        dataSource = self
    }
    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }
    func numberOfPreviewItems(in controller: QLPreviewController) -> Int { return 1 }
    func previewController(_ controller: QLPreviewController, previewItemAt index: Int) -> QLPreviewItem {
        return url as NSURL
    }
}

private func downsampledImage(at url: URL, maxPixel: CGFloat) -> UIImage? {
    let options = [kCGImageSourceShouldCache: false] as CFDictionary
    guard let source = CGImageSourceCreateWithURL(url as CFURL, options) else { return nil }
    let thumbnailOptions = [
        kCGImageSourceCreateThumbnailFromImageAlways: true,
        kCGImageSourceCreateThumbnailWithTransform: true,
        kCGImageSourceThumbnailMaxPixelSize: maxPixel,
        kCGImageSourceShouldCacheImmediately: true
    ] as CFDictionary
    guard let image = CGImageSourceCreateThumbnailAtIndex(source, 0, thumbnailOptions) else { return nil }
    return UIImage(cgImage: image)
}
