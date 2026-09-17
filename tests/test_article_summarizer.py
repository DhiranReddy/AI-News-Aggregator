"""Tests for ArticleSummarizer's success/failure/fallback telemetry.

The key thing under test: "success" and "fell back to non-AI text" used to
be indistinguishable (see src/pipeline/summarize.py) — this is what would
have made the HF-quota-exhaustion incident invisible in pipeline run logs.
"""

from unittest.mock import AsyncMock, patch

import pytest

from src.pipeline import ai_summaries_failed
from src.pipeline.summarize import ArticleSummarizer


class _FakeSummarizer:
    """Deterministic stand-in for a real summarizer backend."""

    def __init__(self, results: list[dict]):
        self._results = results
        self._index = 0

    async def summarize(self, title, content, summary=None):
        result = self._results[self._index]
        self._index += 1
        return result


class _FailingSummarizer:
    async def summarize(self, title, content, summary=None):
        raise RuntimeError("boom")


@pytest.mark.asyncio
async def test_summarize_all_with_log_tracks_fallback_count():
    fake = _FakeSummarizer(
        [
            {
                "ai_summary": "a real, grounded summary",
                "ai_categories": ["ai"],
                "relevance_score": 0.8,
                "is_fallback": False,
            },
            {
                "ai_summary": "fallback excerpt",
                "ai_categories": [],
                "relevance_score": 0.5,
                "is_fallback": True,
            },
            {
                "ai_summary": "fallback excerpt",
                "ai_categories": [],
                "relevance_score": 0.5,
                "is_fallback": True,
            },
        ]
    )
    summarizer = ArticleSummarizer(fake)
    articles = [{"id": str(i), "title": f"Article {i}"} for i in range(3)]

    with patch("src.pipeline.summarize.ArticleRepository.update_ai_fields", new=AsyncMock()):
        result = await summarizer.summarize_all_with_log(articles)

    assert result["success_count"] == 3
    assert result["failure_count"] == 0
    assert result["fallback_count"] == 2


@pytest.mark.asyncio
async def test_summarize_all_with_log_counts_exceptions_as_failures():
    summarizer = ArticleSummarizer(_FailingSummarizer())
    articles = [{"id": "1", "title": "Article 1"}]

    result = await summarizer.summarize_all_with_log(articles)

    assert result["success_count"] == 0
    assert result["failure_count"] == 1
    assert result["fallback_count"] == 0


@pytest.mark.asyncio
async def test_summarize_all_with_log_empty_input():
    summarizer = ArticleSummarizer(_FakeSummarizer([]))
    result = await summarizer.summarize_all_with_log([])
    assert result == {"success_count": 0, "failure_count": 0, "fallback_count": 0, "failures": []}


def test_ai_outage_flagged_only_when_no_article_got_an_ai_summary():
    def counts(success, failure, fallback):
        return {"success_count": success, "failure_count": failure, "fallback_count": fallback}

    assert ai_summaries_failed(counts(5, 0, 5))  # retired model: everything fell back
    assert ai_summaries_failed(counts(0, 4, 0))  # every call raised
    assert not ai_summaries_failed(counts(5, 0, 4))  # one real AI summary is enough
    assert not ai_summaries_failed(counts(2, 0, 2))  # too few articles to call it an outage
