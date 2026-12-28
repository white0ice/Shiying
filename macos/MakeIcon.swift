/*
  拾影 · macOS 应用图标 · 蓝粉动感版
  在 macOS 的工作目录中运行 swift MakeIcon.swift
  生成 AppIcon.icns、AppIcon.png 和 AppIcon.iconset 中的各尺寸 PNG。
  所有路径按 1024 × 1024 画布绘制，左上角为坐标原点。
*/
import Foundation
import CoreGraphics
import ImageIO
import UniformTypeIdentifiers

private let rgb = CGColorSpace(name: CGColorSpace.sRGB)!
private typealias P = CGPoint
private typealias C = CGColor

private func color(_ hex: Int, _ alpha: CGFloat = 1) -> C {
    C(colorSpace: rgb, components: [
        CGFloat((hex >> 16) & 255) / 255, CGFloat((hex >> 8) & 255) / 255,
        CGFloat(hex & 255) / 255, alpha
    ])!
}

private func canvas(_ size: Int) -> CGContext {
    CGContext(data: nil, width: size, height: size, bitsPerComponent: 8,
              bytesPerRow: size * 4, space: rgb,
              bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
}

private extension CGContext {
    func layer(_ draw: () -> Void) {
        saveGState()
        draw()
        restoreGState()
    }
    func fill(_ path: CGPath, _ tint: C) {
        setFillColor(tint)
        addPath(path)
        fillPath(using: .evenOdd)
    }
    func line(_ path: CGPath, _ tint: C, _ width: CGFloat) {
        setStrokeColor(tint)
        setLineWidth(width)
        addPath(path)
        strokePath()
    }
    func clipTo(_ path: CGPath) {
        addPath(path)
        clip(using: .evenOdd)
    }
    func linear(_ a: P, _ b: P, _ colors: [C], _ stops: [CGFloat]? = nil) {
        let gradient = CGGradient(colorsSpace: rgb, colors: colors as CFArray, locations: stops)!
        drawLinearGradient(gradient, start: a, end: b,
                           options: [.drawsBeforeStartLocation, .drawsAfterEndLocation])
    }
    func light(_ center: P, _ radius: CGFloat, _ hex: Int, _ opacity: CGFloat) {
        let colors = [color(hex, opacity), color(hex, 0)]
        let gradient = CGGradient(colorsSpace: rgb, colors: colors as CFArray, locations: nil)!
        drawRadialGradient(gradient, startCenter: center, startRadius: 0, endCenter: center,
                           endRadius: radius, options: [])
    }
}

private func tile() -> CGPath {
    let p = CGMutablePath()
    p.move(to: P(x: 382, y: 100))
    for quarter in 0..<4 {
        let rotation = CGAffineTransform(translationX: 512, y: 512)
            .rotated(by: CGFloat(quarter) * .pi / 2).translatedBy(x: -512, y: -512)
        p.addLine(to: P(x: 642, y: 100), transform: rotation)
        p.addCurve(to: P(x: 815, y: 128), control1: P(x: 749, y: 100),
                   control2: P(x: 783, y: 111), transform: rotation)
        p.addCurve(to: P(x: 896, y: 209), control1: P(x: 850, y: 146),
                   control2: P(x: 878, y: 174), transform: rotation)
        p.addCurve(to: P(x: 924, y: 382), control1: P(x: 913, y: 241),
                   control2: P(x: 924, y: 275), transform: rotation)
    }
    p.closeSubpath()
    return p
}

private func arrow(_ small: Bool) -> CGPath {
    let p = CGMutablePath()
    p.move(to: P(x: 354, y: 488))
    p.addLine(to: P(x: 354, y: 317))
    p.addCurve(to: P(x: 438, y: 233), control1: P(x: 354, y: 253), control2: P(x: 374, y: 233))
    p.addLine(to: P(x: 586, y: 233))
    p.addCurve(to: P(x: 670, y: 317), control1: P(x: 650, y: 233), control2: P(x: 670, y: 253))
    p.addLine(to: P(x: 670, y: 488))
    p.addLine(to: P(x: 732, y: 488))
    p.addCurve(to: P(x: 762, y: 561), control1: P(x: 781, y: 488), control2: P(x: 796, y: 530))
    p.addLine(to: P(x: 564, y: 735))
    p.addQuadCurve(to: P(x: 460, y: 735), control: P(x: 512, y: 781))
    p.addLine(to: P(x: 262, y: 561))
    p.addCurve(to: P(x: 292, y: 488), control1: P(x: 228, y: 530), control2: P(x: 243, y: 488))
    p.closeSubpath()

    let hole = CGMutablePath()
    hole.move(to: P(x: 448, y: 336))
    hole.addCurve(to: P(x: 486, y: 313), control1: P(x: 448, y: 313), control2: P(x: 465, y: 301))
    hole.addLine(to: P(x: 591, y: 375))
    hole.addCurve(to: P(x: 591, y: 419), control1: P(x: 612, y: 387), control2: P(x: 612, y: 407))
    hole.addLine(to: P(x: 486, y: 481))
    hole.addCurve(to: P(x: 448, y: 458), control1: P(x: 465, y: 493), control2: P(x: 448, y: 481))
    hole.closeSubpath()
    let k = small ? 1.22 : 1.0
    p.addPath(hole, transform: CGAffineTransform(translationX: 512, y: 397)
        .scaledBy(x: k, y: k).translatedBy(x: -512, y: -397))
    return p
}

private func artwork(_ n: Int, small: Bool) -> CGImage {
    let g = canvas(n)
    let scale = CGFloat(n)/1024
    g.translateBy(x: 0, y: CGFloat(n))
    g.scaleBy(x: scale, y: -scale)
    let plate = tile()
    g.layer {
        g.setShadow(offset: CGSize(width: 0, height: -15 * scale), blur: 24 * scale, color: color(0x0B0E27, 0.25))
        g.fill(plate, color(0x3255EE))
    }
    g.layer {
        g.clipTo(plate)
        g.linear(P(x: 300, y: 95), P(x: 750, y: 924),
                 [color(0x0C92FF), color(0x004DFF), color(0x4850FF), color(0xEB288F), color(0xFF2478)],
                 [0, 0.33, 0.52, 0.73, 1])
        g.light(P(x: 160, y: 105), 500, 0x28EAFF, 0.72)
        g.light(P(x: 846, y: 150), 460, 0x193CFF, 0.62)
        let sweep = CGMutablePath()
        sweep.move(to: P(x: -5, y: 818))
        sweep.addCurve(to: P(x: 1000, y: 256), control1: P(x: 225, y: 756), control2: P(x: 603, y: 573))
        sweep.addLine(to: P(x: 1000, y: 1024))
        sweep.addLine(to: P(x: 0, y: 1024))
        sweep.closeSubpath()
        g.layer {
            g.clipTo(sweep)
            g.linear(P(x: 0, y: 780), P(x: 945, y: 420),
                     [color(0x07A3FF, 0.66), color(0xFF48BA, 0.38), color(0xFF4891, 0.94)])
            g.line(sweep, color(0xFFE2FA, 0.54), 6)
        }
        g.light(P(x: 328, y: 960), 425, 0x302AFF, 0.7)
        g.light(P(x: 820, y: 870), 402, 0xFF175F, 0.60)
        g.layer {
            let beam = CGMutablePath()
            beam.move(to: P(x: 135, y: 1040))
            beam.addQuadCurve(to: P(x: 1080, y: 380), control: P(x: 791, y: 647))
            beam.addLine(to: P(x: 1050, y: 536))
            beam.closeSubpath()
            g.clipTo(beam)
            g.linear(P(x: 566, y: 788), P(x: 960, y: 532),
                     [color(0xFFA9F3, 0), color(0xFFD5E6, 0.42)])
        }
        g.line(plate, color(0x13177F, 0.18), 20)
        g.line(plate, color(0xFFFFFF, 0.46), 10)
        g.layer {
            g.clipTo(plate.copy(strokingWithWidth: 32, lineCap: .round, lineJoin: .round, miterLimit: 1))
            g.linear(P(x: 510, y: 98), P(x: 510, y: 954),
                     [color(0xFFFFFF, 0.72), color(0xFFFFFF, 0), color(0xFFFFFF, 0),
                      color(0xDFBBFF, 0.45)], [0, 0.14, 0.80, 1])
        }
    }

    let symbol = arrow(small)
    g.layer {
        let s: CGFloat = small ? 1.08 : 1
        g.translateBy(x: small ? 512 : 527, y: 509)
        g.scaleBy(x: s, y: s)
        g.concatenate(CGAffineTransform(a: 1, b: 0, c: -0.18, d: 1, tx: 0, ty: 0))
        g.translateBy(x: -512, y: -494)
        if !small {
            for (x, y, w) in [(CGFloat(208), CGFloat(315), CGFloat(113)), (165, 392, 156)] {
                let trace = CGPath(roundedRect: CGRect(x: x, y: y, width: w, height: 44),
                                   cornerWidth: 22, cornerHeight: 22, transform: nil)
                g.layer {
                    g.clipTo(trace)
                    g.linear(P(x: x, y: y), P(x: x+w, y: y),
                             [color(0xBAF6FF, 0.15), color(0xFFFFFF, 0.96)])
                }
            }
        }
        g.layer {
            g.setShadow(offset: CGSize(width: 0, height: -21 * scale), blur: 30 * scale,
                        color: color(0x111574, 0.45))
            g.fill(symbol, color(0xC8D2FF))
        }
        g.layer {
            g.translateBy(x: 0, y: 8)
            g.fill(symbol, color(0xC6D3FF))
        }
        g.clipTo(symbol)
        g.linear(P(x: 402, y: 301), P(x: 623, y: 743),
                 [color(0xFFFFFF), color(0xF8FDFF), color(0xE1ECFF)])
        g.line(symbol, color(0xFFFFFF, 0.7), 10)
    }
    return g.makeImage()!
}

private func render(_ size: Int) -> CGImage {
    let image = artwork(max(size, 512), small: size <= 48)
    if image.width == size { return image }
    let scaled = canvas(size)
    scaled.interpolationQuality = .high
    scaled.draw(image, in: CGRect(x: 0, y: 0, width: size, height: size))
    return scaled.makeImage()!
}

private func save(_ image: CGImage, _ path: String) {
    let url = URL(fileURLWithPath: path)
    let destination = CGImageDestinationCreateWithURL(url as CFURL, UTType.png.identifier as CFString, 1, nil)!
    CGImageDestinationAddImage(destination, image, nil)
    precondition(CGImageDestinationFinalize(destination))
}

try FileManager.default.createDirectory(atPath: "AppIcon.iconset", withIntermediateDirectories: true)
for size in [16, 32, 128, 256, 512] {
    for scale in [1, 2] {
        let suffix = scale == 2 ? "@2x" : ""
        let image = render(size * scale)
        save(image, "AppIcon.iconset/icon_\(size)x\(size)\(suffix).png")
        if size * scale == 1024 { save(image, "AppIcon.png") }
    }
}
let task = Process()
task.executableURL = URL(fileURLWithPath: "/usr/bin/iconutil")
task.arguments = ["-c", "icns", "-o", "AppIcon.icns", "AppIcon.iconset"]
try task.run()
task.waitUntilExit()
precondition(task.terminationStatus == 0)
