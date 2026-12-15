#!/bin/bash
set -euo pipefail
PLIST="$HOME/Library/LaunchAgents/local.commit-git-sync.plist"
launchctl bootout "gui/$(id -u)" "$PLIST" 2>/dev/null || true
rm -f "$PLIST"
echo '自動同期を停止しました。リポジトリ・設定・ログは残しています。'
