import io
import json
import unittest
from unittest.mock import patch

import notify


VIDEO = "07UO-Rj0938"


def channel_page(tab, *cards):
    renderer = {
        "selected": True,
        "endpoint": {"commandMetadata": {"webCommandMetadata": {"url": f"/@channel/{tab}"}}},
        "content": {"richGridRenderer": {"contents": [
            {"richItemRenderer": {"content": card}} for card in cards
        ]}},
    }
    data = {"contents": {"twoColumnBrowseResultsRenderer": {"tabs": [{"tabRenderer": renderer}]}}}
    return io.BytesIO(f"<script>var ytInitialData = {json.dumps(data)};</script>".encode())


def short_card(video_id=VIDEO, count="1,234 views", **fields):
    return {"shortsLockupViewModel": {
        "onTap": {"innertubeCommand": {"reelWatchEndpoint": {"videoId": video_id}}},
        "overlayMetadata": {"primaryText": {"content": "Short"}, "secondaryText": {"content": count}},
        **fields,
    }}


def watch_page(status):
    data = {"videoDetails": {"videoId": VIDEO}, "playabilityStatus": {"status": status}}
    return io.BytesIO(f"<script>var ytInitialPlayerResponse = {json.dumps(data)};</script>".encode())


class ShortsPublicationTests(unittest.TestCase):
    def check(self, short, watch_status="LOGIN_REQUIRED", selected="shorts"):
        def response(request, **kwargs):
            if "/watch?" in request.full_url:
                return watch_page(watch_status)
            if request.full_url.endswith("/videos"):
                return channel_page("videos")
            if request.full_url.endswith("/shorts"):
                return channel_page(selected, short)
            self.fail(f"Unexpected request: {request.full_url}")

        with patch.object(notify.urllib.request, "urlopen", side_effect=response) as get:
            result = notify.youtube_video_is_public(VIDEO, "UC_example")
        return result, get.call_count

    def test_playable_watch_page_does_not_fetch_tabs(self):
        self.assertEqual(self.check(short_card(), "OK"), (True, 1))

    def test_explicit_watch_unavailable_is_not_overridden(self):
        self.assertEqual(self.check(short_card(), "UNPLAYABLE"), (False, 1))

    def test_short_confirmed_when_watch_page_could_not_verify(self):
        self.assertEqual(self.check(short_card()), (True, 3))
        self.assertEqual(self.check(short_card(count="1.2万回視聴")), (True, 3))
        modern = short_card(overlayMetadata={"secondRow": {"metadataParts": [{"text": {"content": "9.5万回視聴"}}]}})
        self.assertEqual(self.check(modern), (True, 3))

    def test_scheduled_or_member_short_is_not_public(self):
        self.assertEqual(self.check(short_card(upcomingEventData={"startTime": "123"})), (False, 3))
        self.assertEqual(self.check(short_card(badges=[{"style": "BADGE_STYLE_TYPE_MEMBERS_ONLY"}])), (False, 3))

    def test_no_views_other_video_or_redirect_keeps_pending(self):
        for card, tab in [
            (short_card(count="No views"), "shorts"),
            (short_card(count="0 views"), "shorts"),
            (short_card(count="500 waiting"), "shorts"),
            (short_card(video_id="abcDEFGHI12"), "shorts"),
            (short_card(), "featured"),
        ]:
            with self.subTest(card=card, tab=tab), self.assertRaises(ValueError):
                self.check(card, selected=tab)


if __name__ == "__main__":
    unittest.main()
