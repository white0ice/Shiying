import SwiftUI
import AppKit
import AVFoundation
import ImageIO

extension Color {
    static let electric = Color(red:0.05,green:0.38,blue:0.99)
    static let iris = Color(red:0.32,green:0.29,blue:0.97)
    static let punch = Color(red:1,green:0.12,blue:0.50)
    static let primaryFill = LinearGradient(stops:[
        .init(color:Color(red:0.04,green:0.33,blue:0.94),location:0),
        .init(color:Color(red:0.29,green:0.27,blue:0.96),location:0.56),
        .init(color:Color(red:0.83,green:0.06,blue:0.45),location:1)
    ], startPoint:.leading, endPoint:.trailing)
    static let panel = Color(nsColor: NSColor(name:nil) { appearance in
        appearance.bestMatch(from:[.darkAqua, .aqua]) == .darkAqua ? NSColor(red:0.093,green:0.115,blue:0.195,alpha:1) : NSColor.white
    })
    static let tintInk = Color(nsColor: NSColor(name:nil) { appearance in
        appearance.bestMatch(from:[.darkAqua, .aqua]) == .darkAqua ? NSColor(red:0.61,green:0.69,blue:1,alpha:1) : NSColor(red:0.22,green:0.27,blue:0.82,alpha:1)
    })
}

struct Panel: ViewModifier {
    func body(content: Content) -> some View {
        content.background(Color.panel,in:RoundedRectangle(cornerRadius:19,style:.continuous))
            .overlay(RoundedRectangle(cornerRadius:19,style:.continuous).stroke(.primary.opacity(0.08),lineWidth:1))
            .shadow(color:.black.opacity(0.04),radius:10,y:4)
    }
}

struct SoftButton: ButtonStyle {
    var primary = false
    var clear = false
    var radius: CGFloat = 10
    @State private var over = false
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .contentShape(Rectangle())
            .foregroundStyle(primary ? .white : .primary)
            .background {
                if primary { Color.primaryFill }
                else { Color.primary.opacity(clear ? 0 : 0.052) }
            }
            .background(.clear)
            .overlay(Color.primary.opacity(configuration.isPressed ? 0.14 : over ? 0.065 : 0).allowsHitTesting(false))
            .clipShape(RoundedRectangle(cornerRadius:radius, style:.continuous))
            .shadow(color:primary ? .iris.opacity(0.20) : .clear,radius:5,y:2)
            .scaleEffect(configuration.isPressed ? 0.985 : 1)
            .onHover { over = $0 }
    }
}

struct ActionIcon: View {
    let symbol: String
    let title: String
    let action: () -> Void
    var body: some View {
        Button(action:action) {
            Image(systemName:symbol).font(.system(size:15, weight:.medium)).frame(width:34,height:34)
        }
        .buttonStyle(SoftButton(clear:true)).help(title).accessibilityLabel(title)
    }
}

struct SiteIcon: View {
    let site: Site
    var size: CGFloat = 19
    private var color: Color {
        switch site {
        case .instagram: return Color(red:0.89,green:0.17,blue:0.42)
        case .xiaohongshu, .youtube, .pinterest: return Color(red:0.96,green:0.06,blue:0.16)
        case .bilibili: return Color(red:0.03,green:0.62,blue:0.85)
        case .facebook, .vimeo: return .blue
        case .reddit: return .orange
        default: return .primary
        }
    }
    private static let icons: [Site:NSImage] = Dictionary(uniqueKeysWithValues:Site.allCases.compactMap { site -> (Site,NSImage)? in
        guard let url = Bundle.main.url(forResource:site.icon,withExtension:"svg",subdirectory:"Icons"),
              let image = NSImage(contentsOf:url) else { return nil }
        image.isTemplate = true
        return (site,image)
    })
    @ViewBuilder var body: some View {
        if let image = Self.icons[site] {
            let logo = Image(nsImage:image).renderingMode(.template).resizable().scaledToFit()
            ZStack {
                if site == .douyin || site == .tiktok {
                    logo.foregroundStyle(.cyan).offset(x:-size*0.05,y:-size*0.03)
                    logo.foregroundStyle(.pink).offset(x:size*0.05,y:size*0.03)
                }
                logo.foregroundStyle(color)
            }.frame(width:size,height:size).accessibilityHidden(true)
        } else {
            Image(systemName:"globe").resizable().scaledToFit().frame(width:size,height:size).foregroundStyle(.secondary).accessibilityHidden(true)
        }
    }
}

