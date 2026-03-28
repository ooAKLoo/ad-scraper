"""AI analysis using Doubao (Volcengine Ark API) — /responses endpoint."""

import json
import requests
import config

API_URL = config.DOUBAO_API_URL


def _call_doubao(prompt: str) -> str:
    """Call Doubao API and return the text response."""
    try:
        resp = requests.post(
            API_URL,
            headers={
                "Authorization": f"Bearer {config.DOUBAO_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": config.DOUBAO_MODEL,
                "input": [
                    {
                        "role": "user",
                        "content": [{"type": "input_text", "text": prompt}],
                    }
                ],
            },
            timeout=120,
        )
        resp.raise_for_status()
        data = resp.json()

        for item in data.get("output", []):
            if item.get("type") == "message":
                for c in item.get("content", []):
                    if c.get("type") == "output_text":
                        return c["text"]

        return json.dumps(data, ensure_ascii=False, indent=2)[:3000]
    except requests.RequestException as e:
        return f"[AI Error] {e}"


def _format_video_summary(i: int, v: dict) -> str:
    """Format a single video into a text summary for the AI prompt."""
    keywords = v.get("llm_keywords", []) + v.get("text_keywords", [])
    keywords_str = ", ".join(keywords[:8]) if keywords else "none"
    hashtags_str = ", ".join(v.get("hashtags", [])[:5]) if v.get("hashtags") else "none"
    return (
        f"{i}. Title: {v.get('title', '')}\n"
        f"   Views: {v.get('views', 0):,} | Shares: {v.get('shares', 0):,} | Comments: {v.get('comments', 0):,}\n"
        f"   Duration: {v.get('duration_sec', 0)}s\n"
        f"   Keywords: {keywords_str}\n"
        f"   Hashtags: {hashtags_str}\n"
        f"   Creator: {v.get('creator', {}).get('name', '')} (@{v.get('creator', {}).get('username', '')}, {v.get('creator', {}).get('followers', '')} followers)\n"
        f"   Description: {v.get('description', '')[:120]}"
    )


# ── Relevance filter ──

def filter_relevant_videos(topic: str, videos: list[dict]) -> list[dict]:
    """
    Use AI to score and filter videos by relevance to the topic.
    Returns only videos that are actually related.
    """
    if not videos:
        return []

    video_lines = []
    for i, v in enumerate(videos, 1):
        keywords = v.get("llm_keywords", []) + v.get("text_keywords", [])
        video_lines.append(
            f"{i}. Title: {v.get('title', '')} | "
            f"Keywords: {', '.join(keywords[:5])} | "
            f"Description: {v.get('description', '')[:80]}"
        )

    prompt = (
        f"You are a content relevance judge. Given the topic \"{topic}\", "
        f"determine which of the following {len(videos)} videos are ACTUALLY relevant.\n\n"
        f"Topic: {topic}\n"
        f"Videos:\n" + "\n".join(video_lines) + "\n\n"
        "Return ONLY a JSON array of the relevant video numbers (1-indexed). "
        "Be strict: if a video is about bathroom renovation, chopping wood, medical professionals, "
        "castle tours, or anything clearly unrelated to the topic, exclude it.\n"
        "Example output: [1, 2, 5, 8]\n"
        "Output ONLY the JSON array, nothing else."
    )

    result = _call_doubao(prompt)

    # Parse the JSON array from AI response
    try:
        # Extract JSON array from response (might have markdown or extra text)
        import re
        match = re.search(r'\[[\d,\s]+\]', result)
        if match:
            relevant_indices = json.loads(match.group())
            filtered = [videos[i - 1] for i in relevant_indices if 1 <= i <= len(videos)]
            return filtered
    except (json.JSONDecodeError, IndexError):
        pass

    # If parsing fails, return all (don't lose data)
    return videos


# ── Deduplication ──

def deduplicate_videos(videos: list[dict], key: str = "spotlight_url") -> list[dict]:
    """Remove duplicate videos based on a key field."""
    seen = set()
    unique = []
    for v in videos:
        identifier = v.get(key) or v.get("video_url", "") or v.get("title", "")
        if identifier and identifier not in seen:
            seen.add(identifier)
            unique.append(v)
    return unique


# ── Trend analysis ──

def analyze_videos(topic: str, videos: list[dict]) -> str:
    """Send scraped video data to Doubao for trend analysis."""
    if not videos:
        return f"No videos found for topic: {topic}"

    video_summaries = [_format_video_summary(i, v) for i, v in enumerate(videos, 1)]
    videos_text = "\n".join(video_summaries)

    prompt = (
        f"You are a video advertising trend analyst. "
        f"Analyze the following {len(videos)} trending videos for the topic \"{topic}\".\n\n"
        f"{videos_text}\n\n"
        "Please provide a concise analysis report in Chinese, covering:\n"
        "1. **热门关键词**: Top recurring keywords and themes\n"
        "2. **内容风格趋势**: Common video styles, formats, and visual patterns\n"
        "3. **时长分析**: Optimal duration range\n"
        "4. **头部创作者**: Notable creators and their follower counts\n"
        "5. **广告素材建议**: 3-5 actionable suggestions for creating ad creatives inspired by these trends\n\n"
        "Keep the report concise and actionable. Focus on insights useful for a video advertising team."
    )

    return _call_doubao(prompt)
