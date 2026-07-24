"""Shared constants and fallback helpers for summarizer backends."""

from typing import Optional

# Category taxonomy offered to the LLM for article classification. Kept in
# one place so the three backends (OpenAI, HuggingFace, NVIDIA) can't drift
# out of sync with each other.
CATEGORIES = [
    "ai",
    "tech",
    "science",
    "business",
    "startups",
    "programming",
    "security",
    "research",
    "tutorials",
    "reviews",
    "policy",
    "culture",
    "finance",
    "gadgets",
    "apple",
    "cloud",
    "devops",
    "data_science",
    "blockchain",
    "space",
    "health",
]

CATEGORIES_PROMPT_LIST = "[" + ", ".join(CATEGORIES) + "]"

# Below this much combined content+summary text, there isn't enough real
# material to summarize — calling the model would just prompt it to invent
# detail to fill the requested line count, so backends skip the call entirely
# and fall back to the raw title/summary instead.
MIN_MATERIAL_LENGTH = 80

# Cap on the fallback excerpt length (see build_fallback_result below).
FALLBACK_EXCERPT_LENGTH = 400


def build_fallback_result(title: str, content: Optional[str], summary: Optional[str]) -> dict:
    """Non-AI fallback used whenever a summarizer backend is unavailable or fails.

    Prefers a short excerpt over the full article: this fires whenever the
    configured LLM can't be reached (no key, exhausted quota, API error), and
    dumping the entire raw article as the "AI summary" is worse than a short,
    honest excerpt — especially since notifiers truncate at ~900 chars anyway,
    which previously meant digests could show a full article cut off mid-sentence.
    """
    text = summary or content or title
    if text and len(text) > FALLBACK_EXCERPT_LENGTH:
        text = text[:FALLBACK_EXCERPT_LENGTH].rsplit(" ", 1)[0] + "…"
    return {
        "ai_summary": text,
        "ai_categories": [],
        "relevance_score": 0.5,
        "is_fallback": True,
    }
