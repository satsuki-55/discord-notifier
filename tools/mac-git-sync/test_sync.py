import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('commit_sync', Path(__file__).with_name('sync.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def run(repo, *args):
    return subprocess.check_output(['/usr/bin/git', '-C', str(repo), *args], text=True, stderr=subprocess.PIPE).strip()


class SyncTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        remote = root / 'remote.git'
        run(root, 'init', '--bare', str(remote))
        self.local = root / 'local'
        run(root, 'clone', str(remote), str(self.local))
        run(self.local, 'checkout', '-b', 'main')
        self.identity(self.local)
        self.commit(self.local, 'base.txt', 'base')
        run(self.local, 'push', '-u', 'origin', 'main')
        self.other = root / 'other'
        run(root, 'clone', '-b', 'main', str(remote), str(self.other))
        self.identity(self.other)

    def identity(self, repo):
        run(repo, 'config', 'user.name', 'Test')
        run(repo, 'config', 'user.email', 'test@example.com')

    def commit(self, repo, name, content):
        (repo / name).write_text(content)
        run(repo, 'add', name)
        run(repo, 'commit', '-m', 'test')

    def test_permission_error_includes_diagnostic(self):
        from unittest.mock import patch
        result = subprocess.CompletedProcess([], 128, '', "fatal: cannot change directory: Operation not permitted")
        with patch.object(module, 'git', return_value=result):
            with self.assertRaisesRegex(RuntimeError, 'Operation not permitted'):
                module.checked(self.local, 'rev-parse', '--show-toplevel')

    def test_error_redacts_remote_credentials(self):
        from unittest.mock import patch
        result = subprocess.CompletedProcess([], 128, '', 'fatal: https://user:secret@example.com/repo failed')
        with patch.object(module, 'git', return_value=result):
            with self.assertRaises(RuntimeError) as error:
                module.checked(self.local, 'fetch')
            self.assertNotIn('secret', str(error.exception))

    def test_push_committed_work(self):
        self.commit(self.local, 'local.txt', 'new')
        self.assertTrue(module.sync(self.local).startswith('synced:'))
        self.assertEqual(run(self.local, 'rev-parse', 'HEAD'), run(self.other, 'ls-remote', 'origin', 'refs/heads/main').split()[0])

    def test_pull_remote_work(self):
        self.commit(self.other, 'remote.txt', 'new')
        run(self.other, 'push')
        self.assertTrue(module.sync(self.local).startswith('synced:'))
        self.assertEqual((self.local / 'remote.txt').read_text(), 'new')

    def test_preserve_uncommitted_and_untracked_files(self):
        before = run(self.local, 'rev-parse', 'HEAD')
        self.commit(self.other, 'base.txt', 'remote')
        run(self.other, 'push')
        (self.local / 'draft.txt').write_text('draft')
        self.assertIn('uncommitted', module.sync(self.local))
        self.assertEqual(run(self.local, 'rev-parse', 'HEAD'), before)
        self.assertEqual((self.local / 'draft.txt').read_text(), 'draft')

    def test_divergence_merges_both_sides(self):
        self.commit(self.local, 'local.txt', 'local')
        self.commit(self.other, 'remote.txt', 'remote')
        run(self.other, 'push')
        self.assertTrue(module.sync(self.local).startswith('synced:'))
        self.assertEqual((self.local / 'local.txt').read_text(), 'local')
        self.assertEqual((self.local / 'remote.txt').read_text(), 'remote')

    def test_conflict_does_not_change_working_files(self):
        self.commit(self.local, 'base.txt', 'local')
        self.commit(self.other, 'base.txt', 'remote')
        run(self.other, 'push')
        before = run(self.local, 'rev-parse', 'HEAD')
        self.assertIn('conflict', module.sync(self.local))
        self.assertEqual(run(self.local, 'rev-parse', 'HEAD'), before)
        self.assertEqual((self.local / 'base.txt').read_text(), 'local')
        self.assertEqual(run(self.local, 'status', '--porcelain'), '')

    def test_other_branch_and_remote_are_skipped(self):
        self.assertIn('remote changed', module.sync(self.local, expected_remote='different'))
        run(self.local, 'checkout', '-b', 'work')
        self.assertIn('different branch', module.sync(self.local))

class NotificationTests(unittest.TestCase):
    def test_repeat_suppression_and_recovery(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory, patch.object(module, 'display_notification') as notify:
            state = Path(directory)
            errors = {'/repo/a': 'error: git fetch failed: network A'}
            module.notify_new_errors(state, errors)
            notify.assert_called_once_with(['a'])
            module.notify_new_errors(state, {'/repo/a': 'error: git fetch failed: network B'})
            module.notify_new_errors(state, {'/repo/a': 'skipped: uncommitted files'})
            module.notify_new_errors(state, errors)
            self.assertEqual(notify.call_count, 1)
            module.notify_new_errors(state, {'/repo/a': 'synced: abc'})
            module.notify_new_errors(state, errors)
            self.assertEqual(notify.call_count, 2)

    def test_conflict_notification_batches_repositories(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory, patch.object(module, 'display_notification') as notify:
            module.notify_new_errors(Path(directory), {'/repo/a': 'paused: changes conflict; manual merge required', '/repo/b': 'error: git push failed', '/repo/c': 'skipped: different branch'})
            notify.assert_called_once_with(['a', 'b'])

    def test_notification_failure_retries(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory, patch.object(module, 'display_notification', side_effect=OSError):
            with self.assertRaises(OSError):
                module.notify_new_errors(Path(directory), {'/repo/a': 'error: git fetch failed'})
            self.assertFalse((Path(directory) / 'notified-errors.json').exists())

    def test_desktop_payload_does_not_use_shell(self):
        from unittest.mock import patch
        with patch.object(module.subprocess, 'run') as run:
            module.display_notification(['a"b'])
            self.assertEqual(run.call_args.args[0], ['/usr/bin/osascript', '-'])
            self.assertIn('a\\"b', run.call_args.kwargs['input'])
            self.assertNotIn('shell', run.call_args.kwargs)


if __name__ == '__main__':
    unittest.main()
