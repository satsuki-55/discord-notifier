# Macのcommit後自動同期

Macのログイン中、30秒ごとに明示したリポジトリの `main` と `origin/main` を同期します。ファイル監視・自動commitは行いません。GitHub Actions側の動画通知はこのサービスと独立しています。

## 一度だけ登録する

通常のMacのターミナルで実行します。sudoは不要です。

```bash
bash /Users/takeuchishun/Documents/GitHub/discord-notifier/tools/mac-git-sync/install.sh
```

登録直後から通信します。現在commit済み・未pushの通知プログラム変更と、この同期ツールのcommitも同期対象です。

対象は `GitHub` フォルダ直下の次の5件（存在するものだけ）です。

- discord-newsbot
- discord-notifier
- personal-schedule-app
- schedule-app-handoff-2026-11-03
- turn-boss-prototype

登録時にGitHubの `satsuki-55/<リポジトリ名>` であることを確認し、以後も登録したURL以外には送信しません。将来作ったフォルダを勝手に対象へ追加しません。

## 動作

- 未commitの変更（未追跡ファイルを含む）があれば、そのリポジトリの処理を見送ります。
- 別ブランチ、merge/rebase等の作業中、上流ブランチの変更は見送ります。
- リモートだけが進んでいればfast-forwardで取り込みます。
- ローカルとリモートの双方が進んでいれば、`git merge-tree --write-tree` で事前確認し、競合しないときだけ通常のmergeを実行してpushします。変更を統合するmerge commitが作られる場合があります。
- 競合時は作業ファイルを変更せず見送り、状態ファイルへ記録します。通常のGit mergeと同様、変更開始の瞬間まで他の操作を完全には排他できません。編集開始を再確認しますが、同期中に別のGit操作を同時に実行するのは避けてください。
- add・stash・reset・force push・ブランチ削除をしません。
- 終了時にGitHubの先端とローカルHEADの一致を確認します。
- 認証は既存のMacのGit認証を使います。パスワード・トークンをスクリプトに保存しません。対話入力は無効なので、認証切れの際はターミナルから再認証が必要です。
- オフライン・スリープ中は同期できません。復帰後に再試行します。

## 状態の確認

登録後、少し待って次を実行します。各リポジトリが `synced: <commit>` なら、その確認時点で一致しています。

```bash
cat "$HOME/Library/Application Support/CommitGitSync/status.json"
```

- `skipped: uncommitted files`：編集中なので正常に見送っています。
- `paused: changes conflict`：競合しています。手動での統合が必要です。
- `error: git fetch failed` 等：通信や認証を確認してください。

**新しいエラー・競合が発生すると、Macに「GitHub自動同期」というタイトルの通知を出します。** 同じエラーが継続する間は繰り返さず、同期成功を確認した後に再発した場合は再通知します。複数リポジトリの新規エラーは1件にまとめます。編集中・別ブランチ・Git操作中の見送りでは通知しません。
通知の詳細は状態ファイル・ログで確認します。常駐登録そのものの成功と、各リポジトリの同期成功は別です。macOSの通知許可や集中モードで画面に出ない場合があります。通知はAppleScriptの `display notification` を使い、リポジトリ名だけを表示します。URL・認証情報やGitの詳細エラーは通知本文に含めません。Macでの初回動作時に通知を許可してください。

```bash
cat "$HOME/Library/Logs/CommitGitSync/error.log"
tail -10 "$HOME/Library/Logs/CommitGitSync/sync.log"
```

`Operation not permitted` の場合は、macOSのDocumentsフォルダへのアクセス制限の可能性があります。エラーログを確認してから必要な設定を判断してください。

## 停止

```bash
bash /Users/takeuchishun/Documents/GitHub/discord-notifier/tools/mac-git-sync/uninstall.sh
```

停止してもリポジトリ、設定、ログは削除しません。

## 更新・対象の調整

実行用ファイルは `~/Library/Application Support/CommitGitSync` にコピーされます。このフォルダ内のコードを更新したら、登録コマンドをもう一度実行してください。
対象を減らす場合は、停止後にインストール先の `config.json` の該当項目を除いてから、同じplistを `launchctl bootstrap` で再登録できます。登録コマンドを再実行すると対象リストは上記5件に戻ります。

## 検証

外部通信をしない一時リポジトリで、push、pull、双方の変更の統合、未commit保護、競合時の作業ファイル保護、別ブランチ・異なるremoteの見送りを検証しています。

```bash
python3 -m unittest discover -s tools/mac-git-sync -p test_sync.py -v
```
