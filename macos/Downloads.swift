import SwiftUI
import AppKit

enum Site: String, CaseIterable {
    case douyin = "抖音", instagram = "Instagram", x = "X", youtube = "YouTube"
    case bilibili = "哔哩哔哩", xiaohongshu = "小红书", tiktok = "TikTok"
    case facebook = "Facebook", vimeo = "Vimeo", reddit = "Reddit", pinterest = "Pinterest"
    case web = "网页视频"

    var icon: String {
        switch self {
        case .douyin: return "tiktok"
        case .xiaohongshu: return "xiaohongshu"
        case .bilibili: return "bilibili"
        default: return rawValue.lowercased()
        }
    }
    static func detect(_ url: URL) -> Site {
        let host = url.host?.lowercased() ?? ""
        for (site, domains) in addresses {
            for domain in domains where host == domain || host.hasSuffix("." + domain) { return site }
        }
        return .web
    }
    private static let addresses: [(Site, [String])] = [
        (.douyin, ["douyin.com", "iesdouyin.com"]), (.instagram, ["instagram.com", "instagr.am"]),
        (.x, ["x.com", "twitter.com", "t.co"]), (.youtube, ["youtube.com","youtu.be","youtube-nocookie.com"]),
        (.bilibili, ["bilibili.com", "b23.tv"]), (.xiaohongshu, ["xiaohongshu.com","xhslink.com","xhslink.cn"]),
        (.tiktok, ["tiktok.com"]), (.facebook, ["facebook.com","fb.watch","fb.com"]),
        (.vimeo, ["vimeo.com"]), (.reddit, ["reddit.com","redd.it"]), (.pinterest, ["pinterest.com","pin.it"])
    ]
}

enum MediaMode: String, CaseIterable {
    case video, audio, silent
    var label: String {
        switch self { case .video: return "视频含声音"; case .audio: return "仅声音"; case .silent: return "无声视频" }
    }
    var symbol: String {
        switch self { case .video: return "play.rectangle.fill"; case .audio: return "waveform"; case .silent: return "speaker.slash.fill" }
    }
}

enum Links {
    private static let pattern = try! NSRegularExpression(
        pattern: #"https?://[^\s<>「」『』【】。，、！；？“”‘’"\\\p{Han}]+(?:\p{Han}+[^\s<>「」『』【】。，、！；？“”‘’"\\]*)?"#,
        options: .caseInsensitive)
    static func parse(_ text: String) -> [URL] {
        let s = String(text.prefix(60000))
        var seen = Set<String>()
        var links = [URL]()
        for match in pattern.matches(in: s, range: NSRange(s.startIndex..., in: s)) {
            guard let r = Range(match.range, in: s) else { continue }
            var token = String(s[r]).trimmingCharacters(in: CharacterSet(charactersIn: ".,;!：）'】]"))
            while token.last == ")" && token.filter({ $0 == ")" }).count > token.filter({ $0 == "(" }).count {
                token.removeLast()
            }
            guard token.utf8.count < 12000, let u = URL(string: token), let host = u.host,
                  !host.isEmpty, u.user == nil, u.password == nil,
                  seen.insert(u.absoluteString).inserted else { continue }
            links.append(u)
        }
        return links
    }
}

