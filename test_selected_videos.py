import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import notify
import send_selected_videos as selected


class SharedHistoryTests(unittest.TestCase):
    cid = 'UCC05bq9aihDQQFcw7VpRylA'
    first = 'UN4ayIR7FLs'
    second = 'abcdefghijk'

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'state.json'
        for target, value in (
            ('selected.STATE_FILE', str(self.path)),
            ('selected.load_env_file', None),
            ('selected.fetch_youtube_avatar', 'icon'),
            ('selected.get_webhook_url', 'mock'),
            ('selected.time.sleep', None),
        ):
            # Patch the imported module's names without making real requests.
            target = target.replace('selected.', 'send_selected_videos.')
            mock = patch(target, value) if target.endswith('STATE_FILE') else patch(target, return_value=value)
            mock.start()
            self.addCleanup(mock.stop)

    def metadata(self, request, timeout=30):
        return io.BytesIO(json.dumps({
            'title': 'Official title', 'author_name': 'Bokuwata',
            'author_url': 'https://www.youtube.com/@bokuwata_ch',
        }).encode())

    def run_selected(self, ids, send_error=None, force=False):
        with patch.dict(os.environ, {'SELECTED_VIDEO_IDS': json.dumps(ids), 'FORCE_RESEND': str(force).lower()}), patch('send_selected_videos.urllib.request.urlopen', side_effect=self.metadata), patch('send_selected_videos.send_discord', side_effect=send_error) as send:
            selected.main()
            return send

    def test_manual_then_automatic_and_manual_again_do_not_resend(self):
        self.assertEqual(self.run_selected([self.first]).call_count, 1)
        state = notify.load_json(self.path, {})
        source = {'name': 'Bokuwata', 'channel_id': self.cid, 'webhook': 'youtube'}
        video = {'id': self.first, 'title': 'Title', 'link': 'link'}
        with patch('notify.fetch_youtube_recent', return_value=[video]), patch('notify.send_discord') as send:
            notify.handle_youtube_source(source, state)
            send.assert_not_called()
        self.assertEqual(self.run_selected([self.first]).call_count, 0)

    def test_automatic_history_skips_manual_send_without_network(self):
        notify.save_json(self.path, {'youtube:' + self.cid: [self.first]})
        with patch.dict(os.environ, {'SELECTED_VIDEO_IDS': json.dumps([self.first]), 'FORCE_RESEND': 'false'}), patch('send_selected_videos.urllib.request.urlopen') as network, patch('send_selected_videos.send_discord') as send:
            selected.main()
            network.assert_not_called()
            send.assert_not_called()

    def test_partial_failure_keeps_only_successful_sends(self):
        with self.assertRaises(RuntimeError):
            self.run_selected([self.first, self.second], [None, RuntimeError('failed')])
        state = notify.load_json(self.path, {})
        self.assertTrue(notify.youtube_was_sent(state, self.first))
        self.assertFalse(notify.youtube_was_sent(state, self.second))
        self.assertEqual(self.run_selected([self.first, self.second]).call_count, 1)

    def test_explicit_resend_preserves_unique_history_and_other_sources(self):
        notify.save_json(self.path, {'youtube:' + self.cid: [self.first], 'rss:news': ['article']})
        self.assertEqual(self.run_selected([self.first], force=True).call_count, 1)
        state = notify.load_json(self.path, {})
        self.assertEqual(state['youtube:' + self.cid], [self.first])
        self.assertEqual(state['rss:news'], ['article'])

    def test_legacy_and_current_history_are_merged_without_loss(self):
        state = {'youtube:' + self.cid: [self.first], 'youtube:Bokuwata': self.second}
        notify.record_youtube_sent(state, self.cid, 'new', 'Bokuwata')
        self.assertEqual(state['youtube:' + self.cid], ['new', self.first, self.second])
        self.assertNotIn('youtube:Bokuwata', state)

    def test_automatic_partial_failure_checkpoints_success_before_next_send(self):
        source = {'name': 'Bokuwata', 'channel_id': self.cid, 'webhook': 'youtube'}
        videos = [{'id': vid, 'title': 'Title', 'link': 'link'} for vid in (self.second, self.first)]
        state = {}
        with patch('notify.fetch_youtube_recent', return_value=videos), patch('notify.youtube_video_is_public', return_value=True), patch('notify.get_webhook_url', return_value='mock'), patch('notify.fetch_youtube_avatar', return_value='icon'), patch('notify.send_discord', side_effect=[None, RuntimeError('failed')]):
            with self.assertRaises(RuntimeError):
                notify.handle_youtube_source(source, state, checkpoint=lambda: notify.save_json(self.path, state))
        saved = notify.load_json(self.path, {})
        self.assertTrue(notify.youtube_was_sent(saved, self.first))
        self.assertFalse(notify.youtube_was_sent(saved, self.second))


if __name__ == '__main__':
    unittest.main()
