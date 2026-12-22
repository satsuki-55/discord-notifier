import json
from datetime import datetime, timezone
import os
import html
from html.parser import HTMLParser
import re
import urllib.request
import urllib.error
import urllib.parse
import xml.etree.ElementTree as ET
import time



CONFIG_FILE = "config.json"
STATE_FILE = "state.json"

ENV_FILE = ".env"

REQUEST_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
    "Accept": "application/atom+xml, application/rss+xml, application/xml;q=0.9, text/xml;q=0.8, */*;q=0.7",
    "Accept-Language": "ja,en-US;q=0.9,en;q=0.8",
}


def load_env_file(path=ENV_FILE):
    if not os.path.exists(path):
        return

    with open(path, "r", encoding="utf-8") as file:
        for line in file:
            line = line.strip()

            if not line or line.startswith("#") or "=" not in line:
                continue

            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")

            os.environ.setdefault(key, value)


def load_json(path, default):
    if not os.path.exists(path):
        return default

    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=4)


def fetch_youtube_latest(channel_id):
    videos = fetch_youtube_recent(channel_id, limit=1)
    return videos[0] if videos else None


def fetch_youtube_recent(channel_id, limit=5):
    try:
        return fetch_youtube_recent_from_rss(channel_id, limit)
    except (urllib.error.URLError, TimeoutError, OSError, ET.ParseError, ValueError) as error:
        if isinstance(error, urllib.error.HTTPError):
            reason = f"HTTP {error.code} {error.reason}"
        else:
            reason = f"{type(error).__name__}: {error}"
        print(f"[YouTube:{channel_id}] RSS failed ({reason}); trying official video list.")
        try:
            latest = fetch_youtube_recent_from_page(channel_id, limit)
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, RuntimeError) as page_error:
            raise RuntimeError(
                f"YouTube RSS failed ({reason}); official video list also failed: {page_error}"
            ) from page_error
        print(f"[YouTube:{channel_id}] Official video list fetch succeeded.")
        return latest


def fetch_youtube_latest_from_rss(channel_id):
    videos = fetch_youtube_recent_from_rss(channel_id, limit=1)
    return videos[0] if videos else None


def fetch_youtube_recent_from_rss(channel_id, limit=5):
    rss_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"

    request = urllib.request.Request(
        rss_url,
        headers=REQUEST_HEADERS,
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        xml_data = response.read()

    root = ET.fromstring(xml_data)

    ns = {
        "atom": "http://www.w3.org/2005/Atom",
        "yt": "http://www.youtube.com/xml/schemas/2015",
    }

    entries = root.findall("atom:entry", ns)
    # Atom entry order is not assumed to be chronological.
    def published(entry):
        value = entry.findtext("atom:published", namespaces=ns)
        if not value:
            return datetime.min.replace(tzinfo=timezone.utc)
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)

    videos = []
    seen = set()
    for entry in sorted(entries, key=published, reverse=True):
        video_id = entry.findtext("yt:videoId", namespaces=ns)
        title = entry.findtext("atom:title", namespaces=ns)
        if not video_id or not title:
            raise ValueError("YouTube RSS entry is missing video ID or title")
        if video_id in seen:
            continue
        seen.add(video_id)
        videos.append({"id": video_id, "title": title, "link": f"https://youtu.be/{video_id}"})
        if len(videos) >= limit:
            break
    return videos


def fetch_youtube_latest_from_page(channel_id):
    videos = fetch_youtube_recent_from_page(channel_id, limit=1)
    return videos[0] if videos else None


