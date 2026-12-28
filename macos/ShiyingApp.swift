import SwiftUI
import AppKit

@main
struct ShiyingApp: App {
    @StateObject private var model = Downloads()
    @NSApplicationDelegateAdaptor(AppDelegate.self) var delegate
    var body: some Scene {
        Window("拾影",id:"main") {
            ContentView(model:model)
                .onAppear { delegate.model = model }
        }
        .windowStyle(.hiddenTitleBar)
        .windowResizability(.contentMinSize)
        .defaultSize(width:860,height:703)
        .commands {
            CommandGroup(after:.newItem) {
                Button("粘贴作品链接") { model.paste() }.keyboardShortcut("v",modifiers:[.command,.shift])
                Button("开始下载") { model.enqueue() }.keyboardShortcut(.return,modifiers:.command)
                Divider()
                Button("选择保存位置…") { model.chooseFolder() }.keyboardShortcut("d",modifiers:[.shift,.command])
                Button("打开下载目录") { model.openFolder() }.keyboardShortcut("o",modifiers:.command)
            }
            CommandGroup(replacing:.help) {
                Button("拾影使用帮助") {
                    NotificationCenter.default.post(name:.init("ShowShiyingHelp"),object:nil)
                }.keyboardShortcut("?",modifiers:.command)
            }
        }
    }
}

@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate {
    weak var model: Downloads?
    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.activate(ignoringOtherApps:true)
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        if let model, model.count > 0 {
            let alert = NSAlert()
            alert.messageText = "有 \(model.count) 条下载任务还没完成"
            alert.informativeText = "退出会取消未完成的任务，已保存的文件会保留。"
            alert.addButton(withTitle:"继续下载")
            alert.addButton(withTitle:"取消任务并退出")
            if alert.runModal() == .alertFirstButtonReturn {
                if let window = sender.windows.first(where: { $0.canBecomeMain }) { window.makeKeyAndOrderFront(nil) }
                return .terminateCancel
            }
            model.shutdown()
        }
        return .terminateNow
    }
}

struct ContentView: View {
    @ObservedObject var model: Downloads
    @AppStorage("nightMode") private var dark = NSApp.effectiveAppearance.bestMatch(from:[.darkAqua,.aqua]) == .darkAqua
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var help = false
    @State private var platforms = false
    @State private var filter: Filter = .all
    @FocusState private var editing: Bool

    enum Filter: String, CaseIterable { case all = "全部", active = "进行中", saved = "已完成" }

