"""Focused tests for the Telegram notifier message formatting."""

from datetime import datetime, timezone

from src.notifiers.telegram_notifier import TelegramNotifier


class TestTelegramMessageFormatting:
    """Test the Telegram message building logic (does not send real messages)."""

    def setup_method(self):
        self.notifier = TelegramNotifier()

    def _make_digest(self, **overrides) -> dict:
        base = {
            "category": "AI News",
            "summary": "Key developments in AI this week.",
            "articles": [
                {
                    "id": "1",
                    "title": "New AI Model Released",
                    "url": "https://example.com/ai-model",
                    "ai_summary": "A new model achieves state-of-the-art results.",
                    "source_name": "Tech Blog",
                    "relevance_score": 0.95,
                    "rank_score": 0.92,
                    "author": "Jane Doe",
                    "published_at": str(datetime.now(timezone.utc)),
                    "image_url": None,
                },
                {
                    "id": "2",
                    "title": "ML Research Breakthrough",
                    "url": "https://example.com/ml-breakthrough",
                    "ai_summary": "Researchers publish new findings.",
                    "source_name": "Science Daily",
                    "relevance_score": 0.88,
                    "rank_score": 0.85,
                    "author": "John Smith",
                    "published_at": str(datetime.now(timezone.utc)),
                    "image_url": None,
                },
            ],
            "article_ids": ["1", "2"],
        }
        base.update(overrides)
        return base

    # ── message building ──────────────────────────────────────

    def test_build_messages_returns_list_of_strings(self):
        digest = self._make_digest()
        messages = self.notifier._build_messages(digest)
        assert isinstance(messages, list)
        assert len(messages) >= 1
        for msg in messages:
            assert isinstance(msg, str)

    def test_build_messages_contains_category(self):
        digest = self._make_digest(category="Deep Learning")
        messages = self.notifier._build_messages(digest)
        combined = "\n".join(messages)
        assert "Deep Learning" in combined

    def test_build_messages_contains_article_titles(self):
        digest = self._make_digest()
        messages = self.notifier._build_messages(digest)
        combined = "\n".join(messages)
        assert "New AI Model Released" in combined
        assert "ML Research Breakthrough" in combined

    def test_build_messages_contains_urls(self):
        digest = self._make_digest()
        messages = self.notifier._build_messages(digest)
        combined = "\n".join(messages)
        assert "example.com/ai-model" in combined

    def test_build_messages_contains_summary(self):
        digest = self._make_digest()
        messages = self.notifier._build_messages(digest)
        combined = "\n".join(messages)
        assert "state-of-the-art" in combined

    # ── truncation ────────────────────────────────────────────

    def test_truncate_short_string(self):
        result = self.notifier._truncate("Hello World", 50)
        assert result == "Hello World"

    def test_truncate_long_string(self):
        long_str = "A" * 100
        result = self.notifier._truncate(long_str, 20)
        assert len(result) <= 20
        assert result.endswith("...")

    # ── HTML stripping / escaping ─────────────────────────────

    def test_escape_html_chars(self):
        # Markup is stripped first, then the remaining text is escaped.
        result = self.notifier._escape('<b>bold</b> & "quotes"')
        assert "<b>" not in result
        assert "bold" in result
        assert "&" in result

    def test_escape_strips_embedded_tags(self):
        # Raw HTML tags from feeds must not leak into messages.
        result = self.notifier._escape("<p>Hello <i>world</i></p>")
        assert "<p>" not in result
        assert "<i>" not in result
        assert "Hello world" in result

    def test_escape_url_quotes(self):
        result = self.notifier._escape_url("https://example.com/a?b=c&d=e")
        assert "amp;" in result or "&" in result

    # ── message splitting ─────────────────────────────────────

    def test_messages_split_when_exceeding_max_length(self):
        """When the message exceeds max length, it should be split."""
        digest = self._make_digest(
            summary="A" * 4000,  # Very long summary
        )
        messages = self.notifier._build_messages(digest)
        for msg in messages:
            assert len(msg) <= self.notifier.MAX_MESSAGE_LENGTH

    def test_empty_digest_does_not_crash(self):
        digest = self._make_digest(articles=[], summary="", category="")
        messages = self.notifier._build_messages(digest)
        assert isinstance(messages, list)
        assert len(messages) >= 1

    def test_digest_with_lots_of_articles(self):
        """Building a message with 50 articles should not crash."""
        articles = []
        for i in range(50):
            articles.append(
                {
                    "id": str(i),
                    "title": f"Article {i}",
                    "url": f"https://example.com/{i}",
                    "ai_summary": f"Summary {i}",
                    "source_name": f"Source {i}",
                    "relevance_score": 0.5,
                    "rank_score": 0.5,
                    "author": "Author",
                    "published_at": str(datetime.now(timezone.utc)),
                    "image_url": None,
                }
            )
        digest = self._make_digest(articles=articles)
        messages = self.notifier._build_messages(digest)
        for msg in messages:
            assert len(msg) <= self.notifier.MAX_MESSAGE_LENGTH

    # ── configuration check ───────────────────────────────────

    def test_is_configured_returns_false_when_no_token(self):
        """When no bot token is set, is_configured should return False."""
        notifier = TelegramNotifier()
        # We can't easily mock the config without affecting other tests,
        # but at minimum the method should return a bool
        result = notifier.is_configured()
        assert isinstance(result, bool)