struct PlatformHelp: View {
    var body: some View {
        VStack(alignment:.leading,spacing:17) {
            Text("常用平台").font(.system(size:19,weight:.semibold))
            LazyVGrid(columns:[GridItem(.flexible()),GridItem(.flexible()),GridItem(.flexible())],alignment:.leading,spacing:15) {
                ForEach(Site.allCases, id:\.self) { site in
                    HStack(spacing:8) { SiteIcon(site:site); Text(site.rawValue).font(.system(size:13,weight:.medium)) }
                }
            }
            Divider()
            Text("使用方法").font(.headline)
            Text("粘贴公开链接或分享文案会自动进入预览。多条链接请换行，可以逐条选择画质或批量下载。按 ⌘ ↩ 保存当前作品。")
            Text("抖音、小红书、Instagram 和 X 的公开图文按作品标题建文件夹，依次保存图片和文案。没有标题时取文案首句，同名自动加编号。图文和视频混合的帖子可在预览页切换。")
            Text("在线画质由网站提供。本地视频可另存较低分辨率、提取 M4A 声音或保存无声版本。需要登录或验证的作品可能无法保存。")
            Text("仅下载你有权保存的内容。拾影不读取浏览器的登录信息。")
                .foregroundStyle(.secondary)
        }.font(.system(size:13)).lineSpacing(3).padding(22).frame(width:438).fixedSize(horizontal:false,vertical:true)
    }
}

