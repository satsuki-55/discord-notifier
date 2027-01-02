# discord-notifier

RSSフィードやYouTubeチャンネルの新着を確認し、Discord webhookへ通知する小さなスクリプトです。

BBC、NHK、GizmodoなどのニュースRSSや、指定したYouTubeチャンネルを巡回して、新しい記事・動画だけをDiscordに投稿します。`discord-newsbot` と組み合わせると、ここで流したニュースをBot側で深掘り解説・日次要約できます。

## 主な機能

- YouTube新着通知
  - 指定したYouTubeチャンネルのRSSから最新動画を確認します。
  - RSSがHTTPエラー・通信エラー・タイムアウト・解析エラーになる場合は、公式チャンネルの動画一覧から最新の通常動画を取得します（この代替経路ではShorts・ライブは対象外です）。
  - 切り替え理由と代替取得の成否をログに残します。両方失敗した場合は通知済みの記録を進めず、次の定期実行で再確認します。
  - 通知済み動画IDの履歴に含まれない場合だけDiscordに送信します。RSSと動画一覧の切り替えで同じ動画が再登場しても再送しません。

- RSS新着通知
  - BBC、NHK、GizmodoなどのRSSフィードを確認します。
  - 未通知の記事だけをDiscordに送信します。
  - 記事タイトル、概要、URLを投稿します。

- 重複通知の防止
  - `state.json` に通知済みの記事IDや動画IDを保存します。
  - YouTubeの送信済み動画IDは件数・期間の上限なく保持し、自動通知と手動送信で共通の履歴を参照します。既存の履歴と旧形式（動画ID1件）も引き継ぎます。RSS記事の履歴は通知先ごとに最新200件を保持します。

## 構成

- `notify.py`
  - RSS/YouTubeの取得、新着判定、Discord webhook送信を行う本体です。
- `config.json`
  - 通知元の一覧を管理します。
  - `type` で `youtube` または `rss` を指定します。
  - `webhook` には `.env` 側のwebhook名を指定します。
- `state.json`
  - 前回どこまで通知したかを保存します。
- `.env`
  - Discord webhook URLなどの秘密情報を置きます。Git管理しない想定です。

## 必要な環境変数

`.env` に、`config.json` の `webhook` 名に対応するDiscord webhook URLを設定します。

例:

```env
DISCORD_WEBHOOK_YOUTUBE=...
DISCORD_WEBHOOK_BBC=...
DISCORD_WEBHOOK_NHK=...
DISCORD_WEBHOOK_GIZMODO=...
```

`config.json` で `"webhook": "bbc"` と書いた場合、スクリプトは `DISCORD_WEBHOOK_BBC` を探します。

## 共通YouTube通知先

全13チャンネル（QuizKnock、GameKnack、QuizKnockと学ぼう、マグロヘッド、NON STYLEチャンネル、草の人、ゆっくり短足猫、転転飯店、ぼくわたチャンネル、崩壊：スターレイル、アークナイツ：エンドフィールド、ゼンレスゾーンゼロ、無限大Ananta）を `DISCORD_WEBHOOK_YOUTUBE` に送信します。旧チャンネル別のWebhook変数は不要です。

投稿名は設定の各チャンネル名、アイコンは各公式チャンネルページの `og:image` から取得し、Discordの `username` / `avatar_url` に指定します。QuizKnock系も3チャンネルそれぞれの名前・アイコンで表示します。新着がある時だけアイコンを取得し、取得に失敗した場合は通知済みにせず次回再試行します。既存の動画ID履歴を維持するため、通知先変更だけで再送されることはありません。
手動のNON STYLE選択動画送信も共通Webhookを使い、実際の投稿元（NON STYLEまたは吉本興業）の名前・アイコンで送ります。

1. Discordの「youtube」テキストチャンネル用Webhookを作成します。
2. GitHubリポジトリの Settings → Secrets and variables → Actions に、`DISCORD_WEBHOOK_YOUTUBE` というRepository secretを作り、そのWebhook URLを設定します。
3. ローカル実行でも同名の環境変数を `.env` に設定します。

新しく登録したチャンネルは、最初の実行で取得できた最新5件までを通知します。チャンネルの全過去動画は巡回しません。
各実行で最新5件を確認し、通知済みIDを除いて古い順に送ります。RSSは公開日時で並べ替えます。確認の間に6件以上投稿された場合や、取得元に掲載されない動画は取りこぼす可能性があります。初回適用時には最新5件のうち未通知の過去動画も届く場合があります。RSSの代替取得ではShorts・ライブは対象外です。
通知本体のGitHub Actionsは現在手動実行のみです。外部の定期実行元を使っている場合は、その実行環境にも同じ環境変数を設定してください。

確認した公式チャンネル:

