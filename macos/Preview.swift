import SwiftUI
import AVKit

struct SpeedLines: View {
    var body: some View {
        Canvas { context, size in
            let x = size.width * 0.45
            let accents: [(CGFloat,CGFloat,CGFloat,CGFloat,Color)] = [
                (-205,123,374,3,.electric),(-170,129,340,1.5,.electric),
                (-122,118,315,18,.electric),(-85,111,288,6,.electric),
                (-35,109,295,3,.punch),(12,110,297,22,.punch),
                (70,95,248,6,.punch),(168,93,170,2,.punch)]
            for (offset,y,w,width,tint) in accents {
                let start = CGPoint(x:x+offset,y:y)
                let end = CGPoint(x:x+offset+w,y:y-0.36*w)
                var p = Path()
                p.move(to:start); p.addLine(to:end)
                let shading = GraphicsContext.Shading.linearGradient(
                    Gradient(colors:[tint.opacity(0.02),tint.opacity(width <= 6 ? 0.62 : 0.28),tint.opacity(0.015)]),
                    startPoint:start,endPoint:end)
                context.stroke(p,with:shading,style:StrokeStyle(lineWidth:width,lineCap:.round))
            }
        }.allowsHitTesting(false).accessibilityHidden(true)
    }
}

struct StyleToggle: View {
    @Binding var dark: Bool
    var body: some View {
        HStack(spacing:3) {
            ForEach([false,true],id:\.self) { night in
                Button { dark = night } label: {
                    Image(systemName: night ? "moon.stars.fill" : "sun.max.fill")
                        .font(.system(size:15,weight:.medium))
                        .foregroundStyle(dark == night ? (night ? Color.punch : .electric) : Color.secondary)
                        .frame(width:32,height:30)
                        .background(dark == night ? Color.panel : Color.clear,in:Capsule())
                        .shadow(color:.black.opacity(0.06),radius:2,y:1)
                }.buttonStyle(.plain)
                    .accessibilityLabel(night ? "夜间模式" : "白天模式")
                    .accessibilityAddTraits(dark == night ? .isSelected : [])
                    .help(night ? "切换到夜间模式" : "切换到白天模式")
            }
        }.padding(3).background(.primary.opacity(0.075),in:Capsule())
    }
}

struct Playback: View {
    let url: URL
    let title: String
    @Environment(\.dismiss) private var dismiss
    @State private var player: AVPlayer?
    @State private var failed = false
    var body: some View {
        VStack(spacing:12) {
            HStack {
                Text(title).font(.headline).lineLimit(1)
                Spacer()
                Button("完成") { dismiss() }.keyboardShortcut(.cancelAction)
            }
            if failed {
                Text("无法在线播放此视频，可以打开原网页查看。")
                    .frame(maxWidth:.infinity,maxHeight:.infinity)
            } else {
                VideoPlayer(player:player).clipShape(RoundedRectangle(cornerRadius:14))
            }
        }.padding(20).frame(width:588,height:550)
        .task {
            let p = AVPlayer(url:url)
            player = p; p.play()
            while !Task.isCancelled {
                if p.currentItem?.status == .failed { failed = true; return }
                try? await Task.sleep(for:.milliseconds(650))
            }
        }
        .onDisappear { player?.pause(); player?.replaceCurrentItem(with:nil); player = nil }
    }
}

struct PreviewImage: View {
    let file: URL?
    let poster: String?
    let site: Site
    @State private var image: NSImage?
    var body: some View {
        ZStack {
            LinearGradient(colors:[.electric,.iris,.punch],startPoint:.topLeading,endPoint:.bottomTrailing)
            if let image {
                Image(nsImage:image).resizable().scaledToFill().frame(width:160,height:132).blur(radius:14)
                Color.black.opacity(0.32)
                Image(nsImage:image).resizable().scaledToFit().frame(width:160,height:132)
            } else {
                SiteIcon(site:site,size:36).padding(18).background(Color.panel,in:RoundedRectangle(cornerRadius:18))
            }
        }.frame(width:160,height:132).clipShape(RoundedRectangle(cornerRadius:14,style:.continuous))
        .task(id:file?.absoluteString ?? poster) {
            image = nil
            if let file {
                let gen = AVAssetImageGenerator(asset:AVURLAsset(url:file))
                gen.appliesPreferredTrackTransform = true
                gen.maximumSize = CGSize(width:480,height:480)
                if let img = try? await gen.image(at:CMTime(seconds:0.35,preferredTimescale:600)), !Task.isCancelled {
                    image = NSImage(cgImage:img.image,size:.zero)
                }
            } else if let poster, let url = URL(string:poster), url.scheme == "https" {
                let config = URLSessionConfiguration.ephemeral
                config.httpCookieStorage = nil
                config.urlCredentialStorage = nil
                config.timeoutIntervalForRequest = 9
                let session = URLSession(configuration:config)
                defer { session.invalidateAndCancel() }
                if let (data,resp) = try? await session.data(from:url), data.count < 12_000_000,
                   resp.mimeType?.hasPrefix("image/") == true, !Task.isCancelled {
                    image = NSImage(data:data)
                }
            }
        }
    }
}