def fetch_youtube_recent_from_page(channel_id, limit=5, include_publication=False, tab="videos"):
    url = f"https://www.youtube.com/channel/{channel_id}/{tab}"
    request = urllib.request.Request(url, headers=REQUEST_HEADERS)
    with urllib.request.urlopen(request, timeout=30) as response:
        page = response.read().decode("utf-8")
    match = re.search(r"(?:var\s+)?ytInitialData\s*=\s*", page)
    if match is None:
        raise RuntimeError("YouTube video list data not found")
    data, _ = json.JSONDecoder().raw_decode(page[match.end():])
    tabs = data.get("contents", {}).get("twoColumnBrowseResultsRenderer", {}).get("tabs", [])
    videos = []
    seen = set()
    for tab_item in tabs:
        renderer = tab_item.get("tabRenderer", {})
        if not renderer.get("selected"):
            continue
        if tab == "shorts":
            tab_url = renderer.get("endpoint", {}).get("commandMetadata", {}).get("webCommandMetadata", {}).get("url", "")
            if tab_url and urllib.parse.urlparse(tab_url).path.rstrip("/").split("/")[-1] != "shorts":
                continue
        items = renderer.get("content", {}).get("richGridRenderer", {}).get("contents", [])
        for item in items:
            content = item.get("richItemRenderer", {}).get("content", {})
            if tab == "shorts":
                short = content.get("shortsLockupViewModel", {})
                reel = content.get("reelItemRenderer", {})
                if short:
                    endpoint = short.get("onTap", {}).get("innertubeCommand", {}).get("reelWatchEndpoint", {})
                    video_id = endpoint.get("videoId")
                    title = short.get("overlayMetadata", {}).get("primaryText", {}).get("content")
                    renderer_data = short
                elif reel:
                    video_id = reel.get("videoId")
                    title = youtube_label(reel.get("headline", {}))
                    renderer_data = reel
                else:
                    continue
                if isinstance(video_id, str) and re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id) and video_id not in seen:
                    seen.add(video_id)
                    entry = {"id": video_id, "title": title, "link": f"https://youtu.be/{video_id}"}
                    if include_publication:
                        entry["published"] = youtube_shorts_listing_is_published(renderer_data)
                    videos.append(entry)
                    if len(videos) >= limit:
                        return videos
                continue
            video = content.get("videoRenderer", {})
            video_id = video.get("videoId")
            title_data = video.get("title", {})
            title = title_data.get("simpleText") or "".join(
                run.get("text", "") for run in title_data.get("runs", [])
            )
            lockup = content.get("lockupViewModel", {})
            if lockup.get("contentType") == "LOCKUP_CONTENT_TYPE_VIDEO":
                video_id = lockup.get("contentId")
                title = lockup.get("metadata", {}).get("lockupMetadataViewModel", {}).get("title", {}).get("content")
            if video_id and title and video_id not in seen:
                seen.add(video_id)
                entry = {"id": video_id, "title": title, "link": f"https://youtu.be/{video_id}"}
                if include_publication:
                    entry["published"] = youtube_listing_is_published(lockup or video)
                videos.append(entry)
                if len(videos) >= limit:
                    return videos
    if videos:
        return videos
    raise RuntimeError("YouTube video list contains no readable videos")


def youtube_listing_is_published(video):
    """Use explicit past-publication text, never duration or RSS time alone."""
    if video.get("upcomingEventData"):
        return False
    metadata = video.get("metadata", {}).get("lockupMetadataViewModel", {}).get("metadata", {})
    evidence = json.dumps({
        "badges": video.get("badges", []),
        "overlays": video.get("thumbnailOverlays", []),
        "image": video.get("contentImage", {}),
        "metadata": metadata,
    }, ensure_ascii=False)
    if re.search(r"UPCOMING|MEMBERS_ONLY|SPONSOR|メンバー限定|Members only", evidence, re.I):
        return False
    published = video.get("publishedTimeText", {})
    text = published.get("simpleText") or "".join(x.get("text", "") for x in published.get("runs", []))
    # Lockup metadata stores the date alongside the view count (not in title).
    text += " " + json.dumps(metadata, ensure_ascii=False)
    if re.search(r"\d[\d,]*\s*(?:秒|分|時間|日|週間|週|か月|ヶ月|年)前|\d[\d,]*\s+(?:second|minute|hour|day|week|month|year)s?\s+ago", text, re.I):
        return True
    return None


def youtube_label(value):
    return value.get("simpleText") or "".join(run.get("text", "") for run in value.get("runs", []))


def youtube_shorts_listing_is_published(short):
    # Shorts cards usually carry a view count instead of a publication age.
    # A positive view count on the exact card is evidence; a bare ID is not.
    badges = json.dumps({
        "badges": short.get("badges", []),
        "overlays": short.get("thumbnailOverlays", []),
        "thumbnail": short.get("thumbnailViewModel", {}),
    }, ensure_ascii=False)
    if short.get("isUpcoming") or short.get("isPrivate") or short.get("upcomingEventData") or re.search(
        r"UPCOMING|MEMBERS.?ONLY|SPONSOR|PRIVATE|メンバー限定|公開予定|プレミア公開待機中|非公開", badges, re.I
    ):
        return False
    if youtube_listing_is_published(short) is True:
        return True
    overlay = short.get("overlayMetadata", {})
    second_row = overlay.get("secondRow", {}).get("metadataParts", [])
    counts = [overlay.get("secondaryText", {}).get("content", ""), youtube_label(short.get("viewCountText", {}))]
    counts.extend(part.get("text", {}).get("content", "") for part in second_row)
    for count_text in counts:
        count = re.fullmatch(r"\s*([0-9][0-9,.]*)\s*(?:[KMB万億]|million|billion)?\s*(?:views?|回視聴|回の視聴)\s*", count_text, re.I)
        if count and any(digit in "123456789" for digit in count.group(1)):
            return True
    return None


