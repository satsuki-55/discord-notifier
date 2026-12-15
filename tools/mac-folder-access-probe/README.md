# 選択フォルダのアクセス確認アプリ（試作）

フルディスクアクセスを付けず、ユーザーが選択した `Documents/GitHub` の許可を保存し、アプリからローカルGitを実行できるか確認する試作です。App Sandbox、ユーザー選択フォルダへの読み書き、app-scoped bookmarkを使います。ネットワーク許可は付けません。

## 起動と確認

1. `build/GitHubFolderProbe.app` をFinderから開きます。
2. 「GitHubフォルダを選ぶ」を押し、`/Users/takeuchishun/Documents/GitHub` を選びます。Documents全体は選びません。
3. フォルダ一覧、各リポジトリの `git rev-parse --show-toplevel` と `git status --short --untracked-files=no` の結果を確認します。Gitの任意ロックは無効にし、commit・push・pullを実行しません。
4. 「結果をコピー」で結果をチャットに貼れます。リポジトリのパスと変更ファイル名が含まれます。
5. ⌘Qでアプリを終了し、同じアプリを再起動して「保存した許可で再確認」を押します。フォルダを選び直さずに成功するかを確認します。

権限設定・既存LaunchAgentは変更しません。Git内部の予期しない書き込みをOSレベルで全面禁止する試作ではありませんが、呼び出すのは上記の読み取り確認コマンドのみです。

## 未確認事項

- ユーザー操作でフォルダを選んだ後のGit読み取りと、アプリ再起動後の許可維持は実機での操作が必要です。
- 初回試作では `/usr/bin/git` が内部で呼ぶxcrunがSandbox内で拒否されました。v0.2では、このMacのCommand Line ToolsにあるGit実体をアプリ内へコピーし、親アプリのSandboxを継承する子実行ファイルとして署名します。Sandboxやフォルダ制限は解除しません。Git本体はビルド生成物としてのみ保持し、リポジトリへ追加しません。読み取り確認で必要なライブラリがOS標準のもののみであることを確認しました。ネットワーク用ヘルパーや認証処理はまだ同梱・確認していません。
- ネット通信、GitHub認証・キーチェーン、バックグラウンド実行、同期処理はまだ組み込みません。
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
