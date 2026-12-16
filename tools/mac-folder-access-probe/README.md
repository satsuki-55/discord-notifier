# 選択フォルダのアクセス確認アプリ（試作）

フルディスクアクセスを付けず、ユーザーが選択した `Documents/GitHub` の許可を保存し、アプリからローカルGitを実行できるか確認する試作です。App Sandbox、ユーザー選択フォルダへの読み書き、app-scoped bookmarkを使います。v0.3からGitHubへの読み取り確認のため、外向きネットワーク接続の権限を追加しています。フォルダ権限は選択した範囲のままで、フルディスクアクセスは使いません。

## 起動と確認

1. `build/GitHubFolderProbe.app` をFinderから開きます。
2. 「GitHubフォルダを選ぶ」を押し、`/Users/takeuchishun/Documents/GitHub` を選びます。Documents全体は選びません。
3. フォルダ一覧、各リポジトリの `git rev-parse --show-toplevel` と `git status --short --untracked-files=no` の結果を確認します。Gitの任意ロックは無効にし、commit・push・pullを実行しません。
4. 「結果をコピー」で結果をチャットに貼れます。リポジトリのパスと変更ファイル名が含まれます。
5. ⌘Qでアプリを終了し、同じアプリを再起動して「保存した許可で再確認」を押します。フォルダを選び直さずに成功するかを確認します。

権限設定・既存LaunchAgentは変更しません。Git内部の予期しない書き込みをOSレベルで全面禁止する試作ではありませんが、呼び出すのは上記の読み取り確認コマンドのみです。

## 未確認事項

- ユーザー操作でフォルダを選んだ後のGit読み取りと、アプリ再起動後の許可維持は実機での操作が必要です。
- 初回試作では `/usr/bin/git` が内部で呼ぶxcrunがSandbox内で拒否されました。v0.2では、このMacのCommand Line ToolsにあるGit実体をアプリ内へコピーし、親アプリのSandboxを継承する子実行ファイルとして署名します。Sandboxやフォルダ制限は解除しません。Git本体はビルド生成物としてのみ保持し、リポジトリへ追加しません。読み取り確認で必要なライブラリがOS標準のもののみであることを確認しました。v0.3ではHTTPS接続用ヘルパーと、このMacの既存キーチェーン認証を読み取るヘルパーも同梱します。子実行ファイルは親のSandboxを継承する署名にし、AppleScriptや外部ターミナルへの迂回はしません。
- ネット通信、GitHub認証・キーチェーンはv0.3の「GitHubへの接続確認」で実機検証します。バックグラウンド実行、同期処理はまだ組み込みません。
- アドホック署名のローカル試作です。アプリを再ビルド・再署名すると、選び直しが必要になる場合があります。製品版の署名・配布構成は別途検討します。
- macOSのセキュリティ警告で起動できない場合は、無理に解除せず表示内容を確認してください。

## ビルド

Command Line ToolsのSwiftとApple標準フレームワークでビルドします。追加のSDKや依存パッケージはインストールしません。

```bash
bash tools/mac-folder-access-probe/build.sh
```

生成アプリは `build/` に置き、Gitにはソースとビルド手順だけを保存します。

## 根拠

- https://developer.apple.com/documentation/security/accessing-files-from-the-macos-app-sandbox
- https://developer.apple.com/documentation/foundation/nsurl/bookmarkdata(options:includingresourcevaluesforkeys:relativeto:)

選択したフォルダ配下のアクセスと、security-scoped bookmarkによる再起動後のアクセスがAppleの仕組みとして用意されています。ただし、今回のGit・認証との組み合わせの動作を保証するものではありません。

## v0.4: GitHub接続の確認

アプリを⌘Qで終了して新版を開き、「GitHubへの接続確認」を押します。許可を再利用できない場合はGitHubフォルダを選び直してください。

