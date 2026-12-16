import AppKit
import UserNotifications
import ServiceManagement

final class ProbeApp: NSObject, NSApplicationDelegate {
    var window: NSWindow!
    var output: NSTextView!
    var chooseButton: NSButton!
    var testButton: NSButton!
    var networkButton: NSButton!
    var syncButton: NSButton!
    var loginButton: NSButton!
    var statusItem: NSStatusItem!
    var timer: Timer?
    var busy = false
    var autoRunning = false
    var notified: [String: String] = UserDefaults.standard.dictionary(forKey: "notifiedSyncErrors") as? [String: String] ?? [:]
    let bookmarkKey = "selectedGitHubFolder"
    let projects = ["discord-newsbot", "discord-notifier", "personal-schedule-app", "schedule-app-handoff-2026-11-03", "turn-boss-prototype"]

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.accessory)
        let menu = NSMenu()
        let item = NSMenuItem()
        menu.addItem(item)
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "終了", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        item.submenu = appMenu
        NSApp.mainMenu = menu

        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 740, height: 500), styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        window.title = "GitHub自動同期"
        window.center()
        let content = window.contentView!
        let explanation = NSTextField(wrappingLabelWithString: "commit済みの変更を30秒ごとに同期します。未commitのファイルがある場合は見送り、競合時は停止して通知します。")
        explanation.frame = NSRect(x: 20, y: 432, width: 700, height: 48)
        explanation.autoresizingMask = [.width, .minYMargin]
        content.addSubview(explanation)
        chooseButton = NSButton(title: "GitHubフォルダを選ぶ", target: self, action: #selector(selectFolder))
        chooseButton.frame = NSRect(x: 20, y: 388, width: 220, height: 32)
        chooseButton.autoresizingMask = [.minYMargin]
        content.addSubview(chooseButton)
        testButton = NSButton(title: "保存した許可で再確認", target: self, action: #selector(testSaved))
        testButton.frame = NSRect(x: 250, y: 388, width: 220, height: 32)
        testButton.autoresizingMask = [.minYMargin]
        content.addSubview(testButton)
        let copy = NSButton(title: "結果をコピー", target: self, action: #selector(copyResult))
        copy.frame = NSRect(x: 490, y: 388, width: 150, height: 32)
        copy.autoresizingMask = [.minYMargin]
        content.addSubview(copy)
        networkButton = NSButton(title: "GitHubへの接続確認", target: self, action: #selector(testNetwork))
        networkButton.frame = NSRect(x: 20, y: 345, width: 220, height: 32)
        networkButton.autoresizingMask = [.minYMargin]
        content.addSubview(networkButton)
        syncButton = NSButton(title: "自動同期を開始", target: self, action: #selector(toggleSync))
        syncButton.frame = NSRect(x: 250, y: 345, width: 220, height: 32)
        syncButton.autoresizingMask = [.minYMargin]
        content.addSubview(syncButton)
        loginButton = NSButton(checkboxWithTitle: "ログイン時に起動", target: self, action: #selector(toggleLogin))
        loginButton.frame = NSRect(x: 20, y: 310, width: 220, height: 28)
        loginButton.autoresizingMask = [.minYMargin]
        loginButton.state = SMAppService.mainApp.status == .enabled ? .on : .off
        content.addSubview(loginButton)
        let scroll = NSScrollView(frame: NSRect(x: 20, y: 20, width: 700, height: 280))
        scroll.autoresizingMask = [.width, .height]
        scroll.hasVerticalScroller = true
        output = NSTextView(frame: scroll.bounds)
        output.isEditable = false
        output.font = NSFont.monospacedSystemFont(ofSize: 12, weight: .regular)
        output.autoresizingMask = [.width]
        output.isVerticallyResizable = true
        output.textContainer?.widthTracksTextView = true
        scroll.documentView = output
        content.addSubview(scroll)
        output.string = "1.「GitHubフォルダを選ぶ」で Documents/GitHub を選択してください。\n2. 結果を確認したら、⌘Qで終了してアプリを開き直してください。\n3.「保存した許可で再確認」を押すと、許可が維持されたか確認できます。\n\n「GitHubへの接続確認」でリモートの読み取りと既存の認証が使えるかを確認できます。"
        statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        statusItem.button?.title = "Git同期"
        let statusMenu = NSMenu()
        let showItem = NSMenuItem(title: "状態を表示", action: #selector(showWindow), keyEquivalent: "")
        showItem.target = self; statusMenu.addItem(showItem)
        let stopItem = NSMenuItem(title: "開始／停止", action: #selector(toggleSync), keyEquivalent: "")
        stopItem.target = self; statusMenu.addItem(stopItem)
        statusMenu.addItem(withTitle: "終了", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        statusItem.menu = statusMenu
        if UserDefaults.standard.bool(forKey: "autoSyncEnabled") {
            DispatchQueue.main.async { self.startSync() }
        }
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { !autoRunning && !busy }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        if busy {
            output.string += "\n処理中です。停止してから処理完了後に終了してください。"
            showWindow()
            return .terminateCancel
        }
        return .terminateNow
    }

    @objc func showWindow() {
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    @objc func toggleLogin() {
        do {
            if loginButton.state == .on { try SMAppService.mainApp.register() }
            else { try SMAppService.mainApp.unregister() }
            if SMAppService.mainApp.status == .requiresApproval {
                output.string += "\nログイン時の起動は、システム設定のログイン項目で許可が必要です。"
            }
        } catch {
            loginButton.state = SMAppService.mainApp.status == .enabled ? .on : .off
            output.string += "\nログイン起動の設定失敗: \(error.localizedDescription)"
        }
    }

    @objc func toggleSync() {
        if autoRunning {
            autoRunning = false
            UserDefaults.standard.set(false, forKey: "autoSyncEnabled")
            timer?.invalidate(); timer = nil
            syncButton.title = "自動同期を開始"
            statusItem.button?.title = "Git同期・停止"
            output.string += "\n自動同期を停止します。実行中のGit処理がある場合は、その完了を待ちます。"
        } else { startSync() }
    }

    func startSync() {
        guard !autoRunning, UserDefaults.standard.data(forKey: bookmarkKey) != nil else {
            output.string += "\n先にGitHubフォルダを選択してください。"; return
        }
        autoRunning = true
        UserDefaults.standard.set(true, forKey: "autoSyncEnabled")
        syncButton.title = "自動同期を停止"
        statusItem.button?.title = "Git同期・実行中"
        UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { _, _ in }
        timer = Timer.scheduledTimer(withTimeInterval: 30, repeats: true) { _ in self.syncTick() }
        syncTick()
    }

    func syncTick() {
        guard autoRunning, !busy else { return }
        runSaved(network: false, synchronize: true)
    }

    @objc func selectFolder() {
        let panel = NSOpenPanel()
        panel.title = "同期対象のGitHubフォルダを選択"
        panel.message = "書類フォルダ全体ではなく、その中のGitHubフォルダを選んでください。"
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.allowsMultipleSelection = false
        panel.prompt = "このフォルダで確認"
        guard panel.runModal() == .OK, let url = panel.url else { return }
        guard url.lastPathComponent == "GitHub" else {
            output.string = "GitHubという名前のフォルダを選び直してください。"
            return
        }
        do {
            let data = try url.bookmarkData(options: .withSecurityScope, includingResourceValuesForKeys: nil, relativeTo: nil)
            UserDefaults.standard.set(data, forKey: bookmarkKey)
            testSaved()
        } catch {
            output.string = "許可の保存に失敗: \(error.localizedDescription)"
        }
    }

    @objc func testSaved() { runSaved(network: false) }
    @objc func testNetwork() { runSaved(network: true) }

    func runSaved(network: Bool, synchronize: Bool = false) {
        guard !busy else { return }
        guard let data = UserDefaults.standard.data(forKey: bookmarkKey) else {
            output.string = "まだフォルダが選択されていません。最初にフォルダを選んでください。"
            return
        }
        do {
            var stale = false
            let url = try URL(resolvingBookmarkData: data, options: .withSecurityScope, relativeTo: nil, bookmarkDataIsStale: &stale)
            guard url.startAccessingSecurityScopedResource() else {
                output.string = "保存した許可を利用できません。フォルダを選び直してください。"
                return
            }
            if stale {
                do {
                    let refreshed = try url.bookmarkData(options: .withSecurityScope, includingResourceValuesForKeys: nil, relativeTo: nil)
                    UserDefaults.standard.set(refreshed, forKey: bookmarkKey)
                } catch {
                    url.stopAccessingSecurityScopedResource()
                    throw error
                }
            }
            busy = true
            chooseButton.isEnabled = false
            testButton.isEnabled = false
            networkButton.isEnabled = false
            output.string = "確認中: \(url.path)\n"
            DispatchQueue.global(qos: .userInitiated).async {
                let result = synchronize ? self.syncAll(url) : (network ? self.checkNetwork(url) : self.checkFolder(url))
                url.stopAccessingSecurityScopedResource()
                DispatchQueue.main.async {
                    self.output.string = result.replacingOccurrences(of: #"https?://[^\s]+"#, with: "[GitHub URL]", options: .regularExpression)
                    self.busy = false
                    self.chooseButton.isEnabled = true
                    self.testButton.isEnabled = true
                    self.networkButton.isEnabled = true
                }
            }
        } catch {
            output.string = "保存した許可の読み込みに失敗: \(error.localizedDescription)"
        }
    }

    func git(_ repo: URL, _ arguments: [String], timeoutSeconds: Double = 45) -> String {
        gitResult(repo, arguments, timeoutSeconds: timeoutSeconds).display
    }

    func gitResult(_ repo: URL, _ arguments: [String], timeoutSeconds: Double = 60) -> GitResult {
        let process = Process()
        guard let executable = Bundle.main.url(forAuxiliaryExecutable: "git") else {
            return GitResult(code: -1, text: "アプリ内のGit本体が見つかりません。再ビルドしてください。\n")
        }
        process.executableURL = executable
        process.currentDirectoryURL = URL(fileURLWithPath: "/")
        process.arguments = ["--no-optional-locks", "-C", repo.path,
            "-c", "credential.helper=", "-c", "credential.helper=readonly-keychain",
            "-c", "credential.interactive=false", "-c", "credential.useHttpPath=false",
            "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
            "-c", "core.pager=cat", "-c", "core.editor=true", "-c", "commit.gpgsign=false",
            "-c", "http.followRedirects=false", "-c", "http.extraHeader=",
            "-c", "http.lowSpeedLimit=1", "-c", "http.lowSpeedTime=15"] + arguments
        var environment = ProcessInfo.processInfo.environment
        environment["GIT_TERMINAL_PROMPT"] = "0"
        environment["GIT_OPTIONAL_LOCKS"] = "0"
        environment["GIT_EXEC_PATH"] = executable.deletingLastPathComponent().path
        environment["GIT_CONFIG_NOSYSTEM"] = "1"
        environment["GIT_CONFIG_GLOBAL"] = "/dev/null"
        environment["GIT_ASKPASS"] = "/usr/bin/false"
        environment["GCM_INTERACTIVE"] = "never"
        for key in Array(environment.keys) where key.hasPrefix("GIT_TRACE") || key == "GIT_CURL_VERBOSE" {
            environment.removeValue(forKey: key)
        }
        process.environment = environment
        let pipe = Pipe()
        process.standardOutput = pipe
        process.standardError = pipe
        do {
            try process.run()
            let timeout = DispatchWorkItem {
                if process.isRunning { process.terminate() }
            }
            DispatchQueue.global().asyncAfter(deadline: .now() + timeoutSeconds, execute: timeout)
            let bytes = pipe.fileHandleForReading.readDataToEndOfFile()
            process.waitUntilExit()
            timeout.cancel()
            let text = String(decoding: bytes, as: UTF8.self)
            return GitResult(code: process.terminationStatus, text: text)
        } catch {
            return GitResult(code: -1, text: "Git起動失敗: \(error.localizedDescription)\n")
        }
    }

    func checkFolder(_ root: URL) -> String {
        var result = "確認日時: \(Date())\n選択フォルダ: \(root.path)\n\n"
        do {
            let children = try FileManager.default.contentsOfDirectory(at: root, includingPropertiesForKeys: nil)
            result += "フォルダ一覧の読み取り: 成功\n\n"
            for name in projects {
                guard let repo = children.first(where: { $0.lastPathComponent == name }) else {
                    result += "[\(name)] 対象なし\n\n"
                    continue
                }
                result += "[\(name)]\nrev-parse:\n" + git(repo, ["rev-parse", "--show-toplevel"])
                result += "status:\n" + git(repo, ["-c", "core.fsmonitor=false", "status", "--short", "--untracked-files=no"]) + "\n"
            }
            result += "全項目が終了コード0なら、このアプリからのローカルGit読み取りは成功です。\n再起動後の許可維持、バックグラウンド実行、通信・認証はそれぞれ別の確認が必要です。"
        } catch {
            result += "フォルダ一覧の読み取り失敗: \(error.localizedDescription)"
        }
        return result
    }

    func checkNetwork(_ root: URL) -> String {
        var result = "確認日時: \(Date())\nGitHubへの接続確認（読み取りのみ）\n\n"
        result += "保存済みの認証を取得するだけで、新しい認証の保存・削除はしません。\nキーチェーンの確認画面が出た場合は、表示内容を確認してください。\n\n"
        // One anonymous connection and one authenticated connection. Do not
        // query the same Keychain entry once for every private repository.
        for (name, needsAuthentication) in [("discord-notifier", false), ("discord-newsbot", true)] {
            let repo = root.appendingPathComponent(name, isDirectory: true)
            guard FileManager.default.fileExists(atPath: repo.path) else { continue }
            let stage = needsAuthentication ? "非公開リポジトリの認証を確認中（この試行だけ）" : "公開リポジトリへの接続を確認中（認証なし）"
            let progress = result + stage + "\n"
            DispatchQueue.main.async { self.output.string = progress }
            let remote = "https://github.com/satsuki-55/\(name).git"
            var options = ["-c", "credential.helper="]
            if needsAuthentication { options += ["-c", "credential.helper=readonly-keychain"] }
            options += ["-c", "credential.interactive=false", "-c", "credential.useHttpPath=false",
                "-c", "http.followRedirects=false", "-c", "http.extraHeader=",
                "-c", "http.lowSpeedLimit=1", "-c", "http.lowSpeedTime=15",
                "ls-remote", "--exit-code", remote, "refs/heads/main"]
            result += "[\(name)]\n" + git(repo, options, timeoutSeconds: needsAuthentication ? 300 : 45) + "\n"
        }
        result += "終了コード0ならリモートのmainを取得できています。公開リポジトリの成功だけでは認証成功の証明にはなりません。非公開リポジトリも成功すれば、その読み取り認証も確認できています。書き込み権限・自動同期はまだ未確認です。"
        return result
    }

    func syncAll(_ root: URL) -> String {
        let engine = SyncEngine(run: { repo, args in self.gitResult(repo, args) })
        var results: [String: String] = [:]
        for name in projects {
            let running = DispatchQueue.main.sync { self.autoRunning }
            if !running { break }
            let repo = root.appendingPathComponent(name, isDirectory: true)
            if !FileManager.default.fileExists(atPath: repo.path) { continue }
            DispatchQueue.main.async { self.output.string = "同期確認中: \(name)\n" }
            results[name] = engine.synchronize(repo, name: name)
        }
        UserDefaults.standard.set(results, forKey: "lastSyncResults")
        var report = "同期確認日時: \(Date())\n\n"
        for name in projects { if let result = results[name] { report += "[\(name)] \(result)\n\n" } }
        var newErrors: [String] = []
        for (name, result) in results {
            if result.hasPrefix("同期済み:") { notified.removeValue(forKey: name) }
            else if result.hasPrefix("エラー:") || result.hasPrefix("停止:") {
                let fingerprint = String(result.split(separator: "\n").first ?? "").components(separatedBy: ": ").prefix(2).joined(separator: ": ")
                if notified[name] != fingerprint { newErrors.append(name) }
                notified[name] = fingerprint
            }
        }
        if !newErrors.isEmpty {
            let content = UNMutableNotificationContent()
            content.title = "GitHub自動同期"
            content.body = newErrors.sorted().joined(separator: "、") + " の同期を確認してください。"
            content.sound = .default
            UNUserNotificationCenter.current().add(UNNotificationRequest(identifier: UUID().uuidString, content: content, trigger: nil))
        }
        UserDefaults.standard.set(notified, forKey: "notifiedSyncErrors")
        report += "30秒ごとに確認します。未commitの変更は自動ではcommitしません。"
        return report
    }

    @objc func copyResult() {
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(output.string, forType: .string)
    }
}

let app = NSApplication.shared
let delegate = ProbeApp()
app.delegate = delegate
app.run()
