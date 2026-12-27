// Personal Agent.app: a small native window around the Personal Agent app.
//
// It starts the bundled script (Resources/server.sh), which runs the app on this
// computer only and prints "READY <url>" when the page answers; then it shows
// that page in a WKWebView. Quitting the window stops the app.
// Built by macos/make-app.sh with swiftc.

import Cocoa
import WebKit

let background = NSColor(srgbRed: 0x26 / 255.0, green: 0x26 / 255.0, blue: 0x24 / 255.0, alpha: 1)

final class AppDelegate: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler {
    var window: NSWindow!
    var webView: WKWebView!
    var server: Process?
    var pageURL: URL?
    var retries = 0
    var flagsMonitor: Any?
    var desktopFrame: NSRect?            // the window as it was, while Phone Preview is on
    let logURL = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent("Library/Logs/PersonalAgentApp.log")

    func applicationDidFinishLaunching(_ notification: Notification) {
        buildMenu()

        let config = WKWebViewConfiguration()
        config.userContentController.add(self, name: "personalAgent")
        webView = WKWebView(frame: .zero, configuration: config)
        webView.navigationDelegate = self
        webView.uiDelegate = self            // file pickers (<input type=file>) need this in a WKWebView
        if #available(macOS 12.0, *) { webView.underPageBackgroundColor = background }

        window = NSWindow(
            contentRect: NSRect(x: 0, y: 0, width: 1280, height: 820),
            styleMask: [.titled, .closable, .miniaturizable, .resizable],
            backing: .buffered, defer: false)
        window.title = "Personal Agent"
        window.titlebarAppearsTransparent = true
        window.backgroundColor = background
        window.appearance = NSAppearance(named: .darkAqua)
        window.minSize = NSSize(width: 900, height: 600)
        window.contentView = webView
        window.center()
        window.setFrameAutosaveName("PersonalAgentMain")
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)

        showSplash()
        startServer()

