import Foundation

@main struct EngineTests {
    static func main() throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: root) }
        func git(_ repo: URL, _ args: [String]) -> GitResult {
            let task = Process(); task.executableURL = URL(fileURLWithPath: "/usr/bin/git")
            task.arguments = ["-C", repo.path] + args
            let pipe = Pipe(); task.standardOutput = pipe; task.standardError = pipe
            do { try task.run() } catch { return GitResult(code: -1, text: error.localizedDescription) }
            let output = pipe.fileHandleForReading.readDataToEndOfFile(); task.waitUntilExit()
            return GitResult(code: task.terminationStatus, text: String(decoding: output, as: UTF8.self))
        }
        func must(_ repo: URL, _ args: [String]) { let r = git(repo,args); precondition(r.code == 0, r.text) }
        let remote = root.appendingPathComponent("remote.git"), local = root.appendingPathComponent("local"), other = root.appendingPathComponent("other")
        must(root,["init","--bare",remote.path]); must(root,["clone",remote.path,local.path]); must(local,["checkout","-b","main"])
        func identity(_ repo: URL) { must(repo,["config","user.name","Test"]); must(repo,["config","user.email","test@example.com"]) }
        func commit(_ repo: URL, _ name: String, _ text: String) throws { try text.write(to: repo.appendingPathComponent(name), atomically: true, encoding: .utf8); must(repo,["add",name]); must(repo,["commit","-m","test"]) }
        identity(local); try commit(local,"base.txt","base"); must(local,["push","-u","origin","main"])
        must(root,["clone","-b","main",remote.path,other.path]); identity(other)
        let engine = SyncEngine(run: git, expectedRemote: { _ in remote.path })
        try commit(local,"local.txt","local")
        do { let result = engine.synchronize(local,name:"test"); precondition(result.hasPrefix("同期済み:"),result) }; print("push: OK")
        must(other,["pull","--ff-only"]); try commit(other,"remote.txt","remote"); must(other,["push"])
        do { let result = engine.synchronize(local,name:"test"); precondition(result.hasPrefix("同期済み:"),result) }; print("pull: OK")
        try "draft".write(to: local.appendingPathComponent("draft.txt"),atomically:true,encoding:.utf8)
        let before = git(local,["rev-parse","HEAD"]).text
        precondition(engine.synchronize(local,name:"test").hasPrefix("見送り:")); precondition(git(local,["rev-parse","HEAD"]).text == before)
        try FileManager.default.removeItem(at:local.appendingPathComponent("draft.txt")); print("uncommitted protection: OK")
        try commit(local,"one.txt","local"); try commit(other,"two.txt","remote"); must(other,["push"])
        do { let result = engine.synchronize(local,name:"test"); precondition(result.hasPrefix("同期済み:"),result) }; precondition(FileManager.default.fileExists(atPath:local.appendingPathComponent("two.txt").path)); print("divergent merge: OK")
        must(other,["pull","--ff-only"]); try commit(local,"base.txt","left"); try commit(other,"base.txt","right"); must(other,["push"])
        let tip = git(local,["rev-parse","HEAD"]).text
        precondition(engine.synchronize(local,name:"test").hasPrefix("停止: 競合")); precondition(git(local,["rev-parse","HEAD"]).text == tip)
        let preserved = try String(contentsOf:local.appendingPathComponent("base.txt"), encoding: .utf8); precondition(preserved == "left"); print("conflict leaves working files unchanged: OK")
        must(local,["checkout","-b","work"]); precondition(engine.synchronize(local,name:"test").hasPrefix("見送り:")); print("different branch: OK")
    }
}
