import io
import unittest
import urllib.error
from unittest.mock import patch

import notify


class YouTubeFallbackTests(unittest.TestCase):
    def test_valid_rss_does_not_fetch_page(self):
        xml = b'''<feed xmlns="http://www.w3.org/2005/Atom"
          xmlns:yt="http://www.youtube.com/xml/schemas/2015">
          <entry><yt:videoId>video</yt:videoId><title>Title</title></entry></feed>'''
        with patch("notify.urllib.request.urlopen", return_value=io.BytesIO(xml)), patch(
            "notify.fetch_youtube_recent_from_page"
        ) as page:
            self.assertEqual(notify.fetch_youtube_latest("channel")["id"], "video")
            page.assert_not_called()

    def test_fetch_and_parse_failures_use_page(self):
        failures = [
            urllib.error.HTTPError("url", code, "failure", {}, None)
            for code in (403, 404, 429, 503)
        ] + [urllib.error.URLError("network"), TimeoutError("timeout")]
        for failure in failures:
            with self.subTest(failure=failure), patch(
                "notify.urllib.request.urlopen", side_effect=failure
            ), patch("notify.fetch_youtube_recent_from_page", return_value=[{"id": "fallback"}]):
                self.assertEqual(notify.fetch_youtube_latest("channel")["id"], "fallback")
        for xml in (b"not XML", b'<feed xmlns="http://www.w3.org/2005/Atom"><entry/></feed>'):
            with self.subTest(xml=xml), patch(
                "notify.urllib.request.urlopen", return_value=io.BytesIO(xml)
            ), patch("notify.fetch_youtube_recent_from_page", return_value=[{"id": "fallback"}]):
                self.assertEqual(notify.fetch_youtube_latest("channel")["id"], "fallback")

    def test_both_fail_preserves_state_and_does_not_send(self):
        state = {"youtube:channel": "old-video"}
        with patch("notify.fetch_youtube_recent_from_rss", side_effect=TimeoutError("timeout")), patch(
            "notify.fetch_youtube_recent_from_page", side_effect=RuntimeError("no data")
        ), patch("notify.send_discord") as send:
            with self.assertRaisesRegex(RuntimeError, "official video list also failed"):
                notify.handle_youtube_source(
                    {"name": "Test", "channel_id": "channel", "webhook": "test"}, state
                )
            self.assertEqual(state, {"youtube:channel": "old-video"})
            send.assert_not_called()


class YouTubeHistoryTests(unittest.TestCase):
    def setUp(self):
        check = patch("notify.youtube_video_is_public", return_value=True)
        check.start()
        self.addCleanup(check.stop)

    source = {"name": "Test", "channel_id": "channel", "webhook": "test"}

    def handle(self, state, video_id, failure=None):
        with patch("notify.fetch_youtube_recent", return_value=[{
            "id": video_id, "title": "Title", "link": "mock"
        }]), patch("notify.fetch_youtube_avatar", return_value="https://example.com/icon.jpg"), patch("notify.get_webhook_url", return_value="mock"), patch(
            "notify.send_discord", side_effect=failure
        ) as send:
            notify.handle_youtube_source(self.source, state)
            return send.call_count

    def test_alternating_videos_survive_state_reload(self):
        state = {"youtube:channel": "A"}
        self.assertEqual(self.handle(state, "B"), 1)
        state = notify.json.loads(notify.json.dumps(state))
        self.assertEqual(self.handle(state, "A"), 0)
        self.assertEqual(self.handle(state, "B"), 0)
        self.assertEqual(self.handle(state, "C"), 1)
        self.assertEqual(state["youtube:channel"], ["C", "B", "A"])

    def test_legacy_name_key_migrates_without_resending(self):
        for previous in ("A", ["A", "B"]):
            with self.subTest(previous=previous):
                state = {"youtube:Test": previous}
                self.assertEqual(self.handle(state, "A"), 0)
                self.assertNotIn("youtube:Test", state)
                self.assertIsInstance(state["youtube:channel"], list)

    def test_send_failure_does_not_record_video(self):
        for previous in ("A", ["A"]):
            with self.subTest(previous=previous):
                state = {"youtube:channel": previous}
                with self.assertRaises(RuntimeError):
                    self.handle(state, "B", RuntimeError("send failed"))
                self.assertEqual(state["youtube:channel"], previous)
                self.assertIn("B", state["youtube_pending:channel"])

    def test_history_is_retained_beyond_200(self):
        state = {"youtube:channel": [str(i) for i in range(200)]}
        self.assertEqual(self.handle(state, "new"), 1)
        self.assertEqual(len(state["youtube:channel"]), 201)
        self.assertEqual(state["youtube:channel"][0], "new")
        self.assertIn("199", state["youtube:channel"])
        self.assertEqual(self.handle(state, "199"), 0)


