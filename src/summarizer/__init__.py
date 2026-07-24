"""Shared constants and fallback helpers for summarizer backends."""

import re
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


# Shared prompt text for the three backends (OpenAI-compatible, HuggingFace,
# NVIDIA) so the anti-hallucination wording and plain-prose-only instructions
# can only ever be edited in one place. Each backend still owns its own
# transport/wrapping (e.g. HuggingFace's `<s>[INST] ... [/INST]` markers).
ANALYZE_SYSTEM_MESSAGE = (
    "You are a news analysis AI. "
    "Analyze articles and return structured JSON. "
    "Summaries must be factual and based only on the provided article text."
)

DIGEST_SYSTEM_MESSAGE = (
    "You summarize news trends in concise plain prose — never markdown "
    "formatting, bullet points, or asterisks."
)


def build_analyze_prompt(
    title: str, content: Optional[str], summary: Optional[str], max_content_chars: int = 3000
) -> str:
    """Build the per-article analysis prompt (summary + categories + relevance score)."""
    text_to_analyze = f"Title: {title}\n"
    if summary:
        text_to_analyze += f"Summary: {summary}\n"
    if content:
        text_to_analyze += f"Content: {content[:max_content_chars]}\n"

    return (
        "Analyze the following news article and provide:\n"
        "1. A factual summary that makes the article worth opening, using ONLY facts "
        "explicitly present in the article text below. Write as many lines as the "
        "material supports, up to 6 short, concrete lines — do not pad, speculate, "
        "hype, or invent details, numbers, quotes, or dates that are not stated in the "
        "text. If the provided text is too thin to summarize meaningfully, say so in "
        "one short line instead of fabricating content.\n"
        f"2. Relevant categories from this list: {CATEGORIES_PROMPT_LIST}\n"
        "3. A relevance score from 0.0 to 1.0 "
        "(how important/newsworthy is this?)\n\n"
        f"Article:\n{text_to_analyze}\n\n"
        "Respond ONLY with a JSON object in this exact format:\n"
        '{"summary": "line 1\\nline 2\\nline 3\\nline 4\\nline 5", '
        '"categories": ["category1", "category2"], '
        '"relevance_score": 0.0}'
    )


def build_digest_prompt(articles: list[dict], category: str) -> str:
    """Build the digest-level prompt summarizing themes across several articles."""
    articles_text = "\n".join(
        f"- {a['title']} (Source: {a.get('source_name', 'Unknown')})" for a in articles[:10]
    )
    return (
        "Summarize the key themes and trends from these news "
        f'articles in the category "{category}" in 2-3 flowing sentences of plain prose:\n\n'
        f"{articles_text}\n\n"
        "Plain prose only — no bullet points, no markdown formatting (no asterisks, "
        'no headers, no numbered lists), and no preamble like "Based on the titles...". '
        "Start directly with the substance. Only use facts visible in the article titles "
        "and sources."
    )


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


_MARKDOWN_HEADER_RE = re.compile(r"^#{1,6}[ \t]+", re.MULTILINE)
_MARKDOWN_LEADING_BULLET_RE = re.compile(r"^[ \t]*[*\-•][ \t]+", re.MULTILINE)
_MARKDOWN_EMPHASIS_RE = re.compile(r"\*\*([^*]+)\*\*|\*([^*]+)\*|_([^_]+)_")
_TRAILING_DANGLING_MARKUP_RE = re.compile(r"[:\s]*\*+\s*$")


def strip_markdown_lite(text: str) -> str:
    """Best-effort cleanup of markdown artifacts a model might emit despite
    being told to write plain prose (digest summaries are rendered as-is in
    the UI and in notifier messages, not through a markdown renderer, so a
    stray '*' or '#' would otherwise show up literally).

    This is defense-in-depth, not the fix — the actual fix is telling the
    model not to use markdown in the first place (see generate_digest_summary
    prompts). This just catches what slips through, including a trailing
    dangling bullet marker left by a response that got cut off mid-list.
    """
    if not text:
        return text
    text = _MARKDOWN_HEADER_RE.sub("", text)
    text = _MARKDOWN_LEADING_BULLET_RE.sub("", text)
    text = _MARKDOWN_EMPHASIS_RE.sub(lambda m: next(g for g in m.groups() if g is not None), text)
    text = _TRAILING_DANGLING_MARKUP_RE.sub("", text)
    return text.strip()