struct MediaPreview: View {
    @ObservedObject var model: Downloads
    let url: URL
    @State private var playing = false
    private var imageCount: Int { model.isAlbum ? (model.info?.imageCount ?? 0) : 0 }
    private var playerURL: URL? {
        guard imageCount == 0 else { return nil }
        if let file = model.previewSource { return file }
        if let u = model.info?.preview.flatMap(URL.init(string:)), u.scheme == "https" { return u }
        return nil
    }
    private var title: String { model.info?.title ?? (model.loading ? "正在读取作品…" : "暂时无法读取这条作品") }
    private var sourceInfo: String {
        var details = [model.currentSite.rawValue]
        if let author = model.info?.user, !author.isEmpty { details.append(author) }
        if imageCount == 0, let secs = model.info?.duration, secs > 0 && secs < 1e8 {
            let n = Int(secs.rounded())
            details.append(String(format:"%d:%02d",n/60,n%60))
        }
        if model.previewSource != nil { details.append("已保存到本地") }
        if imageCount == 0, model.info?.audio == false { details.append("原片无声音") }
        return details.joined(separator:"  ·  ")
    }
    private var modes: some View {
        HStack(spacing:5) {
            ForEach(MediaMode.allCases,id:\.self) { mode in
                let chosen = model.mode == mode
                let disabled = model.info?.audio == false && mode != .silent
                Button { model.mode = mode } label: {
                    HStack(spacing:6) {
                        Image(systemName:mode.symbol)
                        Text(mode.label).font(.system(size:13,weight:.semibold))
                    }
                    .foregroundStyle(chosen ? Color.white : Color.primary.opacity(disabled ? 0.33 : 0.83))
                    .padding(.horizontal,12).frame(height:34)
                    .background {
                        if chosen { Color.primaryFill }
                        else { Color.secondary.opacity(0.09) }
                    }.clipShape(RoundedRectangle(cornerRadius:9))
                }.buttonStyle(SoftButton(clear:true,radius:9))
                    .disabled(disabled).accessibilityAddTraits(chosen ? .isSelected : [])
            }
        }
    }
    var body: some View {
        HStack(spacing:18) {
            Button {
                if playerURL != nil { playing = true }
                else if !url.isFileURL { NSWorkspace.shared.open(url) }
            } label: {
                PreviewImage(file:model.previewSource,poster:model.showingVideo ? model.info?.videoThumbnail : model.info?.thumbnail,site:model.currentSite)
                    .overlay(alignment:.bottomTrailing) {
                        if imageCount > 0 {
                            Label("图文 · \(imageCount) 张",systemImage:"photo.on.rectangle.angled")
                                .font(.system(size:12,weight:.semibold)).foregroundStyle(.white)
                                .padding(.horizontal,10).padding(.vertical,5)
                                .background(.black.opacity(0.72),in:Capsule()).padding(8)
                        } else if playerURL != nil {
                            Image(systemName:"play.fill").font(.system(size:13)).foregroundStyle(.white)
                                .frame(width:32,height:32).background(.black.opacity(0.65),in:Circle()).padding(8)
                        }
                    }
            }.buttonStyle(.plain).accessibilityLabel(playerURL != nil ? "播放预览" : "在浏览器查看作品")
                .accessibilityValue(imageCount > 0 ? "图文，共 \(imageCount) 张" : "")
            VStack(alignment:.leading,spacing:9) {
                HStack(spacing:7) {
                    SiteIcon(site:model.currentSite,size:16)
                    Text(sourceInfo).font(.system(size:12,weight:.medium)).foregroundStyle(.secondary).lineLimit(1)
                    Spacer()
                    if model.info?.hasVideo == true {
                        Picker("下载内容",selection:$model.showingVideo) {
                            Text("图文").tag(false)
                            Text("视频").tag(true)
                        }.labelsHidden().pickerStyle(.segmented).frame(width:120)
                    }
                    if !url.isFileURL {
                        Button { NSWorkspace.shared.open(url) } label: {
                            Label("原网页",systemImage:"arrow.up.right.square").font(.system(size:12)).foregroundStyle(Color.tintInk)
                        }.buttonStyle(.plain).fixedSize()
                    }
                }
                Text(title).font(.system(size:18,weight:.bold)).lineLimit(2).truncationMode(.tail)
                if model.loading {
                    ProgressView().progressViewStyle(.linear).tint(Color.electric)
                } else if !model.problem.isEmpty {
                    Text(model.problem).font(.system(size:13)).foregroundStyle(.secondary).lineLimit(3)
                } else if imageCount > 0 {
                    Label("图片按顺序编号，与文案一起存入以作品标题命名的文件夹。",systemImage:"folder.fill")
                        .font(.system(size:13,weight:.medium)).foregroundStyle(Color.tintInk)
                        .lineLimit(2).frame(minHeight:34)
                } else { modes }
            }.frame(maxWidth:.infinity,alignment:.leading)
        }
        .sheet(isPresented:$playing) {
            if let play = playerURL { Playback(url:play,title:title) }
        }
    }
}