class ChannelIdentityTests(unittest.TestCase):
    def setUp(self):
        check = patch("notify.youtube_video_is_public", return_value=True)
        check.start()
        self.addCleanup(check.stop)

    def test_channel_image_meta_attribute_order_and_entities(self):
        page = b'<meta content="https://yt3.example/icon?a=1&amp;b=2" property="og:image">'
        with patch("notify.urllib.request.urlopen", return_value=io.BytesIO(page)):
            self.assertEqual(notify.fetch_youtube_avatar("channel"), "https://yt3.example/icon?a=1&b=2")

    def test_missing_image_does_not_mark_video_sent(self):
        state = {"youtube:channel": ["old"]}
        source = {"name": "Test", "channel_id": "channel", "webhook": "youtube"}
        with patch("notify.fetch_youtube_recent", return_value=[{"id": "new", "title": "Title", "link": "mock"}]), patch("notify.get_webhook_url", return_value="mock"), patch("notify.fetch_youtube_avatar", side_effect=ValueError("missing image")), patch("notify.send_discord") as send:
            with self.assertRaises(ValueError):
                notify.handle_youtube_source(source, state)
            self.assertEqual(state["youtube:channel"], ["old"])
            self.assertIn("new", state["youtube_pending:channel"])
            send.assert_not_called()

    def test_nine_channels_have_individual_names_and_icons(self):
        with open("config.json", encoding="utf-8") as file:
            sources = [s for s in notify.json.load(file)["sources"] if s["type"] == "youtube"]
        self.assertEqual(len(sources), 9)
        state = {}
        with patch("notify.fetch_youtube_recent", side_effect=lambda cid, limit: [{"id": cid + "-new", "title": "Title", "link": "mock"}]), patch("notify.get_webhook_url", return_value="mock") as webhook, patch("notify.fetch_youtube_avatar", side_effect=lambda cid: "https://example.com/" + cid), patch("notify.send_discord") as send:
            for source in sources:
                self.assertEqual(source["webhook"], "youtube")
                notify.handle_youtube_source(source, state)
                send.assert_called_with("mock", "Title\nmock", username=source["name"], avatar_url="https://example.com/" + source["channel_id"])
            self.assertEqual(send.call_count, 9)
            for source in sources:
                notify.handle_youtube_source(source, state)
            self.assertEqual(send.call_count, 9)

    def test_webhook_payload_and_rss_defaults(self):
        for overrides in ({}, {"username": "QuizKnock", "avatar_url": "https://example.com/icon"}):
            with patch("notify.urllib.request.urlopen", return_value=io.BytesIO(b"")) as request:
                notify.send_discord("https://example.com/webhook", "Video", **overrides)
                payload = notify.json.loads(request.call_args.args[0].data)
                self.assertEqual(payload, dict(content="Video", **overrides))


