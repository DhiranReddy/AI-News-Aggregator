"""Focused tests for RSS feed parsing logic."""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import feedparser
import pytest

from src.fetchers.rss_fetcher import RSSFetcher


class TestRSSParser:
    """Test the RSS feed entry parsing (does not rely on network)."""

    def _make_fetcher(self) -> RSSFetcher:
        return RSSFetcher("Test Source", "https://example.com/feed.xml")

    def _parse_entry(self, entry_dict: dict):
        """Helper: call _parse_entry with a feedparser-like dict."""
        fetcher = self._make_fetcher()
        # Build a feedparser entry object from the dict
        entry = feedparser.FeedParserDict(entry_dict)
        return fetcher._parse_entry(entry)

    # ── title handling ────────────────────────────────────────

    def test_missing_title_returns_none(self):
        assert self._parse_entry({}) is None

    def test_empty_title_returns_none(self):
        assert self._parse_entry({"title": ""}) is None

    def test_valid_title(self):
        item = self._parse_entry({"title": "Hello World", "link": "https://example.com/1"})
        assert item is not None
        assert item.title == "Hello World"

    def test_title_whitespace_stripped(self):
        item = self._parse_entry({"title": "  Spaced Title  ", "link": "https://example.com/2"})
        assert item is not None
        assert item.title == "Spaced Title"

    # ── URL handling ──────────────────────────────────────────

    def test_missing_link_returns_none(self):
        assert self._parse_entry({"title": "No Link"}) is None

    def test_link_present(self):
        item = self._parse_entry({"title": "A", "link": "https://example.com/a"})
        assert item is not None
        assert item.url == "https://example.com/a"

    def test_link_whitespace_stripped(self):
        item = self._parse_entry({"title": "B", "link": "  https://example.com/b  "})
        assert item is not None
        assert item.url == "https://example.com/b"

    # ── publish date parsing ──────────────────────────────────

    def test_published_parsed_used(self):
        """published_parsed (time.struct_time) should be preferred."""
        from time import struct_time

        now = datetime.now(timezone.utc)
        yday = now.timetuple().tm_yday
        parsed_tuple = struct_time(
            (
                now.year,
                now.month,
                now.day,
                now.hour,
                now.minute,
                now.second,
                now.weekday(),
                yday,
                now.tzname() is not None and -1 or 0,
            )
        )
        entry = {
            "title": "Date Test",
            "link": "https://example.com/date",
            "published_parsed": parsed_tuple,
        }
        item = self._parse_entry(entry)
        assert item is not None
        assert item.published_at is not None
        assert item.published_at.year == now.year
        assert item.published_at.month == now.month

    def test_string_date_parsed_with_dateutil(self):
        """Fallback to string-parsed date when parsed_* is unavailable."""
        entry = {
            "title": "String Date",
            "link": "https://example.com/str-date",
            "published": "Mon, 15 Jan 2024 10:00:00 +0000",
        }
        item = self._parse_entry(entry)
        assert item is not None
        assert item.published_at is not None
        assert item.published_at.year == 2024
        assert item.published_at.tzinfo is not None

    def test_no_date_returns_none(self):
        """Articles without any date field should still be returned with None date."""
        entry = {"title": "No Date", "link": "https://example.com/no-date"}
        item = self._parse_entry(entry)
        assert item is not None
        assert item.published_at is None

    # ── content extraction ────────────────────────────────────

    def test_content_extracted(self):
        entry = {
            "title": "Content Test",
            "link": "https://example.com/content",
            "content": [{"value": "This is the full article content."}],
        }
        item = self._parse_entry(entry)
        assert item is not None
        assert item.content == "This is the full article content."

    def test_description_as_fallback(self):
        """When content is missing, description should be used."""
        entry = {
            "title": "Desc Fallback",
            "link": "https://example.com/desc",
            "description": "Description text here.",
        }
        item = self._parse_entry(entry)
        assert item is not None
        assert item.content == "Description text here."

    # ── author ────────────────────────────────────────────────

    def test_author_extracted(self):
        entry = {
            "title": "Author Test",
            "link": "https://example.com/author",
            "author": "John Doe",
        }
        item = self._parse_entry(entry)
        assert item is not None
        assert item.author == "John Doe"

    # ── image extraction ──────────────────────────────────────

    def test_media_content_image(self):
        entry = {
            "title": "Image Test",
            "link": "https://example.com/img",
            "media_content": [{"url": "https://example.com/pic.jpg", "medium": "image"}],
        }
        item = self._parse_entry(entry)
        assert item is not None
        assert item.image_url == "https://example.com/pic.jpg"

    def test_media_thumbnail_fallback(self):
        entry = {
            "title": "Thumb Test",
            "link": "https://example.com/thumb",
            "media_thumbnail": [{"url": "https://example.com/thumb.jpg"}],
        }
        item = self._parse_entry(entry)
        assert item is not None
        assert item.image_url == "https://example.com/thumb.jpg"


@pytest.mark.asyncio
class TestRSSFetchFailure:
    """Test error handling when the HTTP request fails."""

    @patch("src.fetchers.url_safety.assert_public_http_url", new=AsyncMock())
    @patch("src.fetchers.rss_fetcher.httpx.AsyncClient")
    async def test_fetch_raises_on_http_error(self, mock_client_class):
        # Must propagate: the fetch stage turns it into source health. Swallowing
        # it made dead feeds (404, 401) look like "no new items" for months.
        mock_client = AsyncMock()
        mock_client_class.return_value.__aenter__.return_value = mock_client
        mock_client.get.side_effect = RuntimeError("Connection error")

        fetcher = RSSFetcher("Broken Source", "https://example.com/broken")
        with pytest.raises(RuntimeError):
            await fetcher.fetch()

    @patch("src.fetchers.url_safety.assert_public_http_url", new=AsyncMock())
    @patch("src.fetchers.rss_fetcher.httpx.AsyncClient")
    async def test_fetch_returns_empty_on_bad_xml(self, mock_client_class):
        mock_response = MagicMock()
        mock_response.content = b"not xml at all"
        mock_response.is_redirect = False
        mock_response.raise_for_status.return_value = None

        mock_client = AsyncMock()
        mock_client_class.return_value.__aenter__.return_value = mock_client
        mock_client.get.return_value = mock_response

        fetcher = RSSFetcher("Bad XML", "https://example.com/bad")
        items = await fetcher.fetch()
        assert items == []
