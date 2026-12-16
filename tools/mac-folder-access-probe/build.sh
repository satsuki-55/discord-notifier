#!/bin/bash
set -euo pipefail
SOURCE_DIR="$(cd "$(dirname "$0")" && pwd)"
APP="$SOURCE_DIR/build/GitHubFolderProbe.app"
CACHE="$SOURCE_DIR/build/module-cache"
mkdir -p "$CACHE"
mkdir -p "$APP/Contents/MacOS"
# /usr/bin/git is an xcrun shim, which cannot run in App Sandbox.
GIT_BINARY="$(/usr/bin/xcrun --find git)"
GIT_CORE="$("$GIT_BINARY" --exec-path)"
for TOOL in git git-remote-http git-remote-https git-credential-osxkeychain; do
  if [ "$TOOL" = git ]; then INPUT="$GIT_BINARY"; else INPUT="$GIT_CORE/$TOOL"; fi
  cp -L "$INPUT" "$APP/Contents/MacOS/$TOOL"
  /usr/bin/codesign --force --sign - --entitlements "$SOURCE_DIR/git-entitlements.plist" "$APP/Contents/MacOS/$TOOL"
done
# Git normally tells its credential helper to store/erase credentials too.
# This probe deliberately forwards GET only and ignores every other operation.
/usr/bin/xcrun clang -Wall -Wextra -Werror "$SOURCE_DIR/credential-helper.c" -o "$APP/Contents/MacOS/git-credential-readonly-keychain"
/usr/bin/codesign --force --sign - --entitlements "$SOURCE_DIR/git-entitlements.plist" "$APP/Contents/MacOS/git-credential-readonly-keychain"
/usr/bin/xcrun swiftc -module-cache-path "$CACHE" -framework AppKit -framework UserNotifications -framework ServiceManagement "$SOURCE_DIR/main.swift" "$SOURCE_DIR/SyncEngine.swift" -o "$APP/Contents/MacOS/GitHubFolderProbe"
/usr/bin/python3 - "$APP" <<'PY'
import pathlib, plistlib, sys
app = pathlib.Path(sys.argv[1])
info = dict(CFBundleIdentifier='local.commit-git-sync.folder-probe', CFBundleName='GitHubFolderProbe', CFBundleDisplayName='GitHub自動同期', CFBundleExecutable='GitHubFolderProbe', CFBundlePackageType='APPL', CFBundleVersion='6', CFBundleShortVersionString='1.0.1', LSUIElement=True, NSHighResolutionCapable=True, NSDocumentsFolderUsageDescription='選択したGitHubフォルダ内のリポジトリを読み取り確認するために使います。')
(app / 'Contents/Info.plist').write_bytes(plistlib.dumps(info))
PY
/usr/bin/codesign --force --sign - --entitlements "$SOURCE_DIR/entitlements.plist" "$APP"
/usr/bin/codesign --verify --strict "$APP"
printf '作成しました: %s\n' "$APP"
