"""Send selected videos from supported official YouTube channels."""
import json
import os
import re
import time
import urllib.parse
import urllib.request

from notify import (STATE_FILE, fetch_youtube_avatar, get_webhook_url, send_discord,
                    load_env_file, load_json, save_json, youtube_was_sent,
                    record_youtube_sent)


def main():
    load_env_file()
    ids = json.loads(os.environ["SELECTED_VIDEO_IDS"])
    if not isinstance(ids, list) or not 1 <= len(ids) <= 25:
        raise ValueError("Supply a JSON array of 1 to 25 video IDs")
    if any(not isinstance(vid, str) or not re.fullmatch(r"[A-Za-z0-9_-]{11}", vid) for vid in ids):
        raise ValueError("Invalid YouTube video ID")
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate video IDs")
    state = load_json(STATE_FILE, {})
    force_resend = os.environ.get("FORCE_RESEND", "false").lower() == "true"
    for vid in ids:
        if not force_resend and youtube_was_sent(state, vid):
            print(f"Skipped already sent video: {vid}", flush=True)
    ids = [vid for vid in ids if force_resend or not youtube_was_sent(state, vid)]
    if not ids:
        return
    webhook = get_webhook_url("youtube")
    if not webhook:
        raise RuntimeError("DISCORD_WEBHOOK_YOUTUBE is missing")

    # Validate the entire selection before sending any message.
    videos = []
    for vid in ids:
        url = "https://www.youtube.com/oembed?" + urllib.parse.urlencode(
            {"format": "json", "url": f"https://www.youtube.com/watch?v={vid}"}
        )
        with urllib.request.urlopen(url, timeout=30) as response:
            data = json.load(response)
        author_url = data.get("author_url", "").rstrip("/")
        nonstyle_channel = author_url in (
            "https://www.youtube.com/@nonstyle4271",
            "https://www.youtube.com/channel/UCJcyQ-N0sbvwjYpDNXP9tsw",
        )
        yoshimoto_nonstyle_video = author_url in (
            "https://www.youtube.com/@yoshimotokogyo",
            "https://www.youtube.com/user/yoshimotokogyo",
            "https://www.youtube.com/channel/UCfhfIBo7PhDzpK_Yuyk2OXg",
        ) and re.search(r"NON\s*STYLE", data.get("title", ""), re.IGNORECASE)
        bokuwata_channel = author_url in (
            "https://www.youtube.com/@bokuwata_ch",
            "https://www.youtube.com/channel/UCC05bq9aihDQQFcw7VpRylA",
        )
        if not (nonstyle_channel or yoshimoto_nonstyle_video or bokuwata_channel):
            raise ValueError(f"Video {vid} is not from a supported official channel")
        if bokuwata_channel:
            channel_id = "UCC05bq9aihDQQFcw7VpRylA"
        else:
            channel_id = "UCJcyQ-N0sbvwjYpDNXP9tsw" if nonstyle_channel else "UCfhfIBo7PhDzpK_Yuyk2OXg"
        avatar = fetch_youtube_avatar(channel_id)
        videos.append((vid, data["title"], data["author_name"], avatar, channel_id))

    for vid, title, name, avatar, channel_id in videos:
        send_discord(webhook, f"{title}\nhttps://youtu.be/{vid}", username=name, avatar_url=avatar)
        record_youtube_sent(state, channel_id, vid, name)
        save_json(STATE_FILE, state)
        print(f"Sent selected video: {vid} {title}", flush=True)
        time.sleep(1)


if __name__ == "__main__":
    main()
