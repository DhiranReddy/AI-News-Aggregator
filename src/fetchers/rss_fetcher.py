"""Fetcher for RSS/Atom feeds."""

import logging
from datetime import datetime, timezone
from typing import Optional

import feedparser
from dateutil import parser as date_parser

from src.fetchers.base import BaseFetcher, FetchedItem

logger = logging.getLogger(__name__)


class RSSFetcher(BaseFetcher):
    """Fetch content from RSS/Atom feeds."""

    async def fetch(self) -> list[FetchedItem]:
        """Parse the RSS feed and return normalized items."""
        try:
            feed = feedparser.parse(self.source_url)
        except Exception as e:
            logger.error("Failed to parse RSS feed %s: %s", self.source_url, e)
            return []

        items: list[FetchedItem] = []
        for entry in feed.entries[:50]:  # Limit to 50 entries per fetch
            try:
                item = self._parse_entry(entry)
                if item:
                    items.append(item)
            except Exception as e:
                logger.warning("Failed to parse RSS entry from %s: %s", self.source_name, e)
                continue

        logger.info("Fetched %d items from RSS feed '%s'", len(items), self.source_name)
        return items

    def _parse_entry(self, entry: dict) -> Optional[FetchedItem]:
        """Parse a single RSS entry into a FetchedItem."""
        title = entry.get("title", "")
        if not title:
            return None

        link = entry.get("link", "")
        if not link:
            return None

        # Extract content
        content = None
        if hasattr(entry, "content") and entry.content:
            content = entry.content[0].get("value", "")
        elif hasattr(entry, "description") and entry.description:
            content = entry.description

        # Extract summary
        summary = entry.get("summary")
        if summary and summary == content:
            summary = None

        # Extract author
        author = None
        if hasattr(entry, "author") and entry.author:
            author = entry.author

        # Parse publish date
        published_at = None
        for date_field in ("published_parsed", "updated_parsed", "created_parsed"):
            parsed = entry.get(date_field)
            if parsed:
                try:
                    published_at = datetime(*parsed[:6], tzinfo=timezone.utc)
                    break
                except Exception:
                    pass

        if not published_at:
            # Try string-based parsing
            for date_field in ("published", "updated", "created"):
                date_str = entry.get(date_field)
                if date_str:
                    try:
                        published_at = date_parser.parse(date_str)
                        break
                    except Exception:
                        pass

        # Extract image URL
        image_url = None
        if hasattr(entry, "media_content") and entry.media_content:
            for media in entry.media_content:
                if media.get("medium") == "image" or "image" in media.get("type", ""):
                    image_url = media.get("url")
                    break

        # Try to get image from media_thumbnail
        if not image_url and hasattr(entry, "media_thumbnail") and entry.media_thumbnail:
            image_url = entry.media_thumbnail[0].get("url")

        # Try to get image from links
        if not image_url and hasattr(entry, "links"):
            for link in entry.links:
                if "image" in link.get("type", ""):
                    image_url = link.get("href")
                    break

        metadata = {
            "source_name": self.source_name,
        }

        return FetchedItem(
            title=title.strip() if title else "",
            url=link.strip() if link else "",
            content=content.strip() if content else None,
            summary=summary.strip() if summary else None,
            author=author,
            published_at=published_at,
            image_url=image_url,
            metadata=metadata,
        )