    var shown: [Job] {
        switch filter {
        case .all: return model.jobs
        case .active: return model.jobs.filter(\.busy)
        case .saved: return model.jobs.filter { $0.stage == .saved }
        }
    }
    private var background: some View {
        ZStack {
            (dark ? Color(red:0.037,green:0.049,blue:0.106) : Color(red:0.944,green:0.962,blue:0.999))
            RadialGradient(colors:[Color.electric.opacity(dark ? 0.37 : 0.22),.clear],center:.topLeading,startRadius:0,endRadius:480)
            RadialGradient(colors:[Color.punch.opacity(dark ? 0.23 : 0.16),.clear],center:.topTrailing,startRadius:0,endRadius:490)
            VStack(spacing:0) {
                SpeedLines().frame(height:150)
                    .mask(LinearGradient(stops:[.init(color:.black,location:0.49),.init(color:.clear,location:0.65)],startPoint:.leading,endPoint:.trailing))
                Spacer()
                SpeedLines().frame(height:100).rotationEffect(.degrees(180)).opacity(0.42)
            }

        }.ignoresSafeArea()
    }
    private var heading: some View {
        HStack(spacing:12) {
            Image(nsImage:NSApp.applicationIconImage).resizable().frame(width:55,height:55).padding(.leading,-5)
                .accessibilityHidden(true)
            VStack(alignment:.leading,spacing:3) {
                HStack(spacing:8) {
                    Text("拾影").font(.system(size:26,weight:.black)).italic()
                    HStack(spacing:3) {
                        Rectangle().fill(Color.electric).frame(width:5,height:16)
                        Rectangle().fill(Color.punch).frame(width:5,height:16)
                    }.rotationEffect(.degrees(22)).accessibilityHidden(true)
                }
                Text("多平台视频 · 图文下载").font(.system(size:13,weight:.medium)).foregroundStyle(.secondary)
            }
            Spacer()
            StyleToggle(dark:$dark)
            Button { model.openFolder() } label: {
                Label("打开下载目录", systemImage:"folder").font(.system(size:13,weight:.medium))
                    .padding(.horizontal,13).frame(height:36)
            }.buttonStyle(SoftButton()).help("打开保存文件夹  ⌘O")
            ActionIcon(symbol:"questionmark.circle",title:"使用帮助") { help.toggle() }
                .popover(isPresented:$help,arrowEdge:.bottom) { PlatformHelp() }
        }
    }
    private var editor: some View {
        VStack(spacing:12) {
            HStack(spacing:9) {
                Image(systemName:"link").font(.system(size:16,weight:.semibold)).foregroundStyle(Color.tintInk)
                Text("作品链接").font(.system(size:16,weight:.semibold))
                if !model.links.isEmpty {
                    Text("已识别 \(model.links.count) 条").font(.system(size:12,weight:.medium)).foregroundStyle(Color.tintInk)
                }
                Spacer()
                if !model.draft.isEmpty {
                    Button("清空") { model.draft = ""; editing = true }
                        .buttonStyle(.plain).foregroundStyle(.secondary)
                }
                Text("⌘ V").font(.system(size:12,weight:.medium)).foregroundStyle(.secondary)
                    .padding(.horizontal,9).frame(height:26).background(.secondary.opacity(0.09),in:RoundedRectangle(cornerRadius:6))
                    .accessibilityLabel("按 Command V 粘贴")
            }
            ZStack(alignment:.topLeading) {
                TextEditor(text:$model.draft)
                    .scrollContentBackground(.hidden).focused($editing)
                    .font(.system(size:15)).lineSpacing(3).padding(.horizontal,10).padding(.vertical,12)
                    .accessibilityLabel("视频、图文链接或分享文案")
                if model.draft.isEmpty {
                    Text("粘贴链接或整段分享文案，自动预览视频或图文。多条链接请换行")
                        .font(.system(size:15)).foregroundStyle(.secondary).padding(.horizontal,15).padding(.top,13)
                        .allowsHitTesting(false)
                }
            }
            .frame(height:86)
            .background(Color.secondary.opacity(0.055),in:RoundedRectangle(cornerRadius:12))
            .overlay(RoundedRectangle(cornerRadius:12).stroke(editing ? Color.iris.opacity(0.68) : .secondary.opacity(0.21),lineWidth:editing ? 1.5 : 1))
            .onExitCommand { editing = false }
            HStack(spacing:15) {
                if !model.notice.isEmpty {
                    Label(model.notice,systemImage:"exclamationmark.circle").font(.system(size:13,weight:.medium))
                        .foregroundStyle(dark ? Color.orange : Color(red:0.69,green:0.29,blue:0.02))
                } else if model.links.isEmpty {
                    ForEach(Site.allCases.prefix(6),id:\.self) { site in
                        HStack(spacing:5) { SiteIcon(site:site,size:16); Text(site.rawValue) }
                            .font(.system(size:12,weight:.medium)).foregroundStyle(.secondary)
                    }
                    Button { platforms.toggle() } label: {
                        HStack(spacing:3) {
                            Text("更多平台")
                            Image(systemName:"chevron.right").font(.system(size:10,weight:.medium))
                        }.font(.system(size:12,weight:.medium)).foregroundStyle(Color.tintInk)
                    }.buttonStyle(.plain).popover(isPresented:$platforms) { PlatformHelp() }
                } else {
                    let sources = model.links.map { Site.detect($0) }
                    ForEach(Site.allCases.filter(sources.contains).prefix(6),id:\.self) { site in
                        HStack(spacing:5) { SiteIcon(site:site,size:16); Text(site.rawValue + "  \(sources.filter { $0 == site }.count)") }
                            .font(.system(size:12,weight:.medium))
                    }
                }
                Spacer(minLength:0)
            }.frame(height:19).lineLimit(1).padding(.top,1)
            Divider().padding(.vertical,2)
            HStack {
                folderButton
                Spacer()
                Button {
                    if model.links.isEmpty { model.paste() } else { model.showPreview(0) }
                } label: {
                    HStack(spacing:8) {
                        Image(systemName:model.links.isEmpty ? "doc.on.clipboard.fill" : "arrow.right.circle.fill")
                        Text(model.links.isEmpty ? "粘贴并预览" : "查看作品").font(.system(size:15,weight:.semibold))
                    }.frame(width:154,height:43)
                }.buttonStyle(SoftButton(primary:true,radius:13))
            }
        }.padding(.horizontal,21).padding(.top,16).padding(.bottom,18).modifier(Panel())
    }

