"""Snapchat Spotlight scraper — pure HTTP, no browser needed."""

import re
import json
import time
import requests
from datetime import datetime, timezone

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


def _extract_next_data(html: str) -> dict | None:
    """Extract __NEXT_DATA__ JSON from Snapchat page HTML."""
    for pattern in [
        r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>',
        r'<script[^>]*type="application/json"[^>]*>(.*?)</script>',
    ]:
        m = re.search(pattern, html, re.DOTALL)
        if m:
            try:
                return json.loads(m.group(1))
            except json.JSONDecodeError:
                continue
    return None


def _parse_story(story: dict) -> dict:
    """Parse a single spotlight story into a clean dict."""
    meta = story.get("metadata", {})
    vm = meta.get("videoMetadata", {})
    es = meta.get("engagementStats", {})
    creator_raw = vm.get("creator", {})

    # Creator info
    person = creator_raw.get("personCreator", {}) if isinstance(creator_raw, dict) else {}
    creator = {
        "name": person.get("name", ""),
        "username": person.get("username", ""),
        "url": person.get("url", ""),
        "followers": person.get("followerCount", ""),
    }

    # Upload date
    upload_ms = vm.get("uploadDateMs")
    upload_date = ""
    if upload_ms:
        try:
            upload_date = datetime.fromtimestamp(int(upload_ms) / 1000, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        except (ValueError, OSError, TypeError):
            pass

    # Snap URL for sharing
    snap_list = story.get("story", {}).get("snapList", [])
    snap_id = snap_list[0].get("snapId", {}).get("value", "") if snap_list else ""

    return {
        "title": meta.get("llmTitle") or vm.get("name") or "",
        "description": meta.get("llmDescription") or "",
        "llm_keywords": meta.get("llmKeywords", []),
        "text_keywords": meta.get("textMetadataKeywords", []),
        "hashtags": meta.get("hashtags", []),
        "views": int(es.get("viewCount") or 0),
        "shares": int(es.get("shareCount") or 0),
        "comments": int(es.get("commentCount") or 0),
        "duration_sec": round(int(vm.get("durationMs") or 0) / 1000, 1),
        "creator": creator,
        "video_url": vm.get("contentUrl", ""),
        "thumbnail_url": vm.get("thumbnailUrl", ""),
        "upload_date": upload_date,
        "snap_id": snap_id,
        "spotlight_url": f"https://www.snapchat.com/spotlight/{snap_id}" if snap_id else "",
    }


def scrape_spotlight_feed(max_items: int = 25) -> list[dict]:
    """Scrape the default Snapchat Spotlight feed (trending)."""
    return _scrape_url("https://www.snapchat.com/spotlight", max_items)


def scrape_spotlight_topic(topic: str, max_items: int = 25) -> list[dict]:
    """Scrape Snapchat Spotlight for a specific topic/keyword."""
    url = f"https://www.snapchat.com/spotlight/topic/{topic}"
    return _scrape_url(url, max_items)


def _scrape_url(url: str, max_items: int) -> list[dict]:
    """Fetch a Snapchat Spotlight URL and parse the embedded data."""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=30)
        resp.raise_for_status()
    except requests.RequestException as e:
        print(f"  [ERROR] Failed to fetch {url}: {e}")
        return []

    data = _extract_next_data(resp.text)
    if not data:
        print(f"  [ERROR] No __NEXT_DATA__ found in {url}")
        return []

    stories = (
        data.get("props", {})
        .get("pageProps", {})
        .get("spotlightFeed", {})
        .get("spotlightStories", [])
    )

    results = []
    for s in stories[:max_items]:
        parsed = _parse_story(s)
        if parsed["video_url"] or parsed["title"]:
            results.append(parsed)

    return results


def scrape_multiple_topics(topics: list[str], max_per_topic: int = 15) -> dict[str, list[dict]]:
    """Scrape multiple topics, with a small delay between requests."""
    all_results = {}
    for topic in topics:
        print(f"  Scraping topic: {topic} ...")
        videos = scrape_spotlight_topic(topic, max_per_topic)
        all_results[topic] = videos
        print(f"    Got {len(videos)} videos")
        if topic != topics[-1]:
            time.sleep(1)  # polite delay
    return all_results


# ── Quick test ──
if __name__ == "__main__":
    print("Testing Snapchat Spotlight scraper...")
    print()

    # Test trending feed
    print("[Trending Feed]")
    trending = scrape_spotlight_feed(max_items=3)
    for v in trending:
        print(f"  {v['title']}")
        print(f"    Views: {v['views']:,} | Shares: {v['shares']:,}")
        print(f"    Keywords: {v['llm_keywords'][:3]}")
        print(f"    Creator: {v['creator']['name']} (@{v['creator']['username']})")
        print()

    # Test topic
    print("[Topic: beauty]")
    beauty = scrape_spotlight_topic("beauty", max_items=3)
    for v in beauty:
        print(f"  {v['title']}")
        print(f"    Views: {v['views']:,} | Shares: {v['shares']:,}")
        print(f"    Keywords: {v['llm_keywords'][:3]}")
        print()
