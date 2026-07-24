"""Fetcher for web scraping sources using HTTP + HTML parsing."""

import logging
from datetime import datetime, timezone

import httpx
from bs4 import BeautifulSoup

from src.fetchers.base import BaseFetcher, FetchedItem
from src.fetchers.url_safety import assert_public_http_url
from src.retry import async_retry

logger = logging.getLogger(__name__)


class WebFetcher(BaseFetcher):
    """Fetch content from websites by scraping with BeautifulSoup."""

    @async_retry(max_attempts=3, min_wait=2.0, max_wait=20.0)
    async def fetch(self) -> list[FetchedItem]:
        """Fetch the webpage, extract article links, and return normalized items."""
        try:
            await assert_public_http_url(self.source_url)
            # A public source could otherwise redirect into a private network.
            async with httpx.AsyncClient(timeout=30.0, follow_redirects=False) as client:
                response = await client.get(
                    self.source_url,
                    headers={
                        "User-Agent": (
                            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                            "AppleWebKit/537.36 (KHTML, like Gecko) "
                            "Chrome/120.0.0.0 Safari/537.36"
                        )
                    },
                )
                response.raise_for_status()
        except httpx.TimeoutException:
            logger.error("Timeout fetching web source %s", self.source_url)
            return []
        except httpx.HTTPStatusError as e:
            logger.error("HTTP error fetching web source %s: %s", self.source_url, e)
            return []
        except Exception as e:
            logger.error("Failed to fetch web source %s: %s", self.source_url, e)
            return []

        soup = BeautifulSoup(response.text, "html.parser")
        items: list[FetchedItem] = []

        # Try to find articles by common HTML patterns
        articles = self._find_articles(soup)
        for article in articles[:30]:  # Limit to 30 items
            try:
                item = self._parse_article(article)
                if item:
                    items.append(item)
            except Exception as e:
                logger.warning("Failed to parse article from %s: %s", self.source_name, e)
                continue

        logger.info("Fetched %d items from web source '%s'", len(items), self.source_name)
        return items

    def _find_articles(self, soup: BeautifulSoup) -> list:
        """Find article elements in the page HTML."""
        articles: list[object] = []

        # Try common article containers
        selectors = [
            "article",
            "[class*='post']",
            "[class*='entry']",
            "[class*='article']",
            "[class*='story']",
            "li[class*='item']",
            "div[class*='card']",
        ]

        for selector in selectors:
            found = soup.select(selector)
            if found:
                articles.extend(found)

        # Deduplicate by keeping order
        seen = set()
        unique = []
        for a in articles:
            h = hash(str(a)[:200])
            if h not in seen:
                seen.add(h)
                unique.append(a)

        return unique or [soup]  # Fallback to whole page

    @staticmethod
    def _select_one(el, *selectors):
        """Try several CSS selectors and return the first match, else None."""
        for sel in selectors:
            found = el.select_one(sel)
            if found:
                return found
        return None

    def _parse_article(self, article) -> FetchedItem:
        """Extract data from an article HTML element."""
        # Find title (tag names via find(), CSS selectors via select_one())
        title_el = (
            article.find("h1")
            or article.find("h2")
            or article.find("h3")
            or article.find("h4")
            or self._select_one(
                article,
                "[class*='title']",
                "[class*='headline']",
            )
            or article.find("a")
        )
        title = title_el.get_text(strip=True) if title_el else ""

        if not title or len(title) < 4:
            # Titles under 4 chars are almost always nav/button labels
            # ("Home", "Tags") picked up by the broad selectors below,
            # not real article headlines.
            raise ValueError("No title found")

        # Find link
        link_el = article.find("a", href=True)
        if not link_el and title_el and title_el.name == "a" and title_el.get("href"):
            link_el = title_el
        url = ""
        if link_el and link_el.get("href"):
            url = link_el["href"]
            # Handle relative URLs
            if url.startswith("/"):
                from urllib.parse import urlparse

                parsed = urlparse(self.source_url)
                url = f"{parsed.scheme}://{parsed.netloc}{url}"

        # Find description/summary
        desc_el = self._select_one(
            article,
            "[class*='description']",
            "[class*='summary']",
            "[class*='excerpt']",
        ) or article.find("p")
        summary = desc_el.get_text(strip=True) if desc_el else None

        # Find image
        img_el = article.find("img", src=True)
        image_url = img_el["src"] if img_el else None
        if image_url and image_url.startswith("/"):
            from urllib.parse import urlparse

            parsed = urlparse(self.source_url)
            image_url = f"{parsed.scheme}://{parsed.netloc}{image_url}"

        # Find time/date
        time_el = article.find("time")
        published_at = None
        if time_el and time_el.get("datetime"):
            try:
                published_at = datetime.fromisoformat(time_el["datetime"])
                if published_at.tzinfo is None:
                    published_at = published_at.replace(tzinfo=timezone.utc)
                else:
                    published_at = published_at.astimezone(timezone.utc)
            except Exception:
                pass

        # Find author (rel attribute must be passed as a dict, not CSS selector)
        author_el = self._select_one(article, "[class*='author']") or article.find(
            "a", rel="author"
        )
        author = author_el.get_text(strip=True) if author_el else None

        metadata = {
            "source_name": self.source_name,
        }

        if not url:
            # Falling back to the page URL would let every article-less
            # element matched by the broad selectors above silently become
            # a "story" that all point at the same non-article homepage.
            raise ValueError("No article link found")

        return FetchedItem(
            title=title.strip(),
            url=url.strip(),
            summary=summary.strip() if summary else None,
            author=author,
            published_at=published_at,
            image_url=image_url,
            metadata=metadata,
        )