- [草の人](https://www.youtube.com/channel/UC9WMsQHOevJPa7tAIRAri7g)
- [ゆっくり短足猫](https://www.youtube.com/channel/UCeDSyYlIqtR81YHVwGZ7tww)（[@tansoku_neko](https://www.youtube.com/@tansoku_neko)）
- [転転飯店](https://www.youtube.com/channel/UCoUExOZwk3jfwCx2RJO0qzw)
- [ぼくわたチャンネル](https://www.youtube.com/channel/UCC05bq9aihDQQFcw7VpRylA)

- [崩壊：スターレイル](https://www.youtube.com/channel/UCrzCIt5o0X88G9bCdrdbv6g)
- [アークナイツ：エンドフィールド](https://www.youtube.com/channel/UCGVCAOZvDH7_fmuRVxkusFQ)
- [ゼンレスゾーンゼロ-ZZZ-公式](https://www.youtube.com/channel/UCt09C9DPSuOGpHoitbcyCIQ)
- [無限大Ananta](https://www.youtube.com/channel/UCKhpzSQtTl57DBAIRd-5bTQ)

## 設定例

```json
{
  "type": "rss",
  "name": "BBC Top Stories",
  "url": "https://feeds.bbci.co.uk/news/rss.xml",
  "webhook": "bbc"
}
```

```json
{
  "type": "youtube",
  "name": "QuizKnock",
  "channel_id": "UCQ_MqAw18jFTlBB-f8BP7dw",
  "webhook": "youtube"
}
```

## 実行

```bash
python notify.py
```

定期実行したい場合は、cron、launchd、GitHub Actionsなどから `python notify.py` を呼び出す形にできます。

## 補足

- `.env` にはDiscord webhook URLが入るため、公開しないでください。
- `state.json` を消すと、過去の記事や動画が再通知される可能性があります。
- 通信エラーやRSS取得エラーが起きた場合は、対象ソース名とエラー内容を表示して次のソースへ進みます。

表示名・アイコン指定の仕様: https://discord.com/developers/docs/resources/webhook#execute-webhook

## 選択動画の手動送信と履歴

`send_selected_videos.py` と通常通知は `state.json` の同じYouTube送信履歴を使います。記録済みの動画は手動指定でも送信前にスキップし、成功した動画は1件ごとに履歴を保存します。後続の送信が失敗しても、成功済みの記録は残ります。手動送信Actionsも終了時（送信エラー時を含む）に変更された履歴をcommit・pushします。両Actionsは同じconcurrency groupで直列実行し、実行開始時のmainを取得します。ローカルから同時に複数の送信処理を起動しないでください。

ユーザーが明示的に再送を依頼した場合だけ、手動送信Actionsの `force_resend` を有効にするか、ローカルで `FORCE_RESEND=true` を指定します。再送後も履歴の同じIDを重複して増やしません。通常は無効です。

今回の変更以前に削除された履歴や、旧手動送信で記録されなかった過去分は自動では復元できません。また、Discordへの送信直後・履歴保存前の強制終了や、履歴のGitHub保存失敗では再送の可能性が残ります。表示確認用の「通知テスト」は意図的な再送として履歴の対象外です。

## 全YouTubeチャンネルの送信テスト

Actions → **Test all YouTube notifications** → **Run workflow** で、登録済み全13チャンネルの最新動画を各1件、名前・アイコン付きで共通Webhookへ実送信します。投稿には「通知テスト」と表示します。通知済みの動画もテストとして送信しますが、`state.json` は読み書きしません。ニュースRSSは送信しません。`channel_ids` にチャンネルIDを空白区切りで指定すると、そのチャンネルだけをテストします。空欄の場合は全チャンネルが対象です。
Discordの保存確認を待ち、全チャンネルを試行したうえで件数を報告します。1件でも失敗した場合はワークフローが失敗します。アイコンや動画の取得失敗も対象です。ローカルでは `.env` にWebhookを設定して `python3 test_youtube_notifications.py` で実行できます。

## 公開前の動画の保留

ユーザーが明示的に送信を指定した過去動画は、`youtube_pending:<チャンネルID>` の対象項目に `"manual_request": true` を付けて登録できます。この場合は公式oEmbedで投稿元とタイトルを照合して送信し、通常の通知済み履歴へ記録します。これは再生可否の確認ではありません。自動で発見した動画は従来の公開確認を使い、oEmbedの取得や投稿元の照合に失敗した手動指定動画も保留を維持します。

RSSに載っていても、送信前にYouTube動画ページの再生状態を確認します。公開予約・プレミア待機中・非公開・再生不可は通知せず、`youtube_pending:<チャンネルID>` に候補を保存して次回再確認します。取得・解析に失敗した場合も通知済みにはしません。保留した動画は最新5件から外れても確認し、公開後に送ります。開始済みのライブ・プレミアは通知対象です。確認時の地域・年齢・ログイン制限でも保留になる場合があります。

既に送信済みの動画IDは引き続き再送しません。この変更以前に予告段階で通知した動画の公開時再通知は自動では行いません。テスト専用の最新動画送信は通常通知とは別で、手動の表示確認用です。
