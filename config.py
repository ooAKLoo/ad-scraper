"""Configuration for ad-scraper"""

import os

# ── User keywords (AI will expand these into platform-specific sub-topics) ──
KEYWORDS = [
    "beauty",
    "fashion",
]

# ── Platforms to scrape ──
PLATFORMS = ["snapchat", "moj"]  # Options: "snapchat", "moj"

# ── Limits ──
MAX_VIDEOS_PER_TOPIC = 15

# ── Doubao (Volcengine Ark) API ──
DOUBAO_API_URL = os.environ.get("DOUBAO_API_URL", "https://ark.cn-beijing.volces.com/api/v3/responses")
DOUBAO_API_KEY = os.environ["DOUBAO_API_KEY"]  # Set via environment variable
DOUBAO_MODEL = os.environ.get("DOUBAO_MODEL", "doubao-seed-2-0-lite-260215")

# ── Output ──
OUTPUT_DIR = "output"