struct Thumbnail: View {
    let url: URL
    @State private var image: NSImage?
    @State private var duration = ""
    nonisolated private static func albumCover(_ folder: URL) -> (CGImage?, Int) {
        let files = (try? FileManager.default.contentsOfDirectory(at:folder,includingPropertiesForKeys:[.isRegularFileKey,.isSymbolicLinkKey])) ?? []
        let pictures = files.filter {
            guard $0.lastPathComponent.range(of:#"^[0-9]+\.(jpg|webp|png)$"#,options:.regularExpression) != nil,
                  let attrs = try? $0.resourceValues(forKeys:[.isRegularFileKey,.isSymbolicLinkKey]) else { return false }
            return attrs.isRegularFile == true && attrs.isSymbolicLink != true
        }
        guard let first = pictures.min(by: { $0.lastPathComponent < $1.lastPathComponent }),
              let source = CGImageSourceCreateWithURL(first as CFURL,nil) else { return (nil,pictures.count) }
        let options = [kCGImageSourceCreateThumbnailFromImageAlways:true,
                       kCGImageSourceCreateThumbnailWithTransform:true,
                       kCGImageSourceThumbnailMaxPixelSize:360] as CFDictionary
        return (CGImageSourceCreateThumbnailAtIndex(source,0,options),pictures.count)
    }
    var body: some View {
        ZStack {
            Color(white:0.14)
            if let image {
                if image.size.height > image.size.width {
                    Image(nsImage:image).resizable().scaledToFill().frame(width:94,height:59).blur(radius:9)
                    Color.black.opacity(0.32)
                    Image(nsImage:image).resizable().scaledToFit().frame(width:94,height:59)
                } else {
                    Image(nsImage:image).resizable().scaledToFill().frame(width:94,height:59).clipped()
                }
            } else {
                Image(systemName:url.hasDirectoryPath ? "photo.stack" : "film").foregroundStyle(.white.opacity(0.7)).font(.title3)
            }
        }
        .frame(width:94,height:59)
        .overlay(alignment:.bottomTrailing) {
            if !duration.isEmpty {
                Text(duration).font(.system(size:10,weight:.medium)).monospacedDigit()
                    .foregroundStyle(.white).padding(.horizontal,4).padding(.vertical,2)
                    .background(.black.opacity(0.62),in:RoundedRectangle(cornerRadius:4)).padding(4)
            }
        }
        .clipShape(RoundedRectangle(cornerRadius:9,style:.continuous))
        .task(id:url) {
            if url.hasDirectoryPath {
                let (first, count) = await Task.detached { Self.albumCover(url) }.value
                guard !Task.isCancelled else { return }
                if let first { image = NSImage(cgImage:first,size:.zero) }
                duration = count > 0 ? "\(count) 张" : ""
                return
            }
            let asset = AVURLAsset(url:url)
            let seconds = (try? await asset.load(.duration).seconds) ?? 0
            if seconds.isFinite, seconds > 0, seconds < 1e8 {
                let n = Int(seconds.rounded())
                duration = n < 3600 ? String(format:"%d:%02d",n/60,n%60) : String(format:"%d:%02d:%02d",n/3600,n/60%60,n%60)
            }
            let g = AVAssetImageGenerator(asset:asset)
            g.appliesPreferredTrackTransform = true
            g.maximumSize = CGSize(width:360,height:360)
            if let thumb = try? await g.image(at:CMTime(seconds:0.4,preferredTimescale:600)), !Task.isCancelled {
                image = NSImage(cgImage:thumb.image,size:.zero)
            }
        }
        .accessibilityHidden(true)
    }
}

struct JobRow: View {
    @ObservedObject var model: Downloads
    let job: Job
    @State private var missing = false
    private var sizeText: String {
        guard let u = job.file, let bytes = try? u.resourceValues(forKeys:[.fileSizeKey]).fileSize else { return "" }
        return ByteCountFormatter.string(fromByteCount:Int64(bytes),countStyle:.file)
    }
    private func openFile(_ file: URL, reveal: Bool = false) {
        guard FileManager.default.fileExists(atPath:file.path) else { missing = true; return }
        if reveal { NSWorkspace.shared.activateFileViewerSelecting([file]) }
        else if !NSWorkspace.shared.open(file) { NSWorkspace.shared.activateFileViewerSelecting([file]) }
    }
    var body: some View {
        HStack(spacing:15) {
            if let file = job.file {
                Button { openFile(file) } label: {
                    if !file.hasDirectoryPath && file.pathExtension.lowercased() == "m4a" {
                        Image(systemName:"waveform").font(.title2).foregroundStyle(.white)
                            .frame(width:94,height:59).background(Color.primaryFill,in:RoundedRectangle(cornerRadius:9))
                    } else { Thumbnail(url:file) }
                }.buttonStyle(.plain).accessibilityLabel(file.hasDirectoryPath ? "打开图文文件夹" : "播放文件")
            } else {
                SiteIcon(site:job.site,size:26).frame(width:94,height:59)
                    .background(.secondary.opacity(0.08),in:RoundedRectangle(cornerRadius:9))
            }
            VStack(alignment:.leading,spacing:7) {
                Text(job.title).font(.system(size:15,weight:.semibold)).lineLimit(1).truncationMode(.middle)
                if let file = job.file {
                    HStack(spacing:8) {
                        if job.site != .web { SiteIcon(site:job.site,size:14); Text(job.site.rawValue); Text("·") }
                        if file.hasDirectoryPath {
                            Text("图文")
                        } else {
                            Text(file.pathExtension.uppercased())
                            Text("·")
                            Text(sizeText)
                        }
                        HStack(spacing:4) {
                            Image(systemName:"checkmark.circle.fill").foregroundStyle(Color.electric)
                            Text(job.message)
                        }.padding(.leading,5)
                    }.font(.system(size:12)).foregroundStyle(.secondary).lineLimit(1)
                } else {
                    HStack(spacing:6) {
                        if job.stage == .failed { Image(systemName:"exclamationmark.circle.fill").foregroundStyle(.orange) }
                        if job.stage == .running && job.fraction == nil { ProgressView().controlSize(.small) }
                        Text(job.message).lineLimit(2).fixedSize(horizontal:false,vertical:true)
                        if let f = job.fraction, job.busy {
                            Spacer()
                            Text("\(Int(f * 100))%").monospacedDigit()
                        }
                    }.font(.system(size:12)).foregroundStyle(.secondary)
                    if let f = job.fraction, job.busy { ProgressView(value:f).tint(.iris) }
                }
            }.frame(maxWidth:.infinity,alignment:.leading)
            HStack(spacing:6) {
                if let u = job.file {
                    if u.hasDirectoryPath {
                        ActionIcon(symbol:"folder.fill",title:"打开图文文件夹") { openFile(u) }
                    } else {
                        if u.pathExtension.lowercased() != "m4a" {
                            ActionIcon(symbol:"slider.horizontal.3",title:"预览、改画质或提取声音") { model.showFile(job) }
                        }
                        ActionIcon(symbol:"play.fill",title:"播放") { openFile(u) }
                        ActionIcon(symbol:"folder",title:"在访达中显示") { openFile(u,reveal:true) }
                    }
                } else if job.busy {
                    ActionIcon(symbol:"xmark.circle",title:"取消下载") { model.cancel(job.id) }
                        .disabled(job.stage == .stopping)
                } else {
                    Button { model.retry(job.id) } label: {
                        Label("重试",systemImage:"arrow.clockwise").padding(.horizontal,10).frame(height:32)
                    }.buttonStyle(SoftButton())
                    ActionIcon(symbol:"xmark",title:"移除此条记录") { model.dismiss(job.id) }
                }
            }
        }.padding(.vertical,13).padding(.horizontal,18)
        .alert("文件已移动或不可用",isPresented:$missing) { Button("知道了",role:.cancel) {} }
    }
}
