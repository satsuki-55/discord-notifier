import Foundation
import Darwin

struct GitResult {
    let code: Int32
    let text: String
    var display: String { "終了コード: \(code)\n\(text.isEmpty ? "（出力なし）\n" : text)" }
}

struct SyncFailure: Error { let message: String }

final class SyncEngine {
    typealias Runner = (URL, [String]) -> GitResult
    let run: Runner
    let expectedRemote: (String) -> String
    init(run: @escaping Runner, expectedRemote: @escaping (String) -> String = { "https://github.com/satsuki-55/\($0).git" }) {
        self.run = run
        self.expectedRemote = expectedRemote
    }
    func checked(_ repo: URL, _ args: [String]) throws -> String {
        let result = run(repo, args)
        guard result.code == 0 else { throw SyncFailure(message: "\(args.first ?? "Git")失敗: \(result.text.prefix(600))") }
        return result.text.trimmingCharacters(in: .whitespacesAndNewlines)
    }
    func cleanMain(_ repo: URL) throws -> Bool {
        try checked(repo, ["branch", "--show-current"]) == "main" && checked(repo, ["status", "--porcelain", "--untracked-files=normal"]).isEmpty
    }
    func synchronize(_ repo: URL, name: String) -> String {
        do {
            guard try URL(fileURLWithPath: checked(repo, ["rev-parse", "--show-toplevel"])).resolvingSymlinksInPath().path == repo.resolvingSymlinksInPath().path else { return "停止: リポジトリの場所が一致しません" }
            let gitDirectory = try checked(repo, ["rev-parse", "--path-format=absolute", "--git-common-dir"])
            let descriptor = open(gitDirectory + "/commit-sync.lock", O_CREAT | O_RDWR, mode_t(0o600))
            guard descriptor >= 0 else { return "エラー: 同期ロックを作成できません" }
            defer { close(descriptor) }
            guard flock(descriptor, LOCK_EX | LOCK_NB) == 0 else { return "見送り: 別の同期が実行中" }
            defer { flock(descriptor, LOCK_UN) }
            for marker in ["MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply", "BISECT_LOG"] {
                let path = try checked(repo, ["rev-parse", "--path-format=absolute", "--git-path", marker])
                if FileManager.default.fileExists(atPath: path) { return "見送り: Git操作中" }
            }
            guard try cleanMain(repo) else { return "見送り: 未commitの変更または別ブランチ" }
            guard try checked(repo, ["remote", "get-url", "origin"]) == expectedRemote(name) else { return "停止: 登録した送信先と一致しません" }
            guard try checked(repo, ["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}"]) == "origin/main" else { return "停止: 上流ブランチがorigin/mainではありません" }
            _ = try checked(repo, ["fetch", "--quiet", "--no-tags", expectedRemote(name), "+refs/heads/main:refs/remotes/origin/main"])
            guard try cleanMain(repo) else { return "見送り: 取得中に編集が始まりました" }
            let local = try checked(repo, ["rev-parse", "HEAD"])
            let remote = try checked(repo, ["rev-parse", "refs/remotes/origin/main"])
            if local != remote {
                let localIsAncestor = run(repo, ["merge-base", "--is-ancestor", local, remote])
                guard localIsAncestor.code == 0 || localIsAncestor.code == 1 else { throw SyncFailure(message: "履歴の確認に失敗しました") }
                if localIsAncestor.code == 0 {
                    _ = try checked(repo, ["merge", "--ff-only", remote])
                } else {
                    let remoteIsAncestor = run(repo, ["merge-base", "--is-ancestor", remote, local])
                    guard remoteIsAncestor.code == 0 || remoteIsAncestor.code == 1 else { throw SyncFailure(message: "履歴の確認に失敗しました") }
                    if remoteIsAncestor.code == 1 {
                        let preview = run(repo, ["merge-tree", "--write-tree", local, remote])
                        if preview.code == 1 { return "停止: 競合しています。手動での統合が必要です" }
                        guard preview.code == 0 else { throw SyncFailure(message: "統合前の確認に失敗しました") }
                        guard try cleanMain(repo), try checked(repo, ["rev-parse", "HEAD"]) == local else { return "見送り: 統合前に変更がありました" }
                        _ = try checked(repo, ["-c", "user.name=GitHub Auto Sync", "-c", "user.email=github-sync@localhost", "merge", "--no-edit", remote])
                    }
                }
                guard try cleanMain(repo) else { return "見送り: 編集が始まったため送信しません" }
                let tip = try checked(repo, ["rev-parse", "HEAD"])
                _ = try checked(repo, ["push", "--quiet", expectedRemote(name), "\(tip):refs/heads/main"])
            }
            let tip = try checked(repo, ["rev-parse", "HEAD"])
            let advertised = try checked(repo, ["ls-remote", "--exit-code", expectedRemote(name), "refs/heads/main"])
            guard advertised.split(whereSeparator: { $0.isWhitespace }).first.map(String.init) == tip else { return "保留: GitHub側が進みました。次回再確認します" }
            return "同期済み: \(tip.prefix(12))"
        } catch let failure as SyncFailure { return "エラー: " + failure.message }
        catch { return "エラー: " + error.localizedDescription }
    }
}