    private var folderButton: some View {
        Button { model.chooseFolder() } label: {
            HStack(spacing:7) {
                Image(systemName:"folder.fill").font(.system(size:17)).foregroundStyle(Color.electric)
                Text(model.folder.lastPathComponent).lineLimit(1).truncationMode(.middle)
                Image(systemName:"chevron.down").font(.system(size:10,weight:.medium)).foregroundStyle(.secondary)
            }.padding(.horizontal,6).frame(height:36)
        }.buttonStyle(SoftButton(clear:true))
            .help("更改保存位置\n" + model.folder.path)
            .accessibilityLabel("修改保存位置，当前为 \(model.folder.lastPathComponent)")
    }

    private var qualityMenu: some View {
        let sizes = model.info?.qualities ?? []
        let original = model.previewSource != nil
        let first = sizes.first
        let bestName = (original ? "原画质" : "最佳画质") + (first.map { " · \($0)p" } ?? "")
        return Menu {
            Picker("分辨率",selection:$model.quality) {
                Text(bestName).tag("best")
                ForEach(sizes.filter { !original || $0 != first },id:\.self) { edge in
                    Text(original ? "导出 \(edge)p" : "\(edge)p").tag(String(edge))
                }
            }.pickerStyle(.inline)
        } label: {
            Label(model.quality == "best" ? bestName : model.qualityTitle,systemImage:"slider.horizontal.3")
        }.menuStyle(.borderlessButton).tint(Color.tintInk).fixedSize().help("画质按画面短边标注，在线选项以网站提供的版本为准。")
    }

