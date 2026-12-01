import UIKit

/// The button owns the entire hit target. Its visible pill is inset vertically.
final class WorkCapsuleButton: UIButton {
    enum Action { case reset, copy, trash }
    private let pill = UIView()
    private static var font: UIFont { UIFontMetrics(forTextStyle: .footnote).scaledFont(for: .systemFont(ofSize: 13, weight: .medium)) }
    static var touchHeight: CGFloat { max(44, ceil(font.lineHeight) + 26) }
    override var intrinsicContentSize: CGSize { CGSize(width: super.intrinsicContentSize.width, height: Self.touchHeight) }
    override var isHighlighted: Bool { didSet { alpha = isHighlighted ? 0.7 : 1 } }
    override func layoutSubviews() {
        super.layoutSubviews()
        let h = max(34, Self.touchHeight - 10)
        pill.frame = CGRect(x: 0, y: (bounds.height-h)/2, width: bounds.width, height: h)
        pill.layer.cornerRadius = h/2
        sendSubviewToBack(pill)
    }
    func apply(_ action: Action, title: String) {
        func rgb(_ hex: Int) -> UIColor { UIColor(red: CGFloat(hex >> 16)/255, green: CGFloat((hex >> 8) & 255)/255, blue: CGFloat(hex & 255)/255, alpha: 1) }
        func color(_ light: Int, _ dark: Int) -> UIColor {
            if #available(iOS 13.0, *) { return UIColor { rgb($0.userInterfaceStyle == .dark ? dark : light) } }
            return rgb(light)
        }
        pill.isUserInteractionEnabled = false
        pill.backgroundColor = color(0xEBECEE, 0x34373A)
        insertSubview(pill, at: 0)
        setTitle(title, for: .normal)
        accessibilityLabel = title
        setTitleColor(action == .trash ? color(0xB45D5D, 0xEDA3A3) : color(0x34373A, 0xEAEBED), for: .normal)
        tintColor = action == .trash ? titleColor(for: .normal) : color(0x656A70, 0xBEC4CA)
        titleLabel?.font = Self.font
        titleLabel?.adjustsFontForContentSizeCategory = true
        imageEdgeInsets.right = 2
        titleEdgeInsets.left = 6
        let image = UIGraphicsImageRenderer(size: CGSize(width: 15, height: 15)).image { renderer in
            let ctx = renderer.cgContext
            ctx.scaleBy(x: 15.0/24, y: 15.0/24)
            ctx.setStrokeColor(UIColor.black.cgColor)
            ctx.setLineWidth(1.8); ctx.setLineJoin(.round); ctx.setLineCap(.round)
            func line(_ points: [CGPoint]) { ctx.addLines(between: points) }
            switch action {
            case .copy:
                ctx.addRect(CGRect(x: 8, y: 8, width: 13, height: 13)); line([CGPoint(x:16,y:8),CGPoint(x:16,y:3),CGPoint(x:3,y:3),CGPoint(x:3,y:16),CGPoint(x:8,y:16)])
            case .trash:
                line([CGPoint(x:3,y:6),CGPoint(x:21,y:6)]); line([CGPoint(x:6,y:6),CGPoint(x:7,y:21),CGPoint(x:17,y:21),CGPoint(x:18,y:6)]); line([CGPoint(x:9,y:6),CGPoint(x:9,y:3),CGPoint(x:15,y:3),CGPoint(x:15,y:6)])
            case .reset:
                ctx.addArc(center: CGPoint(x:12,y:12), radius: 9, startAngle: .pi, endAngle: 2.3, clockwise: false); line([CGPoint(x:3,y:5),CGPoint(x:3,y:12),CGPoint(x:10,y:12)])
            }
            ctx.strokePath()
        }
        setImage(image.withRenderingMode(.alwaysTemplate), for: .normal)
    }
}
