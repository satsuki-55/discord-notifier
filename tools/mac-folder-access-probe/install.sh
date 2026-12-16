#!/bin/bash
set -euo pipefail
SOURCE_DIR="$(cd "$(dirname "$0")" && pwd)"
APP="$SOURCE_DIR/build/GitHubFolderProbe.app"
DEST="$HOME/Applications/GitHubCommitSync.app"
if [[ ! -d "$APP" ]]; then bash "$SOURCE_DIR/build.sh"; fi
/usr/bin/codesign --verify --deep --strict "$APP"
if [[ -e "$DEST" ]]; then
  ID=$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$DEST/Contents/Info.plist")
  [[ "$ID" == "local.commit-git-sync.folder-probe" ]] || { echo '同名の別アプリがあるため停止しました。'; exit 1; }
fi
mkdir -p "$HOME/Applications"
/usr/bin/ditto "$APP" "$DEST"
/usr/bin/codesign --verify --deep --strict "$DEST"
OLD="$HOME/Library/LaunchAgents/local.commit-git-sync.plist"
if [[ -f "$OLD" ]]; then
  /bin/launchctl bootout "gui/$(id -u)" "$OLD" 2>/dev/null || true
  mv "$OLD" "$OLD.disabled"
fi
/usr/bin/open "$DEST"
echo 'インストールしました。「自動同期を開始」と「ログイン時に起動」を設定してください。'