        flagsMonitor = NSEvent.addLocalMonitorForEvents(matching: .flagsChanged) { [weak self] event in
            self?.setKeyHints(!event.modifierFlags.intersection([.command, .control]).isEmpty)
            return event
        }
    }

    // MARK: server

    func startServer() {
        guard let script = Bundle.main.url(forResource: "server", withExtension: "sh") else {
            return showMessage("Missing server.sh. Re-run macos/make-app.sh.")
        }
        FileManager.default.createFile(atPath: logURL.path, contents: nil)
        let log = try? FileHandle(forWritingTo: logURL)

        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/bin/zsh")
        process.arguments = [script.path]
        var env = ProcessInfo.processInfo.environment
        env["PA_APP_CHILD"] = "1"
        process.environment = env

        let out = Pipe()
        process.standardOutput = out
        process.standardError = log
        out.fileHandleForReading.readabilityHandler = { [weak self] handle in
            let data = handle.availableData
            guard !data.isEmpty, let text = String(data: data, encoding: .utf8) else { return }
            for line in text.split(separator: "\n") where line.hasPrefix("READY ") {
                let url = URL(string: line.dropFirst(6).trimmingCharacters(in: .whitespaces))
                DispatchQueue.main.async {
                    guard let self = self, self.pageURL == nil, let url = url else { return }
                    self.pageURL = url
                    self.loadPage()
                }
            }
        }
        process.terminationHandler = { [weak self] _ in
            DispatchQueue.main.async {
                guard let self = self, self.pageURL == nil else { return }
                self.showMessage("Couldn't start. Details in ~/Library/Logs/PersonalAgentApp.log")
            }
        }
        do {
            try process.run()
            server = process
        } catch {
            showMessage("Couldn't start: \(error.localizedDescription)")
        }
    }

    func loadPage() {
        guard let url = pageURL else { return }
        webView.load(URLRequest(url: url))
    }

    // The server prints READY just before it listens: retry briefly.
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        guard pageURL != nil else { return }
        if retries < 80 {
            retries += 1
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) { self.loadPage() }
        } else {
            showMessage("Couldn't connect. Details in ~/Library/Logs/PersonalAgentApp.log")
        }
    }

    // Links to other sites open in the browser, not in this window.
    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        if let url = action.request.url, let host = url.host, host != "127.0.0.1",
           action.navigationType == .linkActivated {
            NSWorkspace.shared.open(url)
            return decisionHandler(.cancel)
        }
        decisionHandler(.allow)
    }

    // A page asks for a file (an upload area, <input type=file>): show the usual Open panel.
    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        let panel = NSOpenPanel()
        panel.canChooseFiles = true
        panel.canChooseDirectories = false
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.beginSheetModal(for: window) { response in
            completionHandler(response == .OK ? panel.urls : nil)
        }
    }

    // The page asks for the camera (scanning a book's barcode): only our own page, on this
    // computer, may have it; macOS then asks you once (NSCameraUsageDescription).
    @available(macOS 12.0, *)
    func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin,
                 initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType,
                 decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        let local = origin.host == "127.0.0.1" || origin.host == "localhost"
        decisionHandler(local && type == .camera ? .grant : .deny)
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        window.makeFirstResponder(webView)
    }

    // The page posts "closed" when the TUI quits.
    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        if (message.body as? String) == "closed" { NSApp.terminate(nil) }
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }

    func applicationWillTerminate(_ notification: Notification) {
        server?.terminate()
    }

    func setKeyHints(_ on: Bool) {
        webView.evaluateJavaScript("window.personalAgentKeys && window.personalAgentKeys(\(on))", completionHandler: nil)
    }

    func applicationDidResignActive(_ notification: Notification) { setKeyHints(false) }

    @objc func reloadPage() { loadPage() }
    @objc func refreshData() { webView.evaluateJavaScript("window.personalAgentRefresh && window.personalAgentRefresh()", completionHandler: nil) }
    @objc func goTab(_ sender: NSMenuItem) {
        webView.evaluateJavaScript("window.personalAgentGo && window.personalAgentGo(\(sender.tag))", completionHandler: nil)
    }

    // View > Phone Preview: the window takes a phone's size and the page switches to its phone
    // layout (it follows the width); again, and the window is back as it was.
    @objc func togglePhone(_ sender: NSMenuItem) {
        if let old = desktopFrame {
            desktopFrame = nil
            sender.state = .off
            window.title = "Personal Agent"
            window.setFrame(old, display: true, animate: true)
            window.minSize = NSSize(width: 900, height: 600)
            window.setFrameAutosaveName("PersonalAgentMain")
        } else {
            if window.styleMask.contains(.fullScreen) { return NSSound.beep() }
            desktopFrame = window.frame
            sender.state = .on
            window.title = "Phone Preview"
            window.setFrameAutosaveName("")          // the phone's size is not the one to remember
            window.minSize = NSSize(width: 340, height: 560)
            let screen = (window.screen ?? NSScreen.main)?.visibleFrame ?? window.frame
            var size = window.frameRect(forContentRect: NSRect(x: 0, y: 0, width: 393, height: 852)).size
            size.height = min(size.height, screen.height)
            let y = max(screen.minY, min(window.frame.maxY, screen.maxY) - size.height)
            window.setFrame(NSRect(x: window.frame.midX - size.width / 2, y: y, width: size.width, height: size.height),
                            display: true, animate: true)
        }
    }
    @objc func goBack() { if webView.canGoBack { webView.goBack() } }

    // The starting screen (Resources/splash.html): the animated star; with a message for problems.
    func showSplash(_ message: String = "", error: Bool = false) {
        guard let url = Bundle.main.url(forResource: "splash", withExtension: "html"),
              let template = try? String(contentsOf: url, encoding: .utf8) else {
            webView.loadHTMLString("<body style='background:#262624;color:#a9a49c;font:15px -apple-system'>\(message)</body>",
                                   baseURL: nil)
            return
        }
        let html = template.replacingOccurrences(of: "{{MESSAGE}}", with: message)
                           .replacingOccurrences(of: "{{CLASS}}", with: error ? "error" : "")
        webView.loadHTMLString(html, baseURL: nil)
    }

    func showMessage(_ text: String) { showSplash(text, error: true) }

    // MARK: menu

    func buildMenu() {
        let main = NSMenu()

        let appItem = NSMenuItem()
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "About Personal Agent", action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)), keyEquivalent: "")
        appMenu.addItem(.separator())
        appMenu.addItem(withTitle: "Hide Personal Agent", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        appMenu.addItem(.separator())
        appMenu.addItem(withTitle: "Quit Personal Agent", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appItem.submenu = appMenu
        main.addItem(appItem)

        let editItem = NSMenuItem()
        let editMenu = NSMenu(title: "Edit")
        editMenu.addItem(withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        editMenu.addItem(withTitle: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        editMenu.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editItem.submenu = editMenu
        main.addItem(editItem)

        let viewItem = NSMenuItem()
        let viewMenu = NSMenu(title: "View")
        viewMenu.addItem(withTitle: "Refresh Data", action: #selector(refreshData), keyEquivalent: "r").target = self
        let reload = viewMenu.addItem(withTitle: "Reload Page", action: #selector(reloadPage), keyEquivalent: "r")
        reload.keyEquivalentModifierMask = [.command, .shift]
        reload.target = self
        viewMenu.addItem(.separator())
        let phone = viewMenu.addItem(withTitle: "Phone Preview", action: #selector(togglePhone(_:)), keyEquivalent: "p")
        phone.keyEquivalentModifierMask = [.command, .shift]
        phone.target = self
        viewItem.submenu = viewMenu
        main.addItem(viewItem)

        // Go: the same as the page's shortcuts (⌘1–8 tabs, ⌘9 Connection)
        let goItem = NSMenuItem()
        let goMenu = NSMenu(title: "Go")
        let tabs = ["Home", "To Review", "Direction", "Areas", "Work", "Opportunities", "Activities", "Tracking", "Connection"]
        for (i, name) in tabs.enumerated() {
            if i == 8 { goMenu.addItem(.separator()) }
            let item = goMenu.addItem(withTitle: name, action: #selector(goTab(_:)), keyEquivalent: "\(i + 1)")
            item.tag = i + 1
            item.target = self
        }
        goMenu.addItem(.separator())
        goMenu.addItem(withTitle: "Back", action: #selector(goBack), keyEquivalent: "[").target = self
        goItem.submenu = goMenu
        main.addItem(goItem)

        let windowItem = NSMenuItem()
        let windowMenu = NSMenu(title: "Window")
        windowMenu.addItem(withTitle: "Minimize", action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m")
        windowMenu.addItem(withTitle: "Close", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
        windowItem.submenu = windowMenu
        main.addItem(windowItem)

        NSApp.mainMenu = main
    }
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
