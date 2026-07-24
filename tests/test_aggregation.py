"""Tests for the aggregation engine (scoring, dedup, grouping)."""

from datetime import datetime, timedelta, timezone

import pytest

from src.aggregator.engine import AggregationEngine


@pytest.fixture
def engine():
    """Create an AggregationEngine with test interests."""
    return AggregationEngine()


def test_calculate_interest_score_title_match(engine):
    """Keywords in title should get highest weight."""
    score = engine._calculate_interest_score(
        title="New AI breakthrough in machine learning",
        summary="",
        content="",
        ai_categories=[],
        source_categories=[],
        keywords=["ai", "machine learning"],
    )
    assert score >= 0.4  # At least one keyword in title


def test_calculate_interest_score_summary_match(engine):
    """Keywords in summary should get medium weight."""
    score = engine._calculate_interest_score(
        title="Some article",
        summary="This is about machine learning and AI",
        content="",
        ai_categories=[],
        source_categories=[],
        keywords=["machine learning"],
    )
    assert score > 0.2
    assert score < 0.5  # Less than title match


def test_calculate_interest_score_no_match(engine):
    """No matching keywords should return 0."""
    score = engine._calculate_interest_score(
        title="Cooking recipes",
        summary="Delicious pasta",
        content="",
        ai_categories=[],
        source_categories=[],
        keywords=["ai", "machine learning"],
    )
    assert score == 0.0


def test_calculate_interest_score_ai_category_boost(engine):
    """AI categories matching keywords should boost score."""
    score = engine._calculate_interest_score(
        title="Some article",
        summary="",
        content="",
        ai_categories=["artificial intelligence", "tech"],
        source_categories=[],
        keywords=["ai", "tech"],
    )
    assert score > 0.15  # Category boost


def test_calculate_interest_score_capped_at_one(engine):
    """Score should not exceed 1.0."""
    score = engine._calculate_interest_score(
        title="AI machine learning deep learning neural networks",
        summary="AI ML DL NN",
        content="artificial intelligence",
        ai_categories=["ai", "machine learning"],
        source_categories=["tech"],
        keywords=["ai", "machine learning", "deep learning", "neural", "artificial intelligence"],
    )
    assert score <= 1.0


def test_recency_boost_recent(engine):
    """Very recent articles should get a high recency boost."""
    recent = datetime.now(timezone.utc) - timedelta(hours=1)
    boost = engine._recency_boost(recent)
    assert boost > 0.8


def test_recency_boost_old(engine):
    """Very old articles should get a low recency boost."""
    old = datetime.now(timezone.utc) - timedelta(days=30)
    boost = engine._recency_boost(old)
    assert boost < 0.2


def test_recency_boost_none(engine):
    """Articles without dates should get no recency boost."""
    assert engine._recency_boost(None) == 0.0


def test_length_bonus_long(engine):
    """Long articles should get a content length bonus."""
    bonus = engine._length_bonus("x" * 2500)
    assert bonus == 0.20


def test_length_bonus_short(engine):
    """Short articles should get a smaller bonus."""
    bonus = engine._length_bonus("x" * 600)
    assert bonus == 0.10


def test_length_bonus_none(engine):
    """Articles without content should get no bonus."""
    assert engine._length_bonus(None) == 0.0


def test_title_similarity_identical():
    """Identical titles should have high similarity."""
    sim = AggregationEngine._title_similarity(
        "AI Breakthrough in Machine Learning",
        "AI Breakthrough in Machine Learning",
    )
    assert sim >= 0.8


def test_title_similarity_different():
    """Completely different titles should have low similarity."""
    sim = AggregationEngine._title_similarity(
        "AI Breakthrough in Machine Learning",
        "Cooking Recipes for Beginners",
    )
    assert sim < 0.2


def test_title_similarity_short_words():
    """Short words (<=2 chars) should be ignored."""
    sim = AggregationEngine._title_similarity(
        "AI is the future of tech",
        "AI is the future of tech",
    )
    # "is", "of" are 2 chars, "AI" is 2 chars - all filtered out
    # "the" (3), "future" (6), "tech" (4) remain
    assert sim > 0.5