def youtube_publication_from_listing(channel_id, video_id):
    if channel_id:
        for tab in ("videos", "shorts"):
            try:
                videos = fetch_youtube_recent_from_page(channel_id, limit=30, include_publication=True, tab=tab)
            except (urllib.error.URLError, OSError, ValueError, RuntimeError) as error:
                print(f"YouTube channel {tab} listing unavailable for {video_id}: {type(error).__name__}")
                continue
            for video in videos:
                if video["id"] == video_id and video.get("published") is not None:
                    print(f"Publication determined from channel {tab} listing: {video_id} published={video['published']}")
                    return video["published"]
    raise ValueError("YouTube publication could not be confirmed from watch page or channel listings")


def verify_manual_youtube_video(video_id, channel_id):
    """Validate an explicitly requested older video using official oEmbed metadata.

    This validates identity, not playback status; automatic discoveries must still
    use youtube_video_is_public. Only manually queued entries opt into this path.
    """
    author_urls = {f"https://www.youtube.com/channel/{channel_id}"}
    handles = {
        "UCC05bq9aihDQQFcw7VpRylA": "bokuwata_ch",
        "UCJcyQ-N0sbvwjYpDNXP9tsw": "nonstyle4271",
        "UCfhfIBo7PhDzpK_Yuyk2OXg": "yoshimotokogyo",
    }
    if channel_id in handles:
        author_urls.add(f"https://www.youtube.com/@{handles[channel_id]}")
    url = "https://www.youtube.com/oembed?" + urllib.parse.urlencode({
        "format": "json", "url": f"https://www.youtube.com/watch?v={video_id}",
    })
    request = urllib.request.Request(url, headers=REQUEST_HEADERS)
    with urllib.request.urlopen(request, timeout=30) as response:
        metadata = json.load(response)
    if metadata.get("author_url", "").rstrip("/") not in author_urls:
        raise ValueError("Manually requested video belongs to a different channel")
    if not metadata.get("title"):
        raise ValueError("Manually requested video has no title")
    return metadata["title"]


def youtube_video_is_public(video_id, channel_id=None):
    """Require a playable public watch page; feed publication alone is insufficient."""
    url = "https://www.youtube.com/watch?" + urllib.parse.urlencode({"v": video_id})
    request = urllib.request.Request(url, headers=REQUEST_HEADERS)
    with urllib.request.urlopen(request, timeout=30) as response:
        page = response.read().decode("utf-8")
    match = re.search(r"(?:var\s+)?ytInitialPlayerResponse\s*=\s*", page)
    if not match:
        return youtube_publication_from_listing(channel_id, video_id)
    player, _ = json.JSONDecoder().raw_decode(page[match.end():])
    details = player.get("videoDetails", {})
    if not details.get("videoId"):
        # Bot/login responses can omit details for already published videos.
        return youtube_publication_from_listing(channel_id, video_id)
    if details.get("videoId") != video_id:
        raise ValueError("YouTube playback video ID mismatch")
    if details.get("isUpcoming") or details.get("isPrivate"):
        return False
    status = player.get("playabilityStatus", {})
    if status.get("status") != "OK":
        if status.get("status") == "LOGIN_REQUIRED":
            return youtube_publication_from_listing(channel_id, video_id)
        return False
    broadcast = player.get("microformat", {}).get("playerMicroformatRenderer", {}).get("liveBroadcastDetails", {})
    if broadcast and not broadcast.get("isLiveNow") and not broadcast.get("endTimestamp"):
        return False
    return True


class ChannelImageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.avatar_url = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "meta" and attrs.get("property") == "og:image":
            self.avatar_url = attrs.get("content")


