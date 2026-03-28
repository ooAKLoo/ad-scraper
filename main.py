"""
Ad Scraper Agent — 6-step pipeline:

  [1] Plan    — AI expands keywords into platform-specific sub-topics
  [2] Map     — Scrape each sub-topic across platforms
  [3] Reduce  — Merge + deduplicate
  [4] Filter  — AI removes off-topic videos
  [5] Analyze — AI generates trend report
  [6] Output  — Save report + raw data

Usage:
  python main.py beauty fashion       # Keywords (AI plans the rest)
  python main.py                      # Use config.py defaults
"""

import asyncio
import sys
import os
import json
import time
from datetime import datetime

import config
from planner import expand_keywords
from scraper_snapchat import scrape_spotlight_topic
from scraper_moj import scrape_multiple_tags as moj_scrape
from analyzer import analyze_videos, filter_relevant_videos, deduplicate_videos


# ── [2] Map ──

def map_snapchat(sub_topics: list[str], max_per: int) -> list[dict]:
    """Scrape multiple Snapchat sub-topics."""
    all_videos = []
    for topic in sub_topics:
        print(f"      /spotlight/topic/{topic}")
        videos = scrape_spotlight_topic(topic, max_per)
        print(f"        → {len(videos)} videos")
        all_videos.extend(videos)
        time.sleep(1)
    return all_videos


async def map_moj(sub_topics: list[str]) -> dict[str, dict]:
    """Scrape Moj by keywords (auto-resolved to tag IDs)."""
    return await moj_scrape(sub_topics)


# ── [6] Output formatters ──

def format_snap_video(i: int, v: dict) -> str:
    keywords = v["llm_keywords"] + v["text_keywords"]
    keywords_str = ", ".join(keywords[:6]) if keywords else "-"
    lines = [
        f"{i}. {v['title'] or '(No title)'}",
        f"   Views: {v['views']:,}  |  Shares: {v['shares']:,}  |  Comments: {v['comments']:,}",
        f"   Duration: {v['duration_sec']}s  |  Keywords: {keywords_str}",
        f"   Creator: {v['creator']['name']} (@{v['creator']['username']}, {v['creator']['followers']} followers)",
        f"   Link: {v['spotlight_url']}",
    ]
    return "\n".join(lines)


def format_moj_video(i: int, v: dict) -> str:
    tags = ", ".join(str(t) for t in (v.get("caption_tags") or [])[:5]) or "-"
    lines = [
        f"{i}. {v['caption'][:80] or '(No caption)'}",
        f"   Likes: {v['likes']:,}  |  Duration: {v['duration_sec']}s  |  Lang: {v['language']}",
        f"   Tags: {tags}",
        f"   Link: {v['permalink']}",
    ]
    return "\n".join(lines)


def build_report(results: dict, ai_analyses: dict) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    sections = [f"{'='*60}", f"  Ad Scraper Report — {now}", f"{'='*60}"]

    for keyword, platforms in results.items():
        sections.append(f"\n{'='*60}")
        sections.append(f"  KEYWORD: {keyword.upper()}")
        sections.append(f"{'='*60}")

        # Snapchat
        snap_videos = platforms.get("snapchat", [])
        if snap_videos:
            sections.append(f"\n  Snapchat Spotlight ({len(snap_videos)} videos)")
            sections.append(f"  {'─'*50}\n")
            for i, v in enumerate(sorted(snap_videos, key=lambda x: x["views"], reverse=True), 1):
                sections.append(format_snap_video(i, v))
                sections.append("")

        # Moj
        moj_data = platforms.get("moj", {})
        for tag_name, tag_data in moj_data.items():
            videos = tag_data.get("videos", [])
            if videos:
                sections.append(f"\n  Moj #{tag_name} ({len(videos)} videos)")
                sections.append(f"  {'─'*50}\n")
                for i, v in enumerate(sorted(videos, key=lambda x: x["likes"], reverse=True), 1):
                    sections.append(format_moj_video(i, v))
                    sections.append("")

        # AI Analysis
        key = f"ai:{keyword}"
        if key in ai_analyses:
            sections.append(f"\n  {'─'*40}")
            sections.append(f"  AI Trend Analysis: {keyword}")
            sections.append(f"  {'─'*40}\n")
            sections.append(ai_analyses[key])

    return "\n".join(sections)


