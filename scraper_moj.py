"""
Moj scraper — supports both keyword and tag ID input.
Keywords like "beauty" are automatically resolved to numeric tag IDs.
Uses Playwright to bypass Cloudflare.
"""

import asyncio
import json
import os
import re
from playwright.async_api import async_playwright

TAG_CACHE_FILE = "output/.moj_tag_cache.json"


# ── Tag cache (keyword -> tag ID mapping) ──

def _load_tag_cache() -> dict[str, dict]:
    """Load cached tag name -> info mapping from disk."""
    if os.path.exists(TAG_CACHE_FILE):
        try:
            with open(TAG_CACHE_FILE, "r") as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            pass
    return {}


def _save_tag_cache(cache: dict[str, dict]):
    """Save tag cache to disk."""
    os.makedirs(os.path.dirname(TAG_CACHE_FILE) or ".", exist_ok=True)
    with open(TAG_CACHE_FILE, "w") as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)


def _update_cache_from_posts(cache: dict, posts: list[dict]):
    """Extract tag name -> ID mappings from post captionTagsList."""
    for post in posts:
        for tag in post.get("captionTagsList") or []:
            if isinstance(tag, dict) and tag.get("tagName") and tag.get("tagId"):
                name = tag["tagName"].lower()
                cache[name] = {
                    "tag_id": str(tag["tagId"]),
                    "tag_name": tag["tagName"],
                    "tag_hash": tag.get("tagHash", ""),
                }


# ── Browser helpers ──