enum Stage { case pending, running, stopping, saved, failed, cancelled }
enum PostChoice: String { case auto, album, video }
struct Job: Identifiable {
    let id = UUID()
    let site: Site
    let link: URL?
    let folder: URL
    let quality: String
    var mode: MediaMode = .video
    var postChoice: PostChoice = .auto
    var source: URL?
    var displayTitle: String?
    var stage: Stage = .pending
    var message = "等待下载"
    var fraction: Double?
    var file: URL?
    var busy: Bool { [.pending, .running, .stopping].contains(stage) }
    var title: String {
        if let file {
            if file.hasDirectoryPath { return file.lastPathComponent }
            let base = file.deletingPathExtension().lastPathComponent
            return base.replacingOccurrences(of: #" - [A-Za-z0-9_-]{8,}$"#, with: "", options: .regularExpression)
        }
        if let displayTitle, !displayTitle.isEmpty { return displayTitle }
        if let link {
            let host = link.host ?? ""
            let path = link.path
            return host + (path.count <= 70 ? path : String(path.prefix(48)) + "…")
        }
        return site.rawValue
    }
}

struct EngineEvent: Decodable {
    let event: String
    let message: String
    let fraction: Double?
    let path: String?
    let id: String?
    let title: String?
    let user: String?
    let imageCount: Int?
    let hasVideo: Bool?
    let videoThumbnail: String?
    let qualities: [Int]?
    let audio: Bool?
    let duration: Double?
    let thumbnail: String?
    let preview: String?
}

// The child receives the link only over stdin. Read complete JSON lines on a
// background queue and deliver them to the UI before reporting process exit.
final class Worker {
    private let process = Process()
    func start(_ job: Job, inspect: Bool = false, update: @escaping (EngineEvent) -> Void,
               ended: @escaping () -> Void) throws {
        let base = Bundle.main.resourceURL!
        let runtime = base.appendingPathComponent("runtime/bin")
        let pipe = Pipe(), input = Pipe()
        var data = ["folder":job.folder.path, "quality":job.quality,
                    "mode":inspect ? "inspect" : job.mode.rawValue, "postChoice":job.postChoice.rawValue]
        if let source = job.source {
            data["source"] = source.path
        } else if let link = job.link {
            data["url"] = link.absoluteString
        }
        let payload = try JSONEncoder().encode(data) + Data([10])
        process.executableURL = runtime.appendingPathComponent("python3.11")
        process.arguments = ["-IBS", base.appendingPathComponent(job.source == nil ? "engine.py" : "local.py").path]
        process.environment = ["PATH":runtime.path + ":/usr/bin:/bin:/usr/sbin:/sbin",
                               "LANG":"zh_CN.UTF-8", "TMPDIR": NSTemporaryDirectory(),
                               "HOME": NSHomeDirectory(), "YTDLP_NO_PLUGINS":"1"]
        process.currentDirectoryURL = base
        process.standardInput = input
        process.standardOutput = pipe
        process.standardError = FileHandle.nullDevice
        try process.run()
        let child = process
        DispatchQueue.global(qos: .userInitiated).async {
            let reader = pipe.fileHandleForReading
            try? input.fileHandleForWriting.write(contentsOf: payload)
            try? input.fileHandleForWriting.close()
            var buffer = Data()
            while true {
                let chunk = reader.availableData
                if chunk.isEmpty { break }
                buffer.append(chunk)
                while let nl = buffer.firstIndex(of: 10) {
                    let line = buffer[..<nl]
                    if let ev = try? JSONDecoder().decode(EngineEvent.self, from: line) {
                        DispatchQueue.main.async { update(ev) }
                    }
                    buffer.removeSubrange(...nl)
                }
            }
            child.waitUntilExit()
            DispatchQueue.main.async { ended() }
        }
    }
    func stop() {
        guard process.isRunning else { return }
        process.terminate()
    }
}

@MainActor
final class Downloads: ObservableObject {
    @Published var draft = "" {
        didSet {
            notice = ""
            let found = Links.parse(draft)
            guard found != links else { return }
            links = found
            edit()
            if !found.isEmpty {
                let item = DispatchWorkItem { [weak self] in self?.showPreview(0) }
                pendingInspect = item
                DispatchQueue.main.asyncAfter(deadline:.now()+0.48,execute:item)
            }
        }
    }
    @Published private(set) var links: [URL] = []
    @Published var notice = ""
    @Published private(set) var jobs: [Job] = []
    @Published var quality = "best"
    @Published var mode = MediaMode.video
    @Published private(set) var currentIndex: Int?
    @Published private(set) var info: EngineEvent?
    @Published var showingVideo = false
    var isAlbum: Bool { (info?.imageCount ?? 0) > 0 && !showingVideo }
    @Published private(set) var previewSource: URL?
    @Published private(set) var loading = false
    @Published private(set) var problem = ""
    private var previewWorker: Worker?
    private var pendingInspect: DispatchWorkItem?
    private var inspectionID = UUID()
    private var localByLink: [URL:URL] = [:]
    var currentURL: URL? {
        guard let idx = currentIndex, links.indices.contains(idx) else { return nil }
        return links[idx]
    }
    var qualityTitle: String {
        if mode == .audio { return "M4A 音频" }
        return quality == "best" ? (previewSource == nil ? "最佳画质" : "原画质") : quality + "p"
    }
    @Published private(set) var folder: URL
    private var worker: Worker?
    private var stopping = false
    private let files = FileManager.default
    var count: Int { jobs.filter(\.busy).count }

