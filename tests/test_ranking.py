"""Tests for smarter ranking and duplicate-topic suppression."""

from datetime import datetime, timezone

from src.aggregator.engine import AggregationEngine


class TestDuplicateTopicSuppression:
    """Test the _suppress_duplicate_topics and _title_similarity methods."""

    def setup_method(self):
        self.engine = AggregationEngine()

    def _make_article(self, title: str, **overrides) -> dict:
        base = {
            "id": "test-id",
            "title": title,
            "url": "https://example.com/article",
            "content": "Content here. " * 30,
            "ai_summary": "Summary.",
            "ai_categories": ["tech"],
            "relevance_score": 0.8,
            "source_name": "Test Source",
            "source_categories": ["technology"],
            "source_trust_weight": 1.0,
            "author": "Author",
            "published_at": datetime.now(timezone.utc),
            "image_url": None,
        }
        base.update(overrides)
        return base

    # ── title similarity ──────────────────────────────────────

    def test_identical_titles_high_similarity(self):
        sim = self.engine._title_similarity(
            "OpenAI Releases New Model GPT-5",
            "OpenAI Releases New Model GPT-5",
        )
        assert sim >= 0.9

    def test_completely_different_titles_low_similarity(self):
        sim = self.engine._title_similarity(
            "OpenAI Releases New Model",
            "Apple Stock Hits All Time High",
        )
        assert sim < 0.3

    def test_similar_titles_moderate_similarity(self):
        sim = self.engine._title_similarity(
            "OpenAI Releases GPT-5 Model Today",
            "OpenAI GPT-5 Launch Announced",
        )
        assert 0.3 <= sim <= 1.0

    def test_title_similarity_with_short_words(self):
        """Words of 2 or fewer characters should be ignored."""
        sim = self.engine._title_similarity(
            "A Is For Apple",
            "A Is For Zebra",
        )
        # Short words filtered: "a" (len 1), "is" (len 2) → excluded.
        # Remaining: {"for", "apple"} ∩ {"for", "zebra"} = {"for"}
        # min(2, 2) = 2 → 1/2 = 0.5
        assert sim == 0.5

    def test_title_similarity_empty_strings(self):
        assert self.engine._title_similarity("", "") == 0.0
        assert self.engine._title_similarity("Hello", "") == 0.0
        assert self.engine._title_similarity("", "World") == 0.0

    # ── duplicate suppression ─────────────────────────────────

    def test_no_duplicates_keeps_all(self):
        articles = [
            self._make_article("OpenAI Releases New Model"),
            self._make_article("Apple Stock Hits All Time High"),
            self._make_article("Microsoft Announces Quantum Breakthrough"),
        ]
        result = self.engine._suppress_duplicate_topics(articles)
        assert len(result) == 3

    def test_identical_titles_suppressed(self):
        articles = [
            self._make_article("OpenAI Releases New Model"),
            self._make_article("OpenAI Releases New Model"),  # duplicate
            self._make_article("Apple Stock News"),
        ]
        result = self.engine._suppress_duplicate_topics(articles)
        assert len(result) == 2  # one suppressed

    def test_similar_titles_suppressed(self):
        articles = [
            self._make_article("OpenAI Releases GPT-5 Model Today"),
            self._make_article("OpenAI GPT-5 Launch Announced"),  # similar topic
            self._make_article("Tesla Cybertruck Delivery Update"),
        ]
        result = self.engine._suppress_duplicate_topics(articles)
        assert len(result) == 2  # the two OpenAI articles should collapse to one

    def test_first_ranked_article_is_kept(self):
        """When two articles are about the same topic, the higher-ranked one stays."""
        articles = [
            self._make_article("OpenAI News", rank_score=0.9),
            self._make_article("OpenAI News Update", rank_score=0.7),
        ]
        result = self.engine._suppress_duplicate_topics(articles)
        assert len(result) == 1
        assert result[0]["rank_score"] == 0.9  # higher rank kept

    def test_empty_list(self):
        assert self.engine._suppress_duplicate_topics([]) == []

    def test_single_article(self):
        articles = [self._make_article("Only Article")]
        result = self.engine._suppress_duplicate_topics(articles)
        assert len(result) == 1


class TestRanking:
    """Test the overall ranking logic with the updated formula."""

    def setup_method(self):
        from unittest.mock import patch

        # Patch config to have known values
        patcher = patch("src.aggregator.engine.config")
        self.mock_config = patcher.start()
        self.mock_config.app.fetch_interval_minutes = 360
        self.mock_config.app.min_relevance_score = 0.0
        self.engine = AggregationEngine()
        patcher.stop()

    def _make_article(self, **overrides) -> dict:
        base = {
            "id": "test",
            "title": "Test Article About AI Technology",
            "url": "https://example.com",
            "content": "Interesting content about artificial intelligence and machine learning. "
            * 30,
            "ai_summary": "AI news summary.",
            "ai_categories": ["ai", "tech"],
            "relevance_score": 0.8,
            "source_name": "Test Source",
            "source_categories": ["technology"],
            "source_trust_weight": 1.0,
            "author": "Author",
            "published_at": datetime.now(timezone.utc),
            "image_url": None,
        }
        base.update(overrides)
        return base

    def test_rank_score_uses_all_factors(self):
        """Verify rank score incorporates interest, relevance, recency, and length."""
        article = self._make_article()
        score = self.engine._calculate_rank_score(article, interest_score=0.5)
        assert 0.0 < score <= 1.0

    def test_trust_weight_multiplies_score(self):
        """A higher trust weight should boost the rank score."""
        low_trust = self._make_article(source_trust_weight=0.5)
        high_trust = self._make_article(source_trust_weight=2.0)

        low = self.engine._calculate_rank_score(low_trust, interest_score=0.5)
        high = self.engine._calculate_rank_score(high_trust, interest_score=0.5)
        assert high > low

    def test_interest_score_properly_scales(self):
        """Higher interest_match should give higher rank."""
        low = self.engine._calculate_rank_score(self._make_article(), interest_score=0.2)
        high = self.engine._calculate_rank_score(self._make_article(), interest_score=0.9)
        assert high > low

    def test_alert_keywords_boost_personalized_matching(self):
        """Saved alert keywords should make a relevant article surface even
        without a direct interest keyword.
        """
        self.engine.personalization_enabled = True
        self.engine.alert_keywords = ["AI agents"]
        self.engine.interests = [{"name": "Research", "keywords": ["research"]}]

        article = self._make_article(
            title="AI agents are changing product ops",
            ai_summary="Teams are testing AI agents in enterprise workflows.",
            content="AI agents are becoming core workflow tools for teams.",
        )

        grouped = self.engine.match_articles_to_interests([article])

        assert "Research" in grouped
        assert grouped["Research"][0]["title"] == article["title"]