    private var downloadLabel: String {
        if model.loading { return "解析中…" }
        if model.isAlbum { return "下载图文" }
        if model.previewSource != nil { return model.mode == .audio ? "导出声音" : "保存视频" }
        return model.mode == .audio ? "下载声音" : "下载视频"
    }
    private func selectedMedia(_ url: URL, index: Int) -> some View {
        VStack(spacing:13) {
            HStack(spacing:8) {
                Button {
                    if url.isFileURL { model.resetInput() } else { model.edit(); editing = true }
                } label: {
                    Label(url.isFileURL ? "返回" : "修改链接",systemImage:"chevron.left")
                        .font(.system(size:13,weight:.medium)).padding(.horizontal,9).frame(height:30)
                }.buttonStyle(SoftButton())
                if model.links.count > 1 {
                    ActionIcon(symbol:"chevron.backward",title:"上一条") { model.showPreview(index-1) }.disabled(index == 0)
                    Text("\(index+1) / \(model.links.count)").monospacedDigit().fontWeight(.medium)
                    ActionIcon(symbol:"chevron.forward",title:"下一条") { model.showPreview(index+1) }.disabled(index+1 >= model.links.count)
                }
                Spacer()
                if model.previewSource != nil && !url.isFileURL {
                    Button("查看在线版本") { model.showPreview(index,online:true) }.buttonStyle(.plain).foregroundStyle(Color.tintInk)
                    Divider().frame(height:14)
                }
                Button { model.paste() } label: { Label("粘贴新链接",systemImage:"doc.on.clipboard") }
                    .buttonStyle(.plain).foregroundStyle(Color.tintInk)
                ActionIcon(symbol:"xmark.circle.fill",title:"关闭预览") { model.resetInput() }
            }
            MediaPreview(model:model,url:url).id(url)
            if !model.notice.isEmpty { Text(model.notice).font(.callout).foregroundStyle(Color.tintInk).lineLimit(2) }
            Divider()
            HStack(spacing:13) {
                folderButton
                Spacer(minLength:6)
                if model.info != nil && !model.isAlbum {
                    if model.mode == .audio { Text("M4A 音频").font(.callout).foregroundStyle(.secondary) }
                    else { qualityMenu }
                }
                if model.links.count > 1 {
                    Button("全部下载 (\(model.links.count))") { model.enqueue(all:true) }.disabled(model.loading)
                        .help("视频使用所选模式和画质，图文按标题分别建文件夹，其他混合帖优先保存图文").controlSize(.large)
                }
                if !model.problem.isEmpty {
                    Button { model.showPreview(index,online:!url.isFileURL) } label: {
                        Label("重新解析",systemImage:"arrow.clockwise").frame(width:138,height:42)
                    }.buttonStyle(SoftButton(primary:true))
                } else {
                    Button { model.enqueue() } label: {
                        HStack(spacing:8) {
                            Image(systemName:"arrow.down.to.line").font(.system(size:15,weight:.semibold))
                            Text(downloadLabel)
                                .font(.system(size:15,weight:.semibold))
                        }.frame(width:144,height:43)
                    }.buttonStyle(SoftButton(primary:true,radius:12)).help("保存当前作品  ⌘↩")
                        .disabled(model.loading).opacity(model.loading ? 0.55 : 1)
                }
            }.font(.system(size:14,weight:.medium))
        }.padding(.horizontal,21).padding(.top,12).padding(.bottom,17).modifier(Panel())
    }
    @ViewBuilder private var linkInput: some View {
        if let url = model.currentURL, let index = model.currentIndex {
            selectedMedia(url,index:index)
                .transition(reduceMotion ? .identity : .asymmetric(insertion:.opacity.combined(with:.offset(x:24)),removal:.opacity))
        } else { editor.transition(.opacity) }
    }
    private var library: some View {
        VStack(spacing:13) {
            HStack(spacing:9) {
                RoundedRectangle(cornerRadius:2).fill(Color.punch).frame(width:5,height:16).rotationEffect(.degrees(18)).accessibilityHidden(true)
                Text("下载列表").font(.system(size:18,weight:.semibold))
                if !model.jobs.isEmpty {
                    Text("\(model.jobs.count)").font(.system(size:12,weight:.medium)).monospacedDigit()
                        .foregroundStyle(.secondary).padding(.horizontal,8).frame(height:20).background(.secondary.opacity(0.10),in:Capsule())
                }
                Spacer()
                Picker("显示",selection:$filter) {
                    ForEach(Filter.allCases,id:\.self) { item in Text(item.rawValue).tag(item) }
                }.labelsHidden().pickerStyle(.segmented).frame(width:212)
            }
            if shown.isEmpty {
                VStack(spacing:10) {
                    Image(systemName:filter == .saved ? "checkmark.circle" : "tray.and.arrow.down")
                        .font(.system(size:29,weight:.medium)).foregroundStyle(Color.tintInk)
                    Text(filter == .saved ? "还没有完成的下载" : filter == .active ? "当前没有进行中的任务" : "粘贴链接，开始第一条下载")
                        .font(.system(size:14,weight:.medium)).foregroundStyle(.secondary)
                }.frame(maxWidth:.infinity,maxHeight:.infinity).modifier(Panel())
            } else {
                ScrollView {
                    LazyVStack(spacing:0) {
                        ForEach(shown) { job in
                            JobRow(model:model,job:job)
                            if job.id != shown.last?.id { Divider().padding(.horizontal,17) }
                        }
                    }.modifier(Panel()).padding(.horizontal,1).padding(.vertical,2)
                }.scrollIndicators(.automatic)
            }
        }.frame(maxHeight:.infinity)
    }
    var body: some View {
        VStack(spacing:19) {
            heading
            linkInput
            library.padding(.top,3)
        }
        .padding(.horizontal,29).padding(.top,14).padding(.bottom,21)
        .frame(minWidth:750,minHeight:545)
        .background { background }
        .tint(.electric)
        .preferredColorScheme(dark ? .dark : .light)
        .animation(reduceMotion ? nil : .snappy(duration:0.24),value:model.currentIndex)
        .onChange(of:model.currentIndex) { _, current in if current != nil { editing = false } }
        .onReceive(NotificationCenter.default.publisher(for:.init("ShowShiyingHelp"))) { _ in help = true }
        .onChange(of:model.count) { old, new in if new > old { filter = .all } }
    }
}
