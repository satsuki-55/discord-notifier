#!/bin/bash
set -euo pipefail
SOURCE_DIR="$(cd "$(dirname "$0")" && pwd)"
APP_DIR="$HOME/Library/Application Support/CommitGitSync"
LOG_DIR="$HOME/Library/Logs/CommitGitSync"
PLIST="$HOME/Library/LaunchAgents/local.commit-git-sync.plist"
mkdir -p "$APP_DIR" "$LOG_DIR" "$HOME/Library/LaunchAgents"
# Generate an explicit list, not recursive auto-discovery of future repositories.
/usr/bin/python3 - "$SOURCE_DIR" "$APP_DIR" "$LOG_DIR" "$PLIST" <<'PY'
import json, pathlib, plistlib, shutil, subprocess, sys
source, app, logs, plist = map(pathlib.Path, sys.argv[1:])
root = source.parents[2]
names = ['discord-newsbot', 'discord-notifier', 'personal-schedule-app', 'schedule-app-handoff-2026-11-03', 'turn-boss-prototype']
entries = []
for name in names:
    repo = root / name
    if not repo.is_dir():
        continue
    remote = subprocess.check_output(['/usr/bin/git', '-C', str(repo), 'remote', 'get-url', 'origin'], text=True).strip()
    if remote != f'https://github.com/satsuki-55/{name}.git':
        raise SystemExit(f'Unexpected remote: {name}; no service installed')
    entries.append(dict(path=str(repo), branch='main', remote=remote))
shutil.copy2(source / 'sync.py', app / 'sync.py')
(app / 'config.json').write_text(json.dumps({'repositories': entries}, indent=2) + '\n')
data = dict(Label='local.commit-git-sync', ProgramArguments=['/usr/bin/python3', str(app / 'sync.py'), '--config', str(app / 'config.json'), '--state-dir', str(app)], StartInterval=30, RunAtLoad=True, ProcessType='Background', StandardOutPath=str(logs / 'sync.log'), StandardErrorPath=str(logs / 'error.log'), EnvironmentVariables={'PATH': '/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:/usr/local/bin'})
plist.write_bytes(plistlib.dumps(data))
PY
launchctl bootout "gui/$(id -u)" "$PLIST" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
launchctl kickstart "gui/$(id -u)/local.commit-git-sync"
echo '登録しました。30秒ごとにcommit済みの変更を同期します。'
echo "状態: $APP_DIR/status.json"
echo "エラーログ: $LOG_DIR/error.log"
