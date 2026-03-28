"""
Step [1] Plan — AI expands a user keyword into platform-specific search terms.
"""

import json
import re
from analyzer import _call_doubao


def expand_keyword(keyword: str) -> dict:
    """
    Given a broad keyword like "beauty", return platform-specific sub-topics.

    Returns:
        {
            "snapchat": ["beauty", "makeup", "skincare", "cosmetics", "beauty tutorial"],
            "moj": ["beauty", "makeup", "skincare", "cosmetics"],
        }
    """
    prompt = (
        f'You are a social media search strategist. A user wants to find trending video content about "{keyword}".\n\n'
        "Generate platform-specific search sub-topics that would maximize relevant results.\n\n"
        "Rules:\n"
        "- Snapchat Spotlight uses English topic slugs (lowercase, no spaces, e.g. 'skincare', 'makeup')\n"
        "- Moj is an Indian short video app, use simple English keywords that Indian creators would tag\n"
        "- 4-6 sub-topics per platform\n"
        "- Include the original keyword plus closely related specific terms\n"
        "- Only include terms directly relevant — no loose associations\n\n"
        "Return ONLY valid JSON in this exact format, no markdown:\n"
        '{"snapchat": ["term1", "term2", ...], "moj": ["term1", "term2", ...]}'
    )

    result = _call_doubao(prompt)

    try:
        match = re.search(r'\{[^{}]*"snapchat"[^{}]*\}', result, re.DOTALL)
        if match:
            return json.loads(match.group())
    except (json.JSONDecodeError, AttributeError):
        pass

    # Fallback: just use the keyword itself
    return {
        "snapchat": [keyword],
        "moj": [keyword],
    }


def expand_keywords(keywords: list[str]) -> dict[str, dict]:
    """
    Expand multiple keywords.
    Returns: {keyword: {snapchat: [...], moj: [...]}}
    """
    plans = {}
    for kw in keywords:
        print(f"  Planning: '{kw}' ...")
        plan = expand_keyword(kw)
        print(f"    Snapchat: {plan.get('snapchat', [])}")
        print(f"    Moj:      {plan.get('moj', [])}")
        plans[kw] = plan
    return plans


if __name__ == "__main__":
    import sys
    keywords = sys.argv[1:] or ["beauty"]
    plans = expand_keywords(keywords)
    print(json.dumps(plans, indent=2, ensure_ascii=False))