class RecentVideoTests(unittest.TestCase):
    def setUp(self):
        check = patch("notify.youtube_video_is_public", return_value=True)
        check.start()
        self.addCleanup(check.stop)

    def test_rss_sorts_dates_deduplicates_and_limits_to_five(self):
        entries = ''.join(f'<entry><yt:videoId>{n}</yt:videoId><title>T{n}</title><published>2026-12-08T00:0{n}:00Z</published></entry>' for n in [1, 4, 2, 6, 3, 5, 6])
        xml = ('<feed xmlns="http://www.w3.org/2005/Atom" xmlns:yt="http://www.youtube.com/xml/schemas/2015">' + entries + '</feed>').encode()
        with patch("notify.urllib.request.urlopen", return_value=io.BytesIO(xml)):
            self.assertEqual([v["id"] for v in notify.fetch_youtube_recent_from_rss("channel")], ['6', '5', '4', '3', '2'])

    def test_partial_failure_retries_only_remaining_videos(self):
        videos = [{"id": v, "title": v, "link": v} for v in ['D', 'C', 'B', 'A']]
        state = {"youtube:channel": ['A']}
        source = {"name": "Test", "channel_id": "channel", "webhook": "youtube"}
        with patch("notify.fetch_youtube_recent", return_value=videos), patch("notify.fetch_youtube_avatar", return_value="https://example.com/icon"), patch("notify.get_webhook_url", return_value="mock"), patch("notify.time.sleep"), patch("notify.send_discord", side_effect=[None, RuntimeError('failed')]) as send:
            with self.assertRaises(RuntimeError):
                notify.handle_youtube_source(source, state)
            self.assertEqual([c.args[1] for c in send.call_args_list], ['B\nB', 'C\nC'])
            self.assertEqual(state['youtube:channel'], ['B', 'A'])
            self.assertIn('C', state['youtube_pending:channel'])
        state = notify.json.loads(notify.json.dumps(state))
        with patch("notify.fetch_youtube_recent", return_value=videos), patch("notify.fetch_youtube_avatar", return_value="https://example.com/icon"), patch("notify.get_webhook_url", return_value="mock"), patch("notify.time.sleep"), patch("notify.send_discord") as send:
            notify.handle_youtube_source(source, state)
            self.assertEqual([c.args[1] for c in send.call_args_list], ['C\nC', 'D\nD'])
            self.assertEqual(state['youtube:channel'], ['D', 'C', 'B', 'A'])

    def test_page_fallback_collects_five_unique_videos(self):
        items = [{"richItemRenderer": {"content": {"videoRenderer": {"videoId": str(n), "title": {"simpleText": str(n)}}}}} for n in [6, 5, 5, 4, 3, 2, 1]]
        data = {"contents": {"twoColumnBrowseResultsRenderer": {"tabs": [{"tabRenderer": {"selected": True, "content": {"richGridRenderer": {"contents": items}}}}]}}}
        page = ('var ytInitialData = ' + notify.json.dumps(data) + ';').encode()
        with patch("notify.urllib.request.urlopen", return_value=io.BytesIO(page)):
            self.assertEqual([v['id'] for v in notify.fetch_youtube_recent_from_page('channel')], ['6', '5', '4', '3', '2'])


