"""Tests for the quality evaluation module."""

import pytest
from datetime import datetime, timezone

from src.evaluation import QualityEvaluator


@pytest.mark.asyncio
async def test_sample_articles_returns_list():
    """Just verify the method signature and that it returns a list."""
    evaluator = QualityEvaluator()
    result = await evaluator.sample_articles(limit=5)
    assert isinstance(result, list)
    # May be empty if no articles exist, but should always be a list


@pytest.mark.asyncio
async def test_user_interest_coverage_returns_dict():
    """Verify interest coverage method returns a well-formed dict."""
    evaluator = QualityEvaluator()
    result = await evaluator.user_interest_coverage()
    assert isinstance(result, dict)
    assert "total_articles_sampled" in result
    assert "articles_per_interest" in result


@pytest.mark.asyncio
async def test_digest_grouping_quality_returns_dict():
    """Verify digest quality method returns a well-formed dict."""
    evaluator = QualityEvaluator()
    result = await evaluator.check_digest_grouping_quality(max_digests=5)
    assert isinstance(result, dict)
    assert "digests_evaluated" in result
    assert "average_coherence" in result


@pytest.mark.asyncio
async def test_near_duplicates_returns_list():
    """Verify near-duplicate finder returns a list."""
    evaluator = QualityEvaluator()
    result = await evaluator.find_near_duplicates(limit=50)
    assert isinstance(result, list)


@pytest.mark.asyncio
async def test_full_report_returns_summary():
    """Verify full report contains summary section."""
    evaluator = QualityEvaluator()
    result = await evaluator.full_report()
    assert isinstance(result, dict)
    assert "summary" in result
    assert "interest_coverage" in result
    assert "digest_quality" in result
    assert "sample_articles" in result


@pytest.mark.asyncio
async def test_check_expected_topics():
    """Test expected topics checking method."""
    evaluator = QualityEvaluator()
    result = await evaluator.check_expected_topics(
        expected_keywords=["ai", "machine learning", "tech"],
        sample_size=20,
    )
    assert isinstance(result, dict)
    assert "total_articles" in result
    assert "coverage_ratio" in result
    assert 0 <= result["coverage_ratio"] <= 1