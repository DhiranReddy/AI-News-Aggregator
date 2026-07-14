"""Tests for aggregation freshness using published_at."""

from datetime import datetime, timedelta, timezone

from src.aggregator.engine import AggregationEngine


class TestFreshnessViaPublishedAt:
    """Verify that the engine uses published_at correctly for recency boosts and filtering."""

    def setup_method(self):
        self.engine = AggregationEngine()

    def _make_article(
        self, published_at: datetime | None, relevance: float = 0.8, **overrides
    ) -> dict:
        base = {
            "id": "123",
            "title": "Test Article Title",
            "url": "https://example.com/article",
            "content": "Some interesting content for testing purposes. " * 20,
            "ai_summary": "A summary of the article.",
            "ai_categories": ["ai", "tech"],
            "relevance_score": relevance,
            "source_name": "Test Source",
            "source_categories": ["technology"],
            "source_trust_weight": 1.0,
            "author": "Test Author",
            "published_at": published_at,
            "image_url": None,
        }
        base.update(overrides)
        return base

    # ── recency boost ─────────────────────────────────────────

    def test_recency_boost_returns_zero_for_no_date(self):
        """Articles without a published_at should get no recency boost."""
        boost = self.engine._recency_boost(None)
        assert boost == 0.0

    def test_recency_boost_returns_zero_for_invalid_string(self):
        """Invalid date strings should not crash and return 0."""
        boost = self.engine._recency_boost("not-a-date")
        assert boost == 0.0

    def test_recency_boost_fresh_article(self):
        """A very fresh article should get close to maximum recency boost."""
        now = datetime.now(timezone.utc)
        boost = self.engine._recency_boost(now)
        assert boost > 0.95

    def test_recency_boost_old_article(self):
        """An article older than the fetch window should get nearly zero boost."""
        age = timedelta(
            hours=max(
                1.0,
                self.engine._recency_boost.__globals__.get("config").app.fetch_interval_minutes
                / 60.0
                * 2,
            )
        )
        very_old = datetime.now(timezone.utc) - age
        boost = self.engine._recency_boost(very_old)
        assert boost <= 0.5  # at least half decayed

    def test_recency_boost_with_timezone_naive_datetime(self):
        """Naive datetimes should be treated as UTC."""
        naive = datetime.now()  # no tzinfo
        boost = self.engine._recency_boost(naive)
        # Very close to present, so high boost
        assert boost > 0.9

    # ── rank score uses published_at ──────────────────────────

    def test_rank_score_boosted_by_freshness(self):
        """Fresher articles should have a higher rank score."""
        fresh = self._make_article(datetime.now(timezone.utc), relevance=0.5)
        old = self._make_article(
            datetime.now(timezone.utc) - timedelta(hours=48),
            relevance=0.5,
        )

        fresh_score = self.engine._calculate_rank_score(fresh, interest_score=0.5)
        old_score = self.engine._calculate_rank_score(old, interest_score=0.5)
        assert fresh_score > old_score

    # ── length bonus ──────────────────────────────────────────

    def test_length_bonus_no_content(self):
        assert self.engine._length_bonus(None) == 0.0
        assert self.engine._length_bonus("") == 0.0

    def test_length_bonus_short_content(self):
        assert self.engine._length_bonus("short") == 0.0

    def test_length_bonus_medium_content(self):
        # "a " * 150 = 300 chars → between 200 and 500 → 0.05
        assert self.engine._length_bonus("a " * 150) == 0.05

    def test_length_bonus_long_content(self):
        # "a " * 600 = 1200 chars → between 1000 and 2000 → 0.15
        assert self.engine._length_bonus("a " * 600) == 0.15

    def test_rank_score_with_length_bonus(self):
        """Articles with more content should rank higher, all else equal."""
        short = self._make_article(datetime.now(timezone.utc), content="Short", title="A")
        long = self._make_article(datetime.now(timezone.utc), content="Word " * 600, title="B")
        short_score = self.engine._calculate_rank_score(short, interest_score=0.5)
        long_score = self.engine._calculate_rank_score(long, interest_score=0.5)
        # Content-rich article should rank higher when other factors are equal
        assert long_score > short_score
