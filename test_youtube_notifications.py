"""Send one latest video per configured YouTube channel without changing history."""
import os
import time
import urllib.parse

from notify import (
    CONFIG_FILE, fetch_youtube_avatar, fetch_youtube_latest, get_webhook_url,
    load_env_file, load_json, send_discord,
)


def main():
    load_env_file()
    webhook = get_webhook_url("youtube")
    if not webhook:
        raise RuntimeError("DISCORD_WEBHOOK_YOUTUBE is missing")
    # Ask Discord to acknowledge persistence instead of returning an empty response.
    parts = urllib.parse.urlsplit(webhook)
    query = dict(urllib.parse.parse_qsl(parts.query))
    query["wait"] = "true"
    webhook = urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(query)))
    sources = [s for s in load_json(CONFIG_FILE, {"sources": []})["sources"]
               if s.get("type") == "youtube"]
    selected_ids = set(os.environ.get("YOUTUBE_TEST_CHANNEL_IDS", "").split())
    if selected_ids:
        known_ids = {source["channel_id"] for source in sources}
        if selected_ids - known_ids:
            raise RuntimeError("Unknown YouTube channel ID in test selection")
        sources = [source for source in sources if source["channel_id"] in selected_ids]
    if not sources:
        raise RuntimeError("No YouTube channels configured")
    failures = []
    for source in sources:
        name = source["name"]
        try:
            latest = fetch_youtube_latest(source["channel_id"])
            if not latest:
                raise RuntimeError("No latest video found")
            avatar = fetch_youtube_avatar(source["channel_id"])
            send_discord(webhook, f"【通知テスト】\n{latest['title']}\n{latest['link']}",
                         username=name, avatar_url=avatar)
            print(f"[OK] {name}: {latest['link']}", flush=True)
        except Exception as error:
            # HTTP errors can contain the secret webhook URL. Never print them here.
            failures.append(name)
            print(f"[FAILED] {name}: {type(error).__name__}", flush=True)
        time.sleep(1)
    print(f"Result: {len(sources) - len(failures)}/{len(sources)} sent", flush=True)
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
