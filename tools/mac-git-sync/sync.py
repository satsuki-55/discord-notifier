#!/usr/bin/python3
"""Synchronize committed work only. Never stages, stashes, resets or force-pushes."""
import argparse
import fcntl
import json
import os
import re
from pathlib import Path
import subprocess
import time

ENV = dict(os.environ, GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='never', PATH='/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:/usr/local/bin')


def git(repo, *args):
    return subprocess.run(['/usr/bin/git', '-C', str(repo), *args], env=ENV,
                          text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)


def checked(repo, *args):
    result = git(repo, *args)
    if result.returncode:
        detail = result.stderr.strip()[-1200:]
        # Preserve diagnostics but never include credential-bearing remote URLs.
        detail = re.sub(r'https?://[^\s]+', '[remote URL]', detail)
        raise RuntimeError('git ' + args[0] + ' failed: ' + detail)
    return result.stdout.strip()


def sync(repo, branch='main', expected_remote=None):
    repo = Path(repo)
    if checked(repo, 'rev-parse', '--show-toplevel') != str(repo.resolve()):
        return 'skipped: repository root mismatch'
    if checked(repo, 'branch', '--show-current') != branch:
        return 'skipped: different branch'
    for marker in ('MERGE_HEAD', 'CHERRY_PICK_HEAD', 'REVERT_HEAD', 'rebase-merge', 'rebase-apply', 'BISECT_LOG'):
        if Path(checked(repo, 'rev-parse', '--path-format=absolute', '--git-path', marker)).exists():
            return 'paused: Git operation in progress'
    if checked(repo, 'status', '--porcelain', '--untracked-files=normal'):
        return 'skipped: uncommitted files'
    remote = checked(repo, 'remote', 'get-url', 'origin')
    if expected_remote and remote != expected_remote:
        return 'paused: remote changed'
    if checked(repo, 'rev-parse', '--abbrev-ref', '--symbolic-full-name', '@{upstream}') != 'origin/' + branch:
        return 'paused: upstream mismatch'
    checked(repo, 'fetch', '--quiet', 'origin')
    # Recheck after network I/O, during which the user may have started editing.
    if checked(repo, 'branch', '--show-current') != branch or checked(repo, 'status', '--porcelain', '--untracked-files=normal'):
        return 'skipped: editing started'
    upstream = 'refs/remotes/origin/' + branch
    local = checked(repo, 'rev-parse', 'HEAD')
    remote_sha = checked(repo, 'rev-parse', upstream)
    if local != remote_sha:
        if git(repo, 'merge-base', '--is-ancestor', local, remote_sha).returncode == 0:
            checked(repo, 'merge', '--ff-only', upstream)
        elif git(repo, 'merge-base', '--is-ancestor', remote_sha, local).returncode != 0:
            # Preview on Git's object database without touching working files.
            preview = git(repo, 'merge-tree', '--write-tree', local, remote_sha)
            if preview.returncode:
                return 'paused: changes conflict; manual merge required'
            checked(repo, '-c', 'core.editor=true', 'merge', '--no-edit', upstream)
        if checked(repo, 'status', '--porcelain', '--untracked-files=normal'):
            return 'paused: files changed during merge'
        # Explicit refspec: pushes only this repository's approved branch.
        checked(repo, 'push', '--quiet', 'origin', f'HEAD:refs/heads/{branch}')
    head = checked(repo, 'rev-parse', 'HEAD')
    remote_result = checked(repo, 'ls-remote', '--exit-code', 'origin', 'refs/heads/' + branch)
    if remote_result.split()[0] != head:
        return 'pending: remote advanced; retry next cycle'
    return 'synced: ' + head[:12]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', required=True)
    parser.add_argument('--state-dir', required=True)
    args = parser.parse_args()
    state_dir = Path(args.state_dir)
    state_dir.mkdir(parents=True, exist_ok=True)
    with (state_dir / 'sync.lock').open('w') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        config = json.loads(Path(args.config).read_text())
        results = {}
        for entry in config['repositories']:
            path = entry['path']
            try:
                results[path] = sync(path, entry['branch'], entry['remote'])
            except subprocess.TimeoutExpired:
                results[path] = 'error: Git command timed out; retry next cycle'
            except Exception as error:
                results[path] = 'error: ' + str(error)
        status = {'updated_at': time.strftime('%Y-%m-%d %H:%M:%S %z'), 'repositories': results}
        target = state_dir / 'status.json'
        previous = json.loads(target.read_text()).get('repositories') if target.exists() else None
        temp = state_dir / 'status.tmp'
        temp.write_text(json.dumps(status, ensure_ascii=False, indent=2) + '\n')
        temp.replace(target)
        if previous != results:
            print(json.dumps(status, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
