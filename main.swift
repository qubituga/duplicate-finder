import Cocoa
import WebKit

class AppDelegate: NSObject, NSApplicationDelegate {
    var window: NSWindow?
    var webView: WKWebView?
    var task: Process?
    var buffer = ""
    var loaded = false

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.regular)
        let rect = NSRect(x: 0, y: 0, width: 1100, height: 760)
        window = NSWindow(contentRect: rect,
                          styleMask: [.titled, .closable, .miniaturizable, .resizable],
                          backing: .buffered, defer: false)
        window?.title = "重复文件整理工具 / Duplicate Finder"
        window?.center()
        webView = WKWebView(frame: rect)
        webView?.autoresizingMask = [.width, .height]
        window?.contentView = webView
        let label = NSTextField(labelWithString: "正在启动… Starting…")
        label.font = NSFont.systemFont(ofSize: 18)
        label.frame = NSRect(x: 40, y: 680, width: 600, height: 30)
        webView?.addSubview(label)
        window?.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)

        let res = Bundle.main.resourcePath ?? ""
        let script = (res as NSString).appendingPathComponent("dedupe.py")
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
        p.arguments = [script, "--no-browser"]
        let pipe = Pipe()
        p.standardOutput = pipe
        p.standardError = pipe
        pipe.fileHandleForReading.readabilityHandler = { [weak self] handle in
            let data = handle.availableData
            guard !data.isEmpty, let s = String(data: data, encoding: .utf8) else { return }
            DispatchQueue.main.async {
                guard let self = self else { return }
                self.buffer += s
                if !self.loaded, let r = self.buffer.range(of: "http://127.0.0.1:") {
                    let tail = self.buffer[r.lowerBound...]
                    let urlStr = tail.split(whereSeparator: { $0 == " " || $0 == "\n" }).first.map(String.init) ?? ""
                    if let url = URL(string: urlStr) {
                        self.loaded = true
                        self.webView?.load(URLRequest(url: url))
                    }
                }
            }
        }
        do { try p.run() } catch {
            label.stringValue = "启动失败 / Failed: \(error)"
        }
        task = p
    }
    func applicationWillTerminate(_ notification: Notification) { task?.terminate() }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
}
let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
let menu = NSMenu()
let appMenu = NSMenuItem(); menu.addItem(appMenu)
let sub = NSMenu()
sub.addItem(NSMenuItem(title: "退出重复文件整理 / Quit", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q"))
appMenu.submenu = sub
app.mainMenu = menu
app.run()