def fetch_youtube_avatar(channel_id):
    request = urllib.request.Request(
        f"https://www.youtube.com/channel/{channel_id}", headers=REQUEST_HEADERS
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        page = response.read().decode("utf-8")
    parser = ChannelImageParser()
    parser.feed(page)
    avatar_url = parser.avatar_url
    if not avatar_url or urllib.parse.urlparse(avatar_url).scheme != "https":
        raise ValueError("YouTube channel icon not found")
    return avatar_url


def strip_html(text):
    if not text:
        return ""

    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    return " ".join(text.split())


def find_text(element, paths, namespaces):
    for path in paths:
        found = element.find(path, namespaces)
        if found is not None and found.text:
            return strip_html(found.text)
    return ""


def fetch_rss_entries(feed_url, limit=10):
    request = urllib.request.Request(
        feed_url,
        headers=REQUEST_HEADERS,
    )

    try:
        with urllib.request.urlopen(request) as response:
            xml_data = response.read()
    except urllib.error.HTTPError as error:
        if error.code in (301, 302, 303, 307, 308):
            redirected_url = error.headers.get("Location")
            if not redirected_url:
                raise

            redirected_url = urllib.parse.urljoin(feed_url, redirected_url)

            redirected_request = urllib.request.Request(
                redirected_url,
                headers=REQUEST_HEADERS,
            )

            with urllib.request.urlopen(redirected_request) as response:
                xml_data = response.read()
        else:
            raise

    root = ET.fromstring(xml_data)

    namespaces = {
        "atom": "http://www.w3.org/2005/Atom",
        "content": "http://purl.org/rss/1.0/modules/content/",
        "dc": "http://purl.org/dc/elements/1.1/",
    }

    entries = root.findall(".//item")
    is_atom = False

    if not entries:
        entries = root.findall("atom:entry", namespaces)
        is_atom = True

    articles = []

    for entry in entries[:limit]:
        if is_atom:
            title = find_text(entry, ["atom:title"], namespaces)
            summary = find_text(entry, ["atom:summary", "atom:content"], namespaces)
            article_id = find_text(entry, ["atom:id"], namespaces)

            link_element = entry.find("atom:link", namespaces)
            link = ""
            if link_element is not None:
                link = link_element.attrib.get("href", "")
        else:
            title = find_text(entry, ["title"], namespaces)
            summary = find_text(entry, ["description", "content:encoded"], namespaces)
            article_id = find_text(entry, ["guid"], namespaces)
            link = find_text(entry, ["link"], namespaces)

        if not article_id:
            article_id = link or title

        if not article_id:
            continue

        articles.append({
            "id": article_id,
            "title": title,
            "summary": summary,
            "link": link,
        })

    return articles


def send_discord(webhook_url, content, *, username=None, avatar_url=None):
    payload = {"content": content}
    if username:
        payload["username"] = username[:80]
    if avatar_url:
        payload["avatar_url"] = avatar_url
    data = json.dumps(payload).encode("utf-8")

    request = urllib.request.Request(
        webhook_url,
        data=data,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "DiscordNotifier/1.0",
        },
        method="POST",
    )

    with urllib.request.urlopen(request) as response:
        response.read()


def get_webhook_url(webhook_name):
    env_name = f"DISCORD_WEBHOOK_{webhook_name.upper()}"
    return os.environ.get(env_name)


def youtube_sent_ids(state, channel_id, name=None):
    """Merge current and legacy history without dropping any recorded IDs."""
    ids = []
    for key in (f"youtube:{channel_id}", f"youtube:{name}" if name else None):
        previous = state.get(key, []) if key else []
        ids.extend([previous] if isinstance(previous, str) else previous)
    return list(dict.fromkeys(ids))


def youtube_was_sent(state, video_id):
    """Video IDs are global, so manual and automatic sends share history."""
    return any(video_id in ([ids] if isinstance(ids, str) else ids)
               for key, ids in state.items() if key.startswith("youtube:"))


def record_youtube_sent(state, channel_id, video_id, name=None):
    ids = youtube_sent_ids(state, channel_id, name)
    state[f"youtube:{channel_id}"] = [video_id] + [vid for vid in ids if vid != video_id]
    if name and name != channel_id:
        state.pop(f"youtube:{name}", None)
    pending_key = f"youtube_pending:{channel_id}"
    pending = state.get(pending_key, {})
    pending.pop(video_id, None)
    if not pending:
        state.pop(pending_key, None)


