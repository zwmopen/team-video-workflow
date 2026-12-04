import UIKit

private final class ChannelButton: UIButton {
    var tapped: (() -> Void)?
    @objc func fire() { tapped?() }
}

final class TransferChannelSettingsView: UIViewController {
    private typealias Pref = TransferChannelPreferences
    private let scroll = UIScrollView(), body = UIStackView()
    private let channels: [TransferChannel] = [.usb, .lan, .p2p, .r2]
    private let names = ["USB", "局域网", "P2P", "R2 云端"]
    private let strategies: [RemoteTransportStrategy] = [.auto, .usbFirst, .lanFirst, .p2pFirst, .r2First]
    private var sorting = false, panel: TransferChannel?
    private var results = [TransferChannel: String](), pending = [TransferChannel: UUID]()
    private var orderRows = [UIView](), dragging: UIView?
    private var originalCenter = CGPoint.zero
    private var observer: NSObjectProtocol?
    private var oldBarHidden = false

    override func viewDidLoad() {
        super.viewDidLoad()
        title = "连接方式"; view.backgroundColor = AppColors.background
        let back = button("", "返回") { [weak self] in
            guard let self = self else { return }; if self.navigationController?.popViewController(animated: true) == nil { self.dismiss(animated: true) }
        }
        let image = UIGraphicsImageRenderer(size: CGSize(width: 22, height: 22)).image { ctx in
            let c = ctx.cgContext; c.scaleBy(x: 22/24.0, y: 22/24.0); c.setLineWidth(1.6); c.setLineCap(.round); c.setLineJoin(.round); c.move(to: CGPoint(x: 15,y: 5)); c.addLine(to: CGPoint(x: 8,y: 12)); c.addLine(to: CGPoint(x: 15,y: 19)); c.strokePath()
        }; back.setImage(image.withRenderingMode(.alwaysTemplate), for: .normal); back.tintColor = AppColors.text
        back.widthAnchor.constraint(equalToConstant: 44).isActive = true; back.heightAnchor.constraint(equalToConstant: 44).isActive = true
        let header = line([back,label("连接方式", 19, true)]); header.spacing = 8
        for v in [header,scroll] { view.addSubview(v); v.translatesAutoresizingMaskIntoConstraints = false }
        body.axis = .vertical; body.spacing = 10; scroll.addSubview(body); body.translatesAutoresizingMaskIntoConstraints = false
        let safe = view.safeAreaLayoutGuide, content = scroll.contentLayoutGuide
        NSLayoutConstraint.activate([header.topAnchor.constraint(equalTo: safe.topAnchor),header.leadingAnchor.constraint(equalTo: safe.leadingAnchor,constant: 8),header.trailingAnchor.constraint(equalTo: safe.trailingAnchor),header.heightAnchor.constraint(equalToConstant: 56),scroll.topAnchor.constraint(equalTo: header.bottomAnchor),scroll.leadingAnchor.constraint(equalTo: safe.leadingAnchor),scroll.trailingAnchor.constraint(equalTo: safe.trailingAnchor),scroll.bottomAnchor.constraint(equalTo: safe.bottomAnchor),body.topAnchor.constraint(equalTo: content.topAnchor,constant: 8),body.leadingAnchor.constraint(equalTo: content.leadingAnchor,constant: 16),body.trailingAnchor.constraint(equalTo: content.trailingAnchor,constant: -16),body.bottomAnchor.constraint(equalTo: content.bottomAnchor,constant: -20),body.widthAnchor.constraint(equalTo: scroll.frameLayoutGuide.widthAnchor,constant: -32)])
        observer = NotificationCenter.default.addObserver(forName: Pref.didChange, object: nil, queue: .main) { [weak self] note in
            if let ch = note.object as? TransferChannel { self?.pending[ch] = nil; self?.results[ch] = nil }; self?.render()
        }
    }
    deinit { if let observer = observer { NotificationCenter.default.removeObserver(observer) } }
    override func viewWillAppear(_ animated: Bool) { super.viewWillAppear(animated); oldBarHidden = navigationController?.isNavigationBarHidden ?? false; navigationController?.setNavigationBarHidden(true, animated: false); render() }
    override func viewWillDisappear(_ animated: Bool) { super.viewWillDisappear(animated); navigationController?.setNavigationBarHidden(oldBarHidden, animated: false) }
    private func name(_ ch: TransferChannel) -> String { names[channels.firstIndex(of: ch)!] }
    private func label(_ text: String, _ size: CGFloat = 15, _ bold: Bool = false) -> UILabel { let v = UILabel(); v.text = text; v.numberOfLines = 0; v.font = .systemFont(ofSize: size, weight: bold ? .semibold : .regular); v.textColor = AppColors.text; return v }
    private func button(_ text: String, _ hint: String, _ action: @escaping () -> Void) -> ChannelButton { let b = ChannelButton(type: .system); b.setTitle(text, for: .normal); b.tintColor = AppColors.text; b.accessibilityLabel = hint; b.tapped = action; b.addTarget(b, action: #selector(ChannelButton.fire), for: .touchUpInside); b.setContentCompressionResistancePriority(.required, for: .horizontal); return b }
    private func line(_ views: [UIView]) -> UIStackView { let s = UIStackView(arrangedSubviews: views); s.spacing = 6; s.alignment = .center; return s }
    private func group(_ title: String) -> UIStackView { body.addArrangedSubview(label(title,14,true)); let s = UIStackView(); s.axis = .vertical; s.isLayoutMarginsRelativeArrangement = true; s.layoutMargins = UIEdgeInsets(top: 3,left: 10,bottom: 3,right: 10); let bg = UIView(); bg.backgroundColor = AppColors.secondaryBackground; bg.layer.cornerRadius = 12; s.insertSubview(bg, at: 0); bg.translatesAutoresizingMaskIntoConstraints = false; NSLayoutConstraint.activate([bg.topAnchor.constraint(equalTo: s.topAnchor),bg.bottomAnchor.constraint(equalTo: s.bottomAnchor),bg.leadingAnchor.constraint(equalTo: s.leadingAnchor),bg.trailingAnchor.constraint(equalTo: s.trailingAnchor)]); body.addArrangedSubview(s); return s }
    private func row(_ group: UIStackView, _ views: [UIView]) -> UIStackView { if !group.arrangedSubviews.isEmpty { let divider = UIView(); divider.backgroundColor = AppColors.sharedBackground; divider.heightAnchor.constraint(equalToConstant: 1/UIScreen.main.scale).isActive = true; group.addArrangedSubview(divider) }; let s = line(views); s.heightAnchor.constraint(greaterThanOrEqualToConstant: 44).isActive = true; group.addArrangedSubview(s); return s }
    private func icon(_ i: Int) -> UIView { if #available(iOS 13.0, *) { let v = UIImageView(image: UIImage(systemName: ["arrow.clockwise","cable.connector","wifi","link","cloud"][i])); v.tintColor = AppColors.text; v.contentMode = .scaleAspectFit; v.widthAnchor.constraint(equalToConstant: 19).isActive = true; return v }; return label(["↻","⇄","⌁","∞","☁"][i]) }
    private func render() {
        dragging = nil; orderRows = []; body.arrangedSubviews.forEach { $0.removeFromSuperview() }
        let priorities = group("传送优先级"), strategy = RemoteRelayProfile.transportStrategy
        for (i, item) in strategies.enumerated() {
            let text = i == 0 ? "自动选择" : names[i-1] + "优先"
            let choose = button(text,text) { [weak self] in RemoteRelayProfile.transportStrategy = item; self?.render() }; choose.contentHorizontalAlignment = .left
            if item == strategy { choose.accessibilityTraits.insert(.selected) }
            let end: UIView = i == 0 ? button(sorting ? "⌄" : "›","自动排序") { [weak self] in guard let self = self else { return }; self.sorting.toggle(); self.panel = nil; self.render() } : UIView(); end.widthAnchor.constraint(equalToConstant: 32).isActive = true
            _ = row(priorities,[icon(i),choose,label(item == strategy ? "✓" : ""),end]); choose.setContentHuggingPriority(.defaultLow, for: .horizontal)
            if i == 0 && sorting { addOrder(priorities) }
        }
        let channelGroup = group("传送通道")
        for (i,ch) in channels.enumerated() {
            let enabled = Pref.isEnabled(ch), toggle = button("",name(ch)) { [weak self] in
                guard let self = self else { return }; if !Pref.setEnabled(!Pref.isEnabled(ch), for: ch) { self.panel = ch; self.sorting = false; self.results[ch] = "未取得服务端额度保护授权，无法启用。" }; self.render()
            }
            toggle.accessibilityValue = enabled ? "开启" : "关闭"; toggle.layer.cornerRadius = 13; toggle.backgroundColor = enabled ? .systemGreen : .gray
            toggle.widthAnchor.constraint(equalToConstant: 44).isActive = true; toggle.heightAnchor.constraint(equalToConstant: 26).isActive = true
            let knob = UIView(frame: CGRect(x: enabled ? 20 : 2,y: 2,width: 22,height: 22)); knob.isUserInteractionEnabled = false; knob.backgroundColor = .white; knob.layer.cornerRadius = 11; toggle.addSubview(knob)
            let config = button("⚙",name(ch)+"设置") { [weak self] in guard let self = self else { return }; self.sorting = false; self.panel = self.panel == ch ? nil : ch; self.render() }; config.widthAnchor.constraint(equalToConstant: 32).isActive = true
            _ = row(channelGroup,[icon(i+1),label(name(ch)),toggle,config]); if panel == ch { addConfig(ch,channelGroup) }
        }
        let actual = group("实际传送顺序"), candidates = Pref.orderedChannels(strategy: strategy).filter { Pref.isEnabled($0) }
        if candidates.isEmpty { _ = row(actual,[label("所有通道均已关闭，无法传送文件。")]); return }
        let chips = candidates.enumerated().flatMap { i,ch -> [UIView] in let chip = label(" " + name(ch) + " ",12); chip.backgroundColor = AppColors.sharedBackground; chip.layer.cornerRadius = 7; chip.clipsToBounds = true; return i == 0 ? [chip] : [label("→",12),chip] }; _ = row(actual,chips + [UIView()]); let idx = strategies.firstIndex(of: strategy) ?? 0
        _ = row(actual,[label(idx > 0 && !Pref.isEnabled(channels[idx-1]) ? "已选优先通道关闭，自动跳过，保留原选择。" : "按当前策略尝试已启用的通道，不代表已经连接。",13)])
        let pcGroup = group("电脑相册连接")
        let currentBase = OnlineGalleryClient.shared.resolveBaseUrl()
        _ = row(pcGroup, [label("当前地址：" + (currentBase.isEmpty ? "自动发现中" : currentBase), 13)])
        _ = row(pcGroup, [button("设置 / 探测电脑地址  ›", "设置或探测电脑在线相册地址") { [weak self] in
            guard let self = self else { return }
            let vc = ServerAddressSettingsViewController()
            if let nav = self.navigationController {
                nav.pushViewController(vc, animated: true)
            } else {
                self.present(UINavigationController(rootViewController: vc), animated: true)
            }
        }])
    }
    private func addOrder(_ group: UIStackView) {
        let order = Pref.autoOrder
        for (i,ch) in order.enumerated() { let up = button("↑","上移"+name(ch)) { [weak self] in self?.move(i,i-1) }; let down = button("↓","下移"+name(ch)) { [weak self] in self?.move(i,i+1) }; up.isEnabled = i > 0; down.isEnabled = i+1 < order.count
            let r = row(group,[label("\(i+1)   ≡   " + name(ch) + (Pref.isEnabled(ch) ? "" : "（关闭）"),14),up,down]); orderRows.append(r); r.addGestureRecognizer(UILongPressGestureRecognizer(target: self, action: #selector(drag(_:)))) }
        _ = row(group,[button("恢复默认顺序","恢复默认顺序") { [weak self] in guard let self = self else { return }; Pref.setAutoOrder(self.channels); self.render() }])
    }
    private func move(_ a: Int,_ b: Int) { var order = Pref.autoOrder; guard order.indices.contains(a),order.indices.contains(b),a != b else { return }; let ch = order.remove(at: a); order.insert(ch,at: b); Pref.setAutoOrder(order); render() }
    @objc private func drag(_ g: UILongPressGestureRecognizer) { guard let v = g.view, let parent = v.superview, let index = orderRows.firstIndex(of: v) else { return }; let y = g.location(in: parent).y
        switch g.state { case .began: dragging = v; originalCenter = v.center; v.layer.zPosition = 1; v.backgroundColor = AppColors.secondaryBackground; UISelectionFeedbackGenerator().selectionChanged()
        case .changed: guard dragging === v else { return }; v.transform = CGAffineTransform(translationX: 0,y: y-originalCenter.y)
        case .ended: guard dragging === v else { return }; let target = orderRows.indices.min { abs(orderRows[$0].center.y-y) < abs(orderRows[$1].center.y-y) } ?? index; v.transform = .identity; v.layer.zPosition = 0; dragging = nil; move(index,target)
        default: v.transform = .identity; v.layer.zPosition = 0; dragging = nil }
    }
    private func addConfig(_ ch: TransferChannel,_ group: UIStackView) { let enabled = Pref.isEnabled(ch); _ = row(group,[label(name(ch)+"设置",15,true),button("关闭","收起配置") { [weak self] in self?.panel = nil; self?.render() }]); _ = row(group,[label("通道状态：" + (enabled ? "已启用" : "已关闭"))]); let seconds = Pref.timeout(for: ch); let slider = UISlider(); slider.minimumValue = 3; slider.maximumValue = 60; slider.value = Float(seconds); slider.tag = channels.firstIndex(of: ch)!; slider.isContinuous = false; let timeoutLabel = "请求超时"; slider.accessibilityLabel = timeoutLabel; slider.addTarget(self, action: #selector(setTimeout(_:)), for: .valueChanged); _ = row(group,[label(timeoutLabel),slider,label("\(Int(seconds)) 秒",13)])
        let probe = button("检测连接","检测"+name(ch)+"连接") { [weak self] in self?.probe(ch) }; probe.isEnabled = enabled && pending[ch] == nil; _ = row(group,[probe,label(results[ch] ?? (enabled ? "检测不可用：尚无已授权的专用检测端点" : "已关闭，不会发起检测"),13)])
        if ch == .r2 { _ = row(group,[label(RemoteRelayProfile.load() == nil ? "授权配置：本机尚未配置" : "授权配置：本机已配置，授权有效性未验证",13)]); _ = row(group,[label("本月用量、当前存储：请在详情刷新授权统计",13)]); _ = row(group,[button("Cloudflare R2 详情  ›","Cloudflare R2 详情") { [weak self] in self?.navigationController?.pushViewController(R2DetailView(), animated: true) }]) }
    }
    @objc private func setTimeout(_ slider: UISlider) { Pref.setTimeout(TimeInterval(slider.value.rounded()), for: channels[slider.tag]); render() }
    private func probe(_ ch: TransferChannel) { guard Pref.isEnabled(ch),pending[ch] == nil else { return }; if #available(iOS 13.0, *) { let token = UUID(); pending[ch] = token; results[ch] = "正在检查检测条件…"; render(); Task { [weak self] in let text = await Pref.probe(ch); guard let self = self,self.pending[ch] == token else { return }; self.pending[ch] = nil; self.results[ch] = Pref.isEnabled(ch) ? text : nil; self.render() } } else { results[ch] = "此系统版本不支持检测"; render() } }
}