    init() {
        let old = Bundle.main.bundleURL.deletingLastPathComponent().appendingPathComponent("视频下载", isDirectory: true)
        let fallback = FileManager.default.urls(for: .downloadsDirectory, in: .userDomainMask)[0].appendingPathComponent("拾影", isDirectory: true)
        let location = UserDefaults.standard.string(forKey:"folder").map { URL(fileURLWithPath:$0, isDirectory:true) }
        folder = location ?? (FileManager.default.fileExists(atPath:old.path) ? old : fallback)
        // Only import previous results from the dedicated adjacent folder.
        if folder.standardizedFileURL == old.standardizedFileURL,
           let items = try? files.contentsOfDirectory(at: old, includingPropertiesForKeys: [.isRegularFileKey,.isSymbolicLinkKey], options: .skipsHiddenFiles) {
            for file in items where ["mp4","mkv","mov","webm","m4v","m4a"].contains(file.pathExtension.lowercased()) {
                guard let attrs = try? file.resourceValues(forKeys:[.isRegularFileKey,.isSymbolicLinkKey]),
                      attrs.isRegularFile == true, attrs.isSymbolicLink != true else { continue }
                let name = file.lastPathComponent
                let douyin = name.range(of: #" - [0-9]{19}\.mp4$"#, options: .regularExpression) != nil
                let site: Site = name.hasPrefix("Instagram") ? .instagram : (douyin ? .douyin : .web)
                jobs.append(Job(site:site, link:nil, folder:old,
                                quality:"best",stage:.saved,message:"已保存",file:file))
            }
            jobs.sort { (try? $0.file?.resourceValues(forKeys:[.creationDateKey]).creationDate) ?? .distantPast >
                        (try? $1.file?.resourceValues(forKeys:[.creationDateKey]).creationDate) ?? .distantPast }
        }
        let history = UserDefaults.standard.array(forKey:"savedVideos") as? [[String:String]] ?? []
        for item in history.reversed() {
            guard let path = item["path"], files.fileExists(atPath:path) else { continue }
            let file = URL(fileURLWithPath:path)
            jobs.removeAll { $0.file?.path == path }
            jobs.insert(Job(site:Site(rawValue:item["site"] ?? "") ?? .web,link:nil,
                            folder:file.deletingLastPathComponent(),quality:"best",stage:.saved,
                            message:"已保存",file:file),at:0)
        }
    }

    func edit() {
        pendingInspect?.cancel()
        pendingInspect = nil
        previewWorker?.stop()
        previewWorker = nil
        inspectionID = UUID()
        currentIndex = nil
        info = nil
        previewSource = nil
        problem = ""
        loading = false
        quality = "best"
        mode = .video
        showingVideo = false
    }
    func paste() {
        guard let text = NSPasteboard.general.string(forType:.string), !Links.parse(text).isEmpty else {
            notice = "剪贴板里没有作品链接，请先在分享菜单中复制链接。"
            return
        }
        draft = text
        showPreview(0)
    }
    func sourceFor(_ url: URL, id: String? = nil) -> URL? {
        if let local = localByLink[url], files.fileExists(atPath:local.path) { return local }
        let site = Site.detect(url)
        guard [.instagram,.douyin].contains(site) else { return nil }
        let key = id ?? url.lastPathComponent
        guard key.range(of:#"^[a-zA-Z0-9_-]{5,40}$"#,options:.regularExpression) != nil else { return nil }
        return jobs.first(where: { item in
            guard let file = item.file, !file.hasDirectoryPath, item.site == site, file.pathExtension.lowercased() == "mp4",
                  !file.lastPathComponent.contains("仅画面"), !file.lastPathComponent.contains("无声"),
                  !file.lastPathComponent.contains("降至") else { return false }
            return file.deletingPathExtension().lastPathComponent.hasSuffix(" - " + key) && files.fileExists(atPath:file.path)
        })?.file
    }
    func showFile(_ job: Job) {
        guard let file = job.file, !file.hasDirectoryPath, file.pathExtension != "m4a" else { return }
        draft = ""
        edit()
        links = [file]
        currentIndex = 0
        inspect(file, source:file, site:job.site)
    }
    func showPreview(_ index: Int, online: Bool = false) {
        guard links.indices.contains(index) else { return }
        edit()
        notice = ""
        currentIndex = index
        let url = links[index]
        let source = url.isFileURL ? url : (online ? nil : sourceFor(url))
        inspect(url, source:source,site:Site.detect(url), online:online)
    }
    private func inspect(_ url: URL, source: URL?, site: Site, online: Bool = false) {
        previewSource = source
        let token = UUID()
        inspectionID = token
        loading = true
        let job = Job(site:site, link:url, folder:folder, quality:"best", source:source)
        let w = Worker()
        previewWorker = w
        do {
            try w.start(job,inspect:true,update:{ [weak self] ev in
                guard let self, self.inspectionID == token else { return }
                if ev.event == "info" {
                    if !online, source == nil, site == .douyin, ev.imageCount == nil, let id = ev.id, let local = self.sourceFor(url,id:id) {
                        self.localByLink[url] = local
                        self.inspect(url,source:local,site:site)
                        return
                    }
                    self.loading = false
                    self.info = ev
                    if ev.audio == false { self.mode = .silent }
                } else if ev.event == "error" {
                    self.problem = ev.message
                    self.loading = false
                }
            },ended:{ [weak self] in
                guard let self, self.inspectionID == token else { return }
                if self.loading { self.problem = "暂时无法读取作品，请重试或打开原网页。" }
                self.loading = false
                self.previewWorker = nil
            })
        } catch {
            loading = false
            problem = "预览组件未能启动，请检查应用是否完整。"
        }
    }
    var currentSite: Site {
        guard let url = currentURL else { return .web }
        if url.isFileURL { return jobs.first(where: { $0.file == url })?.site ?? .web }
        return Site.detect(url)
    }
    func resetInput() {
        edit()
        draft = ""
        links = []
    }

    func chooseFolder() {
        let dialog = NSOpenPanel()
        dialog.title = "选择保存位置"
        dialog.prompt = "保存到这里"
        dialog.canChooseDirectories = true
        dialog.canChooseFiles = false
        dialog.allowsMultipleSelection = false
        dialog.canCreateDirectories = true
        dialog.directoryURL = folder
        if dialog.runModal() == .OK, let newURL = dialog.url {
            folder = newURL
            UserDefaults.standard.set(newURL.path,forKey:"folder")
            notice = ""
        }
    }
    func openFolder() {
        do {
            try files.createDirectory(at:folder,withIntermediateDirectories:false)
        } catch {
            if !files.fileExists(atPath:folder.path) {
                notice = "保存文件夹不可用，请点击文件夹名称重新选择。"; return
            }
        }
        if !NSWorkspace.shared.open(folder) { notice = "无法打开此文件夹，请重新选择。" }
    }
    func enqueue(all: Bool = false) {
        guard let url = currentURL else {
            if links.isEmpty { notice = "请粘贴含有 http:// 或 https:// 的作品链接。" }
            else { showPreview(0) }
            return
        }
        if loading { notice = "正在读取作品，请稍候。"; return }
        if !problem.isEmpty && !all { showPreview(currentIndex ?? 0, online:!url.isFileURL); return }
        let selected = all ? links : [url]
        var added = [Job]()
        for link in selected {
            let source = link == url ? previewSource : sourceFor(link)
            let choice: PostChoice = link != url || info?.imageCount == nil ? .auto : (isAlbum ? .album : .video)
            let selectedMode: MediaMode = isAlbum ? .video : mode
            let q = isAlbum || selectedMode == .audio ? "best" : quality
            if jobs.contains(where:{ $0.busy && $0.link == link && $0.mode == selectedMode && $0.quality == q && $0.postChoice == choice }) { continue }
            let site = link == url ? currentSite : Site.detect(link)
            added.append(Job(site:site, link:link, folder:folder, quality:q, mode:selectedMode, postChoice:choice, source:source,
                             displayTitle:link == url ? info?.title : nil))
        }
        guard !added.isEmpty else { notice = "相同任务已在队列中。"; return }
        let at = (jobs.lastIndex(where: \.busy).map { $0 + 1 }) ?? 0
        jobs.insert(contentsOf:added,at:at)
        let rest = links.filter { !selected.contains($0) }
        resetInput()
        if !rest.isEmpty { draft = rest.map(\.absoluteString).joined(separator:"\n"); showPreview(0) }
        startNext()
    }
    func cancel(_ id: UUID) {
        guard let i = jobs.firstIndex(where: { $0.id == id }) else { return }
        if jobs[i].stage == .running {
            jobs[i].stage = .stopping
            jobs[i].message = "正在取消…"
            worker?.stop()
        } else if jobs[i].stage == .pending {
            jobs[i].stage = .cancelled; jobs[i].message = "已取消"
        }
    }
    func retry(_ id: UUID) {
        guard let i = jobs.firstIndex(where: { $0.id == id }), let url = jobs[i].link else { return }
        let failed = jobs[i]
        if jobs.contains(where: { $0.busy && $0.link == url && $0.mode == failed.mode && $0.quality == failed.quality && $0.postChoice == failed.postChoice }) { notice = "此链接已在队列中。"; return }
        jobs.remove(at:i)
        let at = (jobs.lastIndex(where: \.busy).map { $0 + 1 }) ?? 0
        jobs.insert(Job(site:failed.site,link:url,folder:folder,quality:failed.quality,mode:failed.mode,postChoice:failed.postChoice,source:failed.source,displayTitle:failed.displayTitle),at:at)
        startNext()
    }
    func dismiss(_ id: UUID) { jobs.removeAll { $0.id == id && !$0.busy && $0.file == nil } }

    func shutdown() {
        edit()
        stopping = true
        worker?.stop()
    }
    private func startNext() {
        guard worker == nil, !stopping, let i = jobs.firstIndex(where: { $0.stage == .pending }) else { return }
        let id = jobs[i].id
        let w = Worker()
        worker = w
        jobs[i].stage = .running
        jobs[i].message = "正在启动…"
        do {
            try w.start(jobs[i], update:{ [weak self] ev in self?.receive(id, ev) },
                        ended:{ [weak self] in self?.finish(id) })
        } catch {
            jobs[i].stage = .failed
            jobs[i].message = "下载组件未能启动，请检查应用是否完整。"
            DispatchQueue.main.async { [weak self] in self?.finish(id) }
        }
    }
    private func receive(_ id: UUID, _ ev: EngineEvent) {
        guard let i = jobs.firstIndex(where: { $0.id == id }), jobs[i].busy else { return }
        if jobs[i].stage == .stopping && ev.event != "done" { return }
        jobs[i].message = ev.message
        if let f = ev.fraction { jobs[i].fraction = min(1, max(0, f)) }
        switch ev.event {
        case "error": jobs[i].stage = .failed
        case "done":
            guard let path = ev.path, files.fileExists(atPath:path) else { return }
            let file = URL(fileURLWithPath:path)
            if !file.hasDirectoryPath, jobs[i].postChoice != .video, let link = jobs[i].link, !link.isFileURL, jobs[i].mode == .video, jobs[i].quality == "best" {
                localByLink[link] = file
            }
            jobs[i].file = file
            jobs[i].stage = .saved
            jobs.removeAll { $0.id != id && $0.file?.path == path }
            // No page links or temporary CDN URLs are stored.
            let history = jobs.compactMap { job -> [String:String]? in
                guard let file = job.file else { return nil }
                return ["path":file.path, "site":job.site.rawValue]
            }
            UserDefaults.standard.set(Array(history.prefix(80)), forKey:"savedVideos")
        default: break
        }
    }
    private func finish(_ id: UUID) {
        if let i = jobs.firstIndex(where: { $0.id == id }), jobs[i].busy {
            let cancelled = jobs[i].stage == .stopping
            jobs[i].stage = cancelled ? .cancelled : .failed
            jobs[i].message = cancelled ? "已取消" : "下载中断，请检查网络和可用空间后重试。"
        }
        worker = nil
        startNext()
    }
}