class PublicVideoTests(unittest.TestCase):
    def check_player(self, player):
        page = ('var ytInitialPlayerResponse = ' + notify.json.dumps(player) + ';').encode()
        with patch('notify.urllib.request.urlopen', return_value=io.BytesIO(page)):
            return notify.youtube_video_is_public('video')

    def test_public_upcoming_offline_and_live(self):
        base = {'videoDetails': {'videoId': 'video'}, 'playabilityStatus': {'status': 'OK'}}
        self.assertTrue(self.check_player(base))
        for details in ({'isUpcoming': True}, {'isPrivate': True}):
            player = dict(base, videoDetails=dict(videoId='video', **details))
            self.assertFalse(self.check_player(player))
        self.assertFalse(self.check_player(dict(base, playabilityStatus={'status': 'LIVE_STREAM_OFFLINE'})))
        for broadcast, expected in [({'startTimestamp': 'future'}, False), ({'isLiveNow': True}, True), ({'endTimestamp': 'past'}, True)]:
            player = dict(base, microformat={'playerMicroformatRenderer': {'liveBroadcastDetails': broadcast}})
            self.assertEqual(self.check_player(player), expected)

    def test_listing_requires_past_publication_and_excludes_restrictions(self):
        past = {'publishedTimeText': {'simpleText': '13 時間前'}}
        self.assertTrue(notify.youtube_listing_is_published(past))
        self.assertTrue(notify.youtube_listing_is_published({'publishedTimeText': {'simpleText': '2 days ago'}}))
        self.assertIsNone(notify.youtube_listing_is_published({'lengthText': {'simpleText': '10:00'}}))
        self.assertFalse(notify.youtube_listing_is_published(dict(past, upcomingEventData={'startTime': 'future'})))
        self.assertFalse(notify.youtube_listing_is_published(dict(past, badges=[{'style': 'BADGE_STYLE_TYPE_MEMBERS_ONLY'}])))
        lockup = {'metadata': {'lockupMetadataViewModel': {'metadata': {'contentMetadataViewModel': {'metadataRows': [{'metadataParts': [{'text': {'content': '1 日前'}}]}]}}}}}
        self.assertTrue(notify.youtube_listing_is_published(lockup))
        lockup['contentImage'] = {'overlays': [{'badgeStyle': 'THUMBNAIL_OVERLAY_BADGE_STYLE_UPCOMING'}]}
        self.assertFalse(notify.youtube_listing_is_published(lockup))

    def test_missing_player_details_falls_back_to_publication_evidence(self):
        player = {'playabilityStatus': {'status': 'LOGIN_REQUIRED'}}
        page = ('var ytInitialPlayerResponse = ' + notify.json.dumps(player) + ';').encode()
        for evidence in (True, False):
            with patch('notify.urllib.request.urlopen', return_value=io.BytesIO(page)), patch('notify.fetch_youtube_recent_from_page', return_value=[{'id': 'video', 'published': evidence}]):
                self.assertEqual(notify.youtube_video_is_public('video', 'channel'), evidence)
        with patch('notify.urllib.request.urlopen', return_value=io.BytesIO(page)), patch('notify.fetch_youtube_recent_from_page', return_value=[{'id': 'video', 'published': None}]):
            with self.assertRaises(ValueError):
                notify.youtube_video_is_public('video', 'channel')

    def test_listing_failure_keeps_video_pending(self):
        source = {'name': 'Test', 'channel_id': 'channel', 'webhook': 'youtube'}
        video = {'id': 'video', 'title': 'Normal video', 'link': 'link'}
        state = {'youtube:channel': ['old']}
        with patch('notify.fetch_youtube_recent', return_value=[video]), patch('notify.get_webhook_url', return_value='mock'), patch('notify.youtube_video_is_public', side_effect=RuntimeError('list temporarily missing')), patch('notify.send_discord') as send:
            notify.handle_youtube_source(source, state)
            send.assert_not_called()
            self.assertIn('video', state['youtube_pending:channel'])
            self.assertEqual(state['youtube:channel'], ['old'])

    def test_missing_status_does_not_assume_public(self):
        with patch('notify.urllib.request.urlopen', return_value=io.BytesIO(b'<html/>')):
            with self.assertRaises(ValueError):
                notify.youtube_video_is_public('video')

    def test_deferred_video_not_sent_until_public_even_outside_window(self):
        source = {'name': 'Test', 'channel_id': 'channel', 'webhook': 'youtube'}
        video = {'id': 'video', 'title': 'Premiere', 'link': 'link'}
        state = {'youtube:channel': ['old']}
        with patch('notify.fetch_youtube_recent', return_value=[video]), patch('notify.get_webhook_url', return_value='mock'), patch('notify.youtube_video_is_public', return_value=False), patch('notify.send_discord') as send:
            notify.handle_youtube_source(source, state)
            send.assert_not_called()
            self.assertEqual(state['youtube:channel'], ['old'])
            self.assertIn('video', state['youtube_pending:channel'])
        state = notify.json.loads(notify.json.dumps(state))
        with patch('notify.fetch_youtube_recent', return_value=[]), patch('notify.get_webhook_url', return_value='mock'), patch('notify.youtube_video_is_public', return_value=True), patch('notify.fetch_youtube_avatar', return_value='icon'), patch('notify.time.sleep'), patch('notify.send_discord') as send:
            notify.handle_youtube_source(source, state)
            self.assertEqual(send.call_count, 1)
            self.assertEqual(state['youtube:channel'], ['video', 'old'])
            self.assertNotIn('youtube_pending:channel', state)


