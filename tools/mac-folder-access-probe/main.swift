import AppKit

final class ProbeApp: NSObject, NSApplicationDelegate {
    var window: NSWindow!
    var output: NSTextView!
    var chooseButton: NSButton!
    var testButton: NSButton!
    let bookmarkKey = "selectedGitHubFolder"
    let projects = ["discord-newsbot", "discord-notifier", "personal-schedule-app", "schedule-app-handoff-2026-11-03", "turn-boss-prototype"]

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.regular)
        let menu = NSMenu()
        let item = NSMenuItem()
        menu.addItem(item)
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "終了", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        item.submenu = appMenu
        NSApp.mainMenu = menu

        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 740, height: 500), styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        window.title = "GitHubフォルダのアクセス確認"
        window.center()
        let content = window.contentView!
        let explanation = NSTextField(wrappingLabelWithString: "GitHubフォルダを選び、Gitで読み取れるか確認します。commit・pull・pushやファイルの変更は行いません。")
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
        let scroll = NSScrollView(frame: NSRect(x: 20, y: 20, width: 700, height: 350))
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
        output.string = "1.「GitHubフォルダを選ぶ」で Documents/GitHub を選択してください。\n2. 結果を確認したら、⌘Qで終了してアプリを開き直してください。\n3.「保存した許可で再確認」を押すと、許可が維持されたか確認できます。\n\nネット接続・GitHub認証は、この試作では確認しません。"
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }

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

    @objc func testSaved() {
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
            chooseButton.isEnabled = false
            testButton.isEnabled = false
            output.string = "確認中: \(url.path)\n"
            DispatchQueue.global(qos: .userInitiated).async {
                let result = self.checkFolder(url)
                url.stopAccessingSecurityScopedResource()
                DispatchQueue.main.async {
                    self.output.string = result
                    self.chooseButton.isEnabled = true
                    self.testButton.isEnabled = true
                }
            }
        } catch {
            output.string = "保存した許可の読み込みに失敗: \(error.localizedDescription)"
        }
    }

    func git(_ repo: URL, _ arguments: [String]) -> String {
        let process = Process()
        guard let executable = Bundle.main.url(forAuxiliaryExecutable: "git") else {
            return "アプリ内のGit本体が見つかりません。再ビルドしてください。\n"
        }
        process.executableURL = executable
        process.currentDirectoryURL = URL(fileURLWithPath: "/")
        process.arguments = ["--no-optional-locks", "-C", repo.path] + arguments
        var environment = ProcessInfo.processInfo.environment
        environment["GIT_TERMINAL_PROMPT"] = "0"
        environment["GIT_OPTIONAL_LOCKS"] = "0"
        process.environment = environment
        let pipe = Pipe()
        process.standardOutput = pipe
        process.standardError = pipe
        do {
            try process.run()
            let bytes = pipe.fileHandleForReading.readDataToEndOfFile()
            process.waitUntilExit()
            let text = String(decoding: bytes, as: UTF8.self)
            return "終了コード: \(process.terminationStatus)\n\(text.isEmpty ? "（出力なし）\n" : text)"
        } catch {
            return "Git起動失敗: \(error.localizedDescription)\n"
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

    @objc func copyResult() {
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(output.string, forType: .string)
    }
}

let app = NSApplication.shared
let delegate = ProbeApp()
app.delegate = delegate
app.run()