async def _create_browser_context():
    pw = await async_playwright().start()
    browser = await pw.chromium.launch(headless=True)
    context = await browser.new_context(
        user_agent=(
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
        locale="en-IN",
        timezone_id="Asia/Kolkata",
    )
    return pw, browser, context


# ── Tag discovery ──

async def discover_tags() -> dict[str, dict]:
    """
    Discover Moj tag name -> ID mappings by:
    1. Loading the homepage and parsing embedded post tags
    2. Loading a few popular tag pages to expand the mapping
    """
    cache = _load_tag_cache()
    pw, browser, context = await _create_browser_context()
    page = await context.new_page()

    discovered_posts = []

    async def on_response(response):
        if response.status != 200:
            return
        ct = response.headers.get("content-type", "")
        if "json" not in ct:
            return
        try:
            body = await response.json()
            if isinstance(body, dict) and "posts" in body:
                discovered_posts.extend(body["posts"])
        except:
            pass

    page.on("response", on_response)

    # Step 1: Load homepage — captures trending content tags
    print("    Discovering tags from homepage...")
    await page.goto("https://mojapp.in", wait_until="networkidle", timeout=30000)
    await asyncio.sleep(2)

    # Step 2: Load a few seed tag pages to expand coverage
    # Use well-known broad categories
    seed_ids = [
        "3136",      # likely a common tag
        "5783707",   # trending
        "5782552",   # viral
        "4",         # funny
        "1467",      # comedy
    ]
    # Also use any tag IDs from homepage
    import requests as req
    resp = req.get("https://mojapp.in", headers={
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
    }, timeout=30)
    homepage_ids = list(set(re.findall(r'\{\[\{(\d+)\}\]\}', resp.text)))
    seed_ids = list(set(seed_ids + homepage_ids))[:8]

    for tid in seed_ids:
        try:
            print(f"    Scanning tag {tid}...")
            await page.goto(f"https://mojapp.in/tag/{tid}", wait_until="networkidle", timeout=15000)
            await asyncio.sleep(1)
        except:
            pass

    await browser.close()
    await pw.stop()

    # Extract tags from all discovered posts
    _update_cache_from_posts(cache, discovered_posts)
    _save_tag_cache(cache)

    print(f"    Tag cache: {len(cache)} tags known")
    return cache


async def resolve_keywords(keywords: list[str]) -> list[str]:
    """
    Convert keyword strings to Moj tag IDs.
    - If keyword is numeric, use as-is (it's already a tag ID).
    - Otherwise, look up in cache or discover new tags.
    Returns list of tag IDs.
    """
    tag_ids = []
    need_lookup = []

    for kw in keywords:
        if kw.isdigit():
            tag_ids.append(kw)
        else:
            need_lookup.append(kw.lower().strip("#"))

    if not need_lookup:
        return tag_ids

    # Try cache first
    cache = _load_tag_cache()
    still_missing = []

    for kw in need_lookup:
        if kw in cache:
            tag_ids.append(cache[kw]["tag_id"])
            print(f"    '{kw}' -> tag ID {cache[kw]['tag_id']} (cached)")
        else:
            still_missing.append(kw)

    # If any keywords not in cache, run discovery
    if still_missing:
        print(f"  Resolving keywords: {still_missing}")
        cache = await discover_tags()

        for kw in still_missing:
            if kw in cache:
                tag_ids.append(cache[kw]["tag_id"])
                print(f"    '{kw}' -> tag ID {cache[kw]['tag_id']}")
            else:
                # Try fuzzy match: exact > prefix > contains
                exact = [(n, i) for n, i in cache.items() if n == kw]
                prefix = [(n, i) for n, i in cache.items() if n.startswith(kw) and n != kw]
                contains = [(n, i) for n, i in cache.items() if kw in n and not n.startswith(kw)]

                best = (exact or prefix or contains or [None])[0]
                if best:
                    tag_ids.append(best[1]["tag_id"])
                    marker = "=" if best in (exact or []) else "~"
                    print(f"    '{kw}' {marker} '{best[0]}' -> tag ID {best[1]['tag_id']}")
                else:
                    print(f"    [!] '{kw}' not found. Try: {', '.join(sorted(cache.keys())[:30])}")

    return tag_ids


# ── Main scraper ──

async def scrape_tag_feed(tag_id: str) -> dict:
    """Scrape a Moj tag feed. Returns tag info + list of videos."""
    pw, browser, context = await _create_browser_context()

    tag_info = {}
    feed_posts = []

    async def on_response(response):
        nonlocal tag_info, feed_posts
        if response.status != 200:
            return
        ct = response.headers.get("content-type", "")
        if "json" not in ct:
            return
        try:
            body = await response.json()
        except:
            return

        if "explore-service" in response.url and f"tag/{tag_id}" in response.url:
            tag_info = body
        elif "tag-service" in response.url and "feed" in response.url:
            if isinstance(body, dict) and "posts" in body:
                feed_posts = body["posts"]

    page = await context.new_page()
    page.on("response", on_response)

    try:
        await page.goto(f"https://mojapp.in/tag/{tag_id}", wait_until="networkidle", timeout=30000)
        await asyncio.sleep(3)
    except Exception as e:
        print(f"  [WARN] Page load issue: {e}")

    await browser.close()
    await pw.stop()

    # Update tag cache with any new tags found in posts
    cache = _load_tag_cache()
    _update_cache_from_posts(cache, feed_posts)
    _save_tag_cache(cache)

    videos = [_parse_moj_post(post) for post in feed_posts]

    return {
        "tag_id": tag_id,
        "tag_name": tag_info.get("tagName", ""),
        "tag_hash": tag_info.get("tagHash", ""),
        "tag_score": tag_info.get("tagScore", ""),
        "english_meaning": tag_info.get("englishMeaning", ""),
        "permalink": tag_info.get("permaLink", ""),
        "videos": videos,
    }


def _safe_int(val, default=0) -> int:
    if val is None:
        return default
    try:
        return int(val)
    except (ValueError, TypeError):
        return default


def _parse_moj_post(post: dict) -> dict:
    audio = post.get("audioMeta") or {}
    return {
        "id": str(post.get("i") or post.get("postId", "")),
        "caption": post.get("c", "") or "",
        "caption_tags": [
            t.get("tagName", "") if isinstance(t, dict) else str(t)
            for t in (post.get("captionTagsList") or [])
        ],
        "duration_sec": float(post.get("d") or 0),
        "language": post.get("langStatus", ""),
        "video_url": post.get("v") or post.get("compressedVideoUrl", ""),
        "thumbnail": post.get("thumb", ""),
        "permalink": post.get("permalink", ""),
        "author_id": str(post.get("authorId", "")),
        "likes": _safe_int(post.get("lc")),
        "shares": _safe_int(post.get("s")),
        "views": _safe_int(post.get("usc")),
        "width": _safe_int(post.get("w")),
        "height": _safe_int(post.get("h")),
        "audio_name": audio.get("audioName", "") or "",
        "audio_artist": audio.get("artistName", "") or "",
    }


async def scrape_multiple_tags(keywords: list[str]) -> dict[str, dict]:
    """
    Scrape multiple Moj tags. Accepts both keywords and numeric IDs.
    Keywords are auto-resolved to tag IDs.
    """
    print("  Resolving Moj keywords to tag IDs...")
    tag_ids = await resolve_keywords(keywords)

    if not tag_ids:
        print("  No valid Moj tags found.")
        return {}

    results = {}
    for tag_id in tag_ids:
        print(f"  Scraping Moj tag {tag_id} ...")
        result = await scrape_tag_feed(tag_id)
        tag_name = result.get("tag_name") or tag_id
        results[tag_name] = result
        print(f"    {tag_name}: {len(result['videos'])} videos")
        if tag_id != tag_ids[-1]:
            await asyncio.sleep(2)
    return results


# ── CLI ──

if __name__ == "__main__":
    import sys

    async def main():
        args = sys.argv[1:]

        if not args or args[0] == "--discover":
            print("Discovering Moj tags...")
            cache = await discover_tags()
            print(f"\nFound {len(cache)} tags:")
            for name, info in sorted(cache.items()):
                print(f"  #{name} -> ID {info['tag_id']}")
            return

        # Accept keywords or IDs
        print(f"Scraping Moj for: {args}")
        results = await scrape_multiple_tags(args)
        for tag_name, data in results.items():
            print(f"\n=== #{tag_name} ({len(data['videos'])} videos) ===")
            for i, v in enumerate(data["videos"][:5], 1):
                print(f"  {i}. {v['caption'][:80] or '(no caption)'}")
                print(f"     Likes: {v['likes']:,} | Duration: {v['duration_sec']}s")
                print(f"     Link: {v['permalink']}")

    asyncio.run(main())