class ManualYouTubeTests(unittest.TestCase):
    def test_oembed_rejects_wrong_author_and_missing_title(self):
        for metadata in (
            {'author_url': 'https://www.youtube.com/@someone_else', 'title': 'Title'},
            {'author_url': 'https://www.youtube.com/@bokuwata_ch'},
        ):
            with self.subTest(metadata=metadata), patch('notify.urllib.request.urlopen', return_value=io.BytesIO(notify.json.dumps(metadata).encode())):
                with self.assertRaises(ValueError):
                    notify.verify_manual_youtube_video('UN4ayIR7FLs', 'UCC05bq9aihDQQFcw7VpRylA')

    def test_manual_request_uses_official_metadata_and_is_sent_only_once(self):
        cid = 'UCC05bq9aihDQQFcw7VpRylA'
        vid = 'UN4ayIR7FLs'
        source = {'name': 'Bokuwata', 'channel_id': cid, 'webhook': 'youtube'}
        state = {'youtube:' + cid: ['old'], 'youtube_pending:' + cid: {
            vid: {'id': vid, 'title': 'Unverified title', 'link': 'unverified', 'manual_request': True},
        }}
        metadata = {'author_url': 'https://www.youtube.com/@bokuwata_ch', 'title': 'Official title'}
        with patch('notify.fetch_youtube_recent', return_value=[]), patch('notify.get_webhook_url', return_value='mock'), patch('notify.urllib.request.urlopen', return_value=io.BytesIO(notify.json.dumps(metadata).encode())), patch('notify.youtube_video_is_public') as playback, patch('notify.fetch_youtube_avatar', return_value='icon'), patch('notify.time.sleep'), patch('notify.send_discord') as send:
            notify.handle_youtube_source(source, state)
            send.assert_called_once_with('mock', 'Official title\nhttps://youtu.be/' + vid, username='Bokuwata', avatar_url='icon')
            playback.assert_not_called()
            self.assertIn(vid, state['youtube:' + cid])
            self.assertNotIn('youtube_pending:' + cid, state)
            notify.handle_youtube_source(source, state)
            self.assertEqual(send.call_count, 1)

    def test_manual_validation_failure_keeps_request_pending(self):
        source = {'name': 'Test', 'channel_id': 'channel', 'webhook': 'youtube'}
        state = {'youtube:channel': ['old'], 'youtube_pending:channel': {
            'video': {'id': 'video', 'title': 'Title', 'link': 'link', 'manual_request': True},
        }}
        with patch('notify.fetch_youtube_recent', return_value=[]), patch('notify.get_webhook_url', return_value='mock'), patch('notify.verify_manual_youtube_video', side_effect=ValueError('wrong channel')), patch('notify.send_discord') as send:
            notify.handle_youtube_source(source, state)
            send.assert_not_called()
            self.assertEqual(state['youtube:channel'], ['old'])
            self.assertIn('video', state['youtube_pending:channel'])


if __name__ == "__main__":
    unittest.main()
