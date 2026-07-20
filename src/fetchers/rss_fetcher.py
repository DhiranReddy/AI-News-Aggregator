"""Fetcher for RSS/Atom feeds."""

import logging
from datetime import datetime, timezone
from typing import Optional

import feedparser
import httpx
from dateutil import parser as date_parser  # type: ignore[import-untyped]

from src.fetchers.base import BaseFetcher, FetchedItem
from src.fetchers.url_safety import assert_public_http_url
from src.retry import async_retry

logger = logging.getLogger(__name__)


class RSSFetcher(BaseFetcher):
    """Fetch content from RSS/Atom feeds."""

    @async_retry(max_attempts=3, min_wait=2.0, max_wait=20.0)
    async def fetch(self) -> list[FetchedItem]:
        """Parse the RSS feed and return normalized items."""
        try:
            await assert_public_http_url(self.source_url)
            # Redirects are intentionally disabled to avoid public-to-private SSRF redirects.
            async with httpx.AsyncClient(timeout=30.0, follow_redirects=False) as client:
                response = await client.get(
                    self.source_url,
                    headers={
                        "User-Agent": (
                            "AI-News-Aggregator/0.1 "
                            "(compatible; RSS fetcher; +https://example.local)"
                        )
                    },
                )
                response.raise_for_status()
            feed = feedparser.parse(response.content)
        except httpx.TimeoutException:
            logger.error("Timeout fetching RSS feed %s", self.source_url)
            return []
        except httpx.HTTPStatusError as e:
            logger.error("HTTP error fetching RSS feed %s: %s", self.source_url, e)
            return []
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
        # Get title - handle non-string values (feedparser can return None)
        title = entry.get("title")
        if title and not isinstance(title, str):
            title = str(title)
        if not title:
            return None
        title = title.strip()

        # Get link - handle non-string values
        link = entry.get("link")
        if link and not isinstance(link, str):
            link = str(link)
        if not link:
            return None
        link = link.strip()

        # Extract content
        content = None
        if hasattr(entry, "content") and entry.content:
            try:
                content = entry.content[0].get("value", "")
                if content and not isinstance(content, str):
                    content = str(content)
            except Exception:
                content = None
        if not content and hasattr(entry, "description") and entry.description:
            try:
                content = entry.description
                if content and not isinstance(content, str):
                    content = str(content)
            except Exception:
                content = None

        # Extract summary
        summary = entry.get("summary")
        if summary and not isinstance(summary, str):
            summary = str(summary)
        if summary and summary == content:
            summary = None

        # Extract author
        author = None
        if hasattr(entry, "author") and entry.author:
            author = entry.author
            if author and not isinstance(author, str):
                author = str(author)

        # Parse publish date
        published_at = None
        for date_field in ("published_parsed", "updated_parsed", "created_parsed"):
            parsed = entry.get(date_field)
            if parsed:
                try:
                    published_at = datetime(
                        parsed[0],
                        parsed[1],
                        parsed[2],
                        parsed[3],
                        parsed[4],
                        parsed[5],
                        tzinfo=timezone.utc,
                    )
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
                        if published_at.tzinfo is None:
                            published_at = published_at.replace(tzinfo=timezone.utc)
                        else:
                            published_at = published_at.astimezone(timezone.utc)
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

        if not image_url and hasattr(entry, "media_thumbnail") and entry.media_thumbnail:
            image_url = entry.media_thumbnail[0].get("url")

        if not image_url and hasattr(entry, "links"):
            for link_obj in entry.links:
                if "image" in link_obj.get("type", ""):
                    image_url = link_obj.get("href")
                    break

        metadata = {
            "source_name": self.source_name,
        }

        return FetchedItem(
            title=title,
            url=link,
            content=content.strip() if content else None,
            summary=summary.strip() if summary else None,
            author=author,
            published_at=published_at,
            image_url=image_url,
            metadata=metadata,
        )