def handle_youtube_source(source, state, checkpoint=None):
    name = source["name"]
    channel_id = source["channel_id"]
    webhook_name = source["webhook"]
    start_time = time.perf_counter()

    videos = fetch_youtube_recent(channel_id, limit=5)

    pending_key = f"youtube_pending:{channel_id}"
    pending = dict(state.get(pending_key, {}))
    # Keep deferred videos even after they leave the recent-five window.
    videos = videos + [v for vid, v in pending.items() if vid not in {x["id"] for x in videos}]
    if not videos:
        print(f"[{name}] No videos found.")
        print(f"[{name}] Took {time.perf_counter() - start_time:.2f}s")
        return

    state_key = f"youtube:{channel_id}"
    old_state_key = f"youtube:{name}"
    sent_ids = youtube_sent_ids(state, channel_id, name)

    # Retrieval returns newest first; send unseen entries oldest first.
    new_videos = []
    seen = set(sent_ids)
    for video in reversed(videos):
        if video["id"] not in seen and not youtube_was_sent(state, video["id"]):
            new_videos.append(video)
            seen.add(video["id"])
        elif youtube_was_sent(state, video["id"]):
            pending.pop(video["id"], None)
    if pending:
        state[pending_key] = pending
    else:
        state.pop(pending_key, None)
    if not new_videos:
        state[state_key] = sent_ids
        state.pop(old_state_key, None)
        print(f"[{name}] No new video.")
        print(f"[{name}] Took {time.perf_counter() - start_time:.2f}s")
        return

    webhook_url = get_webhook_url(webhook_name)

    if webhook_url is None:
        raise RuntimeError(
            f"Webhook secret not found: DISCORD_WEBHOOK_{webhook_name.upper()}"
        )

    avatar_url = None
    for latest in new_videos:
        pending[latest["id"]] = latest
        state[pending_key] = pending
        try:
            if latest.get("manual_request") is True:
                latest["title"] = verify_manual_youtube_video(latest["id"], channel_id)
                latest["link"] = f"https://youtu.be/{latest['id']}"
                is_public = True
            else:
                is_public = youtube_video_is_public(latest["id"], channel_id)
        except (urllib.error.URLError, OSError, ValueError, RuntimeError) as error:
            print(f"[{name}] Playback check failed ({type(error).__name__}: {error}); retry later: {latest['id']}")
            continue
        if not is_public:
            print(f"[{name}] Not publicly playable yet; deferred: {latest['id']}")
            continue
        if avatar_url is None:
            avatar_url = fetch_youtube_avatar(channel_id)
        content = f"{latest['title']}\n{latest['link']}"
        send_discord(webhook_url, content, username=name, avatar_url=avatar_url)
        record_youtube_sent(state, channel_id, latest["id"], name)
        if checkpoint:
            checkpoint()
        print(f"[{name}] Sent: {latest['title']}")
        time.sleep(1)

    print(f"[{name}] Took {time.perf_counter() - start_time:.2f}s")


def handle_rss_source(source, state):
    name = source["name"]
    feed_url = source["url"]
    webhook_name = source["webhook"]
    start_time = time.perf_counter()

    if not feed_url:
        print(f"[{name}] RSS URL is empty. Skipped.")
        print(f"[{name}] Took {time.perf_counter() - start_time:.2f}s")
        return

    articles = fetch_rss_entries(feed_url)

    if not articles:
        print(f"[{name}] No RSS entries found.")
        print(f"[{name}] Took {time.perf_counter() - start_time:.2f}s")
        return

    state_key = f"rss:{webhook_name}"
    sent_ids = state.get(state_key, [])

    # 旧バージョンとの互換性
    if isinstance(sent_ids, str):
        sent_ids = [sent_ids]

    new_articles = [article for article in articles if article["id"] not in sent_ids]

    if not new_articles:
        print(f"[{name}] No new article.")
        print(f"[{name}] Took {time.perf_counter() - start_time:.2f}s")
        return

    webhook_url = get_webhook_url(webhook_name)

    if webhook_url is None:
        raise RuntimeError(
            f"Webhook secret not found: DISCORD_WEBHOOK_{webhook_name.upper()}"
        )

    for article in reversed(new_articles):
        content_parts = [article["title"]]

        if article["summary"]:
            content_parts.append(article["summary"])

        if article["link"]:
            content_parts.append(article["link"])

        content = "\n\n".join(content_parts)

        send_discord(webhook_url, content)

        sent_ids.insert(0, article["id"])

        print(f"[{name}] Sent: {article['title']}")

    # 最新200件だけ保持
    state[state_key] = sent_ids[:200]
    print(f"[{name}] Took {time.perf_counter() - start_time:.2f}s")


def main():
    load_env_file()
    config = load_json(CONFIG_FILE, {"sources": []})
    state = load_json(STATE_FILE, {})
    total_start = time.perf_counter()

    for source in config["sources"]:
        source_type = source.get("type")

        try:
            if source_type == "youtube":
                handle_youtube_source(source, state, checkpoint=lambda: save_json(STATE_FILE, state))
            elif source_type == "rss":
                handle_rss_source(source, state)
            else:
                print(f"Unsupported source type: {source_type}")
        except Exception as error:
            source_name = source.get("name", "unknown")
            print(f"[{source_name}] Error: {error}")

    save_json(STATE_FILE, state)
    print(f"[Total] Took {time.perf_counter() - total_start:.2f}s")


if __name__ == "__main__":
    main()