- v0.4では、認証なしの公開 `discord-notifier` と、認証ありの非公開 `discord-newsbot` の2件のみに対して `git ls-remote --exit-code ... refs/heads/main` を実行します。
- commit・fetch・pull・pushはしません。リモートの参照読み取りだけです。
- Gitの一般設定はこの試作では読み込まず、キーチェーン認証ヘルパーを明示指定します。独自の認証ツール・SSH設定などはまだ対応しません。
- 認証ヘルパーへの操作は `get` だけを通し、`store` / `erase` は無視します。認証情報を表示・ファイル保存・削除しません。ユーザー名・パスワードをチャットに貼る必要はありません。
- キーチェーンやネット接続についてmacOSが許可を求めた場合は、実際の対象を確認して判断してください。フルディスクアクセスは不要です。
- 公開の接続は45秒、非公開の認証確認はパスワード入力を待てるよう300秒の終了タイマーを付けています。Gitのトレースは無効にし、表示するURLを伏せます。
- 公開リポジトリは認証なしでも取得できるため、その成功だけで認証確認済みとはしません。非公開リポジトリの読み取り成功を別に評価します。
- 読み取り成功でもpush権限の検証にはなりません。

参考: https://git-scm.com/docs/gitcredentials 、 https://developer.apple.com/documentation/bundleresources/entitlements/com.apple.security.network.client

v0.3は非公開リポジトリごとに同じキーチェーンの許可画面が出る構成だったため、v0.4では認証対象を1件だけにしました。UIに現在の段階を表示し、拒否・失敗した後は他の非公開リポジトリの確認へ進みません。Macのログインパスワードとログインキーチェーンのパスワードが一致していないケースもあるため、入力しても同じ画面が消えない原因がこのループだとは断定しません。

## v1.0: 自動同期

公開・非公開リポジトリへの読み取り接続は実機で成功しました。新版は次の手順で導入します。

1. 旧アプリを⌘Qで終了します。
2. `bash tools/mac-folder-access-probe/install.sh` を実行します。
3. 開いたアプリで必要ならGitHubフォルダを選び直し、「自動同期を開始」を押します。
4. 通知を許可し、「ログイン時に起動」をオンにします。

配置先は `~/Applications/GitHubCommitSync.app` です。旧Python LaunchAgentは登録解除し、plistを `.disabled` に退避します。旧設定・ログは残します。フォルダ選択の許可とキーチェーンの許可が再び必要な場合があります。

- 既存5リポジトリのmainだけを30秒間隔で確認します。編集中、別ブランチ、Git操作中は見送ります。自動commitはしません。
- リモート変更を取り込み、ローカルcommitを通常pushします。分岐している場合は事前に競合確認し、競合しなければマージcommitを作成します。競合する場合はファイルを変更せず、そのリポジトリの同期を見送ります。force pushはしません。
- リポジトリ間では同期を続けます。同じエラーの通知は抑制し、復旧後の再発時に通知します。詳細はアプリ内「状態を表示」で確認します。
- Dockには表示せず、ウィンドウを閉じてもメニューバーの「Git同期」で動き続けます。「状態を表示」でウィンドウを開き直せます。終了・スリープ中は同期しません。処理が30秒を超える場合は重複実行しません。
- 「停止」は処理中のGitコマンドの完了を待ちます。処理中の終了は避ける構成です。
- 通知の表示とログイン起動、実機の自動pushは導入後に確認が必要です。接続テスト成功だけで書き込み成功とは判定しません。

同期エンジンの検証（実際のリポジトリは変更しない一時フォルダのテスト）:

```bash
xcrun swiftc tools/mac-folder-access-probe/SyncEngine.swift tools/mac-folder-access-probe/test-engine.swift -o /tmp/commit-sync-engine-tests
/tmp/commit-sync-engine-tests
```

ログイン起動にはApple標準のSMAppService、通知にはUserNotificationsを使用します。
参考: https://developer.apple.com/documentation/servicemanagement/smappservice 、 https://developer.apple.com/documentation/usernotifications