def _normalize_moj_for_analysis(videos: list[dict]) -> list[dict]:
    return [
        {
            "title": v["caption"][:80],
            "views": v.get("views", 0),
            "shares": v.get("shares", 0),
            "comments": 0,
            "duration_sec": v["duration_sec"],
            "llm_keywords": [str(t) for t in (v.get("caption_tags") or [])],
            "text_keywords": [],
            "hashtags": [],
            "creator": {"name": v.get("author_id", ""), "username": "", "followers": ""},
            "description": v["caption"],
        }
        for v in videos
    ]


# ── Main pipeline ──

async def pipeline(keywords: list[str], platforms: list[str]):
    print(f"Ad Scraper Agent")
    print(f"  Keywords:  {keywords}")
    print(f"  Platforms: {platforms}\n")

    # ── [1] Plan ──
    print("[1] Plan — AI expanding keywords...")
    plans = expand_keywords(keywords)
    print()

    # ── [2] Map + [3] Reduce + [4] Filter ──
    results = {}  # {keyword: {snapchat: [...], moj: {...}}}

    for keyword, plan in plans.items():
        results[keyword] = {}

        if "snapchat" in platforms:
            sub_topics = plan.get("snapchat", [keyword])
            print(f"[2] Map — Snapchat for '{keyword}' ({len(sub_topics)} sub-topics)...")
            raw = map_snapchat(sub_topics, config.MAX_VIDEOS_PER_TOPIC)

            # [3] Reduce
            deduped = deduplicate_videos(raw, key="spotlight_url")
            print(f"[3] Reduce — {len(raw)} → {len(deduped)} after dedup")

            # [4] Filter
            print(f"[4] Filter — AI relevance check for '{keyword}'...")
            filtered = filter_relevant_videos(keyword, deduped)
            print(f"    {len(deduped)} → {len(filtered)} relevant\n")
            results[keyword]["snapchat"] = filtered

        if "moj" in platforms:
            sub_topics = plan.get("moj", [keyword])
            print(f"[2] Map — Moj for '{keyword}' ({len(sub_topics)} sub-topics)...")
            moj_results = await map_moj(sub_topics)
            results[keyword]["moj"] = moj_results
            total = sum(len(d["videos"]) for d in moj_results.values())
            print(f"    {total} Moj videos\n")

    # ── [5] Analyze ──
    print("[5] Analyze — AI trend reports...")
    ai_analyses = {}

    for keyword, platforms_data in results.items():
        # Combine all videos for this keyword into one analysis
        all_for_analysis = []

        snap = platforms_data.get("snapchat", [])
        if snap:
            all_for_analysis.extend(snap)

        moj = platforms_data.get("moj", {})
        for tag_data in moj.values():
            normalized = _normalize_moj_for_analysis(tag_data.get("videos", []))
            all_for_analysis.extend(normalized)

        if all_for_analysis:
            print(f"    Analyzing '{keyword}' ({len(all_for_analysis)} videos across platforms)...")
            ai_analyses[f"ai:{keyword}"] = analyze_videos(keyword, all_for_analysis)

    print()

    # ── [6] Output ──
    print("[6] Output — Generating report...")
    report = build_report(results, ai_analyses)
    print()
    print(report)

    os.makedirs(config.OUTPUT_DIR, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")

    txt_path = os.path.join(config.OUTPUT_DIR, f"report_{ts}.txt")
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write(report)

    json_path = os.path.join(config.OUTPUT_DIR, f"report_{ts}.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    print(f"\nSaved: {txt_path}")
    print(f"       {json_path}")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    keywords = args or config.KEYWORDS
    platforms = config.PLATFORMS
    asyncio.run(pipeline(keywords, platforms))


if __name__ == "__main__":
    main()