def test_suppress_duplicate_topics(engine):
    """Near-duplicate articles should be suppressed."""
    articles = [
        {"title": "AI Breakthrough in Machine Learning 2024"},
        {"title": "AI Breakthrough in Machine Learning 2025"},
        {"title": "Cooking Recipes for Beginners"},
    ]
    result = engine._suppress_duplicate_topics(articles)
    assert len(result) == 2  # First two are similar, third is different
    assert result[0]["title"] == articles[0]["title"]  # First one kept
    assert result[1]["title"] == articles[2]["title"]  # Different one kept


def test_suppress_duplicate_topics_empty(engine):
    """Empty list should return empty list."""
    assert engine._suppress_duplicate_topics([]) == []


def test_calculate_rank_score(engine):
    """Rank score should combine multiple factors."""
    article = {
        "relevance_score": 0.8,
        "source_trust_weight": 1.0,
        "published_at": datetime.now(timezone.utc),
        "content": "x" * 1500,
    }
    score = engine._calculate_rank_score(article, interest_score=0.6)
    assert 0.0 < score <= 1.0


def test_calculate_rank_score_low_trust(engine):
    """Low trust weight should reduce rank score."""
    article = {
        "relevance_score": 0.8,
        "source_trust_weight": 0.5,
        "published_at": datetime.now(timezone.utc),
        "content": "x" * 1500,
    }
    score = engine._calculate_rank_score(article, interest_score=0.6)
    # Should be roughly half of the normal score
    normal_article = {**article, "source_trust_weight": 1.0}
    normal_score = engine._calculate_rank_score(normal_article, interest_score=0.6)
    assert score < normal_score


def test_build_digest_data(engine):
    """Digest data should be properly structured."""
    grouped = {
        "AI & ML": [
            {
                "id": "1",
                "title": "AI News",
                "url": "https://example.com",
                "ai_summary": "Summary",
                "relevance_score": 0.9,
                "rank_score": 0.85,
                "source_name": "Test Source",
                "author": "Author",
                "published_at": datetime.now(timezone.utc),
                "image_url": None,
            }
        ]
    }
    digests = engine.build_digest_data(grouped, top_n=10)
    assert len(digests) == 1
    assert digests[0]["category"] == "AI & ML"
    assert digests[0]["title"] == "AI & ML News Digest"
    assert len(digests[0]["articles"]) == 1
    assert digests[0]["article_ids"] == ["1"]


def test_build_digest_data_empty(engine):
    """Empty groups should produce no digests."""
    assert engine.build_digest_data({}) == []


def test_match_articles_to_interests_below_threshold(engine):
    """Articles below min relevance score should be skipped."""
    articles = [
        {
            "title": "Test",
            "ai_summary": "",
            "content": "",
            "ai_categories": [],
            "source_categories": [],
            "relevance_score": 0.0,  # Below default threshold of 0.3
            "source_trust_weight": 1.0,
            "published_at": datetime.now(timezone.utc),
        }
    ]
    result = engine.match_articles_to_interests(articles)
    assert len(result) == 0


def _cross_interest_engine() -> AggregationEngine:
    engine = AggregationEngine()
    engine.interests = [
        {"name": "Interest A", "keywords": ["gpt5"], "enabled": True},
        {"name": "Interest B", "keywords": ["msft"], "enabled": True},
    ]
    return engine


def test_cross_interest_duplicate_suppression():
    """Two different articles about the same story, worded differently
    enough to each score best into a *different* interest, should still
    only surface once — not once per interest."""
    engine = _cross_interest_engine()
    articles = [
        {"id": "1", "title": "gpt5 launches today with big updates", "relevance_score": 0.9},
        {"id": "2", "title": "msft launches today with big updates", "relevance_score": 0.9},
    ]
    grouped = engine.match_articles_to_interests(articles)
    kept_ids = [a["id"] for group in grouped.values() for a in group]
    assert len(kept_ids) == 1


def test_cross_interest_keeps_genuinely_different_stories():
    """Unrelated stories that happen to match different interests must
    not be suppressed just because they're processed in the same pass."""
    engine = _cross_interest_engine()
    articles = [
        {"id": "1", "title": "gpt5 launches today with big updates", "relevance_score": 0.9},
        {"id": "2", "title": "msft reports quarterly earnings decline", "relevance_score": 0.9},
    ]
    grouped = engine.match_articles_to_interests(articles)
    kept_ids = {a["id"] for group in grouped.values() for a in group}
    assert kept_ids == {"1", "2"}
