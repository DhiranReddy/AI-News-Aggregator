"""Fetch articles from configured sources and persist new ones."""

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from src.config import config
from src.db.repository import ArticleRepository, SourceRepository
from src.fetchers.article_extractor import ArticleExtractor
from src.fetchers.base import BaseFetcher
from src.fetchers.factory import create_fetcher
from src.fetchers.url_safety import assert_public_http_url
from src.pipeline.blocklist import Blocklist

logger = logging.getLogger(__name__)


class ArticleFetcher:
    """Fetches and stores articles from all healthy sources."""

    def __init__(
        self,
        extractor: ArticleExtractor | None = None,
        blocklist: Blocklist | None = None,
    ):
        self.extractor = extractor
        self.blocklist = blocklist or Blocklist()
        self.semaphore = asyncio.Semaphore(max(1, config.app.max_fetch_concurrency))

    async def fetch_all(self) -> list[dict]:
        """Fetch articles from every enabled and healthy source.

        Returns a flat list of new/updated article dicts.
        """
        result = await self.fetch_all_with_log()
        return result["articles"]

    async def fetch_all_with_log(self) -> dict:
        """Fetch articles with detailed per-source observability.

        Returns::
            {
                "articles": [...],
                "source_results": [{"name", "count", "error", ...}],
                "skipped": [{"title", "reason", "source"}, ...],
            }
        """
        repo = SourceRepository()
        article_repo = ArticleRepository()
        sources = await repo.get_healthy_sources()

        source_results: list[dict] = []
        all_skipped: list[dict] = []

        if not sources:
            logger.info("No healthy sources to fetch from")
            return {"articles": [], "source_results": source_results, "skipped": all_skipped}

        tasks = []
        for source in sources:
            try:
                fetcher = create_fetcher(source.source_type, source.name, source.url)
            except ValueError as e:
                logger.warning("Skipping source '%s': %s", source.name, e)
                source_results.append(
                    {
                        "name": source.name,
                        "count": 0,
                        "error": str(e)[:200],
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    }
                )
                continue
            tasks.append(
                self._fetch_source_limited(
                    fetcher, source, article_repo, source_results, all_skipped
                )
            )

        await asyncio.gather(*tasks, return_exceptions=True)

        # Count all articles after gathering
        all_articles: list[dict] = []
        for sr in source_results:
            if sr.get("articles"):
                all_articles.extend(sr["articles"])

        logger.info("Total new/updated articles fetched: %d", len(all_articles))
        return {
            "articles": all_articles,
            "source_results": [
                {k: v for k, v in sr.items() if k != "articles"} for sr in source_results
            ],
            "skipped": all_skipped,
        }

    async def _fetch_source_limited(
        self,
        fetcher: BaseFetcher,
        source,
        article_repo: ArticleRepository,
        source_results: list[dict],
        all_skipped: list[dict],
    ) -> None:
        """Fetch from a single source while respecting the concurrency limit."""
        async with self.semaphore:
            await self._fetch_source(fetcher, source, article_repo, source_results, all_skipped)

    async def _fetch_source(
        self,
        fetcher: BaseFetcher,
        source,
        article_repo: ArticleRepository,
        source_results: list[dict],
        all_skipped: list[dict],
    ) -> None:
        """Fetch from one source, applying freshness, blocklist, and dedup filters."""
        try:
            items = await fetcher.fetch()
        except Exception as e:  # noqa: BLE001
            logger.error("Failed to fetch from '%s': %s", source.name, e)
            await SourceRepository().record_fetch_result(str(source.id), item_count=0, error=str(e))
            source_results.append(
                {
                    "name": source.name,
                    "count": 0,
                    "error": str(e)[:200],
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "articles": [],
                }
            )
            return

        interval_hours = source.freshness_hours or (config.app.fetch_interval_minutes / 60.0)
        cutoff = datetime.now(timezone.utc) - timedelta(hours=interval_hours)
        require_published_date = (
            source.require_published_date
            if source.require_published_date is not None
            else config.app.require_published_date
        )

        stored_articles: list[dict] = []
        skipped_count = 0

        for item in items:
            try:
                try:
                    await assert_public_http_url(item.url)
                except ValueError as exc:
                    skipped_count += 1
                    all_skipped.append(
                        {
                            "title": item.title[:120],
                            "reason": f"unsafe article URL: {str(exc)[:100]}",
                            "source": source.name,
                        }
                    )
                    continue

                if not self._passes_freshness(item, require_published_date, cutoff):
                    skipped_count += 1
                    all_skipped.append(
                        {
                            "title": item.title[:120],
                            "reason": "outside freshness window",
                            "source": source.name,
                        }
                    )
                    continue

                if self.blocklist.is_blocked(item.title, item.content or ""):
                    logger.debug("Skipped blocked article: %s", item.title)
                    skipped_count += 1
                    all_skipped.append(
                        {
                            "title": item.title[:120],
                            "reason": "blocked keyword",
                            "source": source.name,
                        }
                    )
                    continue

                content = await self._resolve_content(item)

                duplicate = await article_repo.get_duplicate(
                    item.title, item.url, window_hours=config.app.dedup_window_hours
                )
                if duplicate:
                    skipped_count += 1
                    all_skipped.append(
                        {
                            "title": item.title[:120],
                            "reason": "duplicate (title or url match)",
                            "source": source.name,
                        }
                    )
                    continue

                article = await article_repo.upsert_article(
                    source_id=str(source.id),
                    title=item.title,
                    url=item.url,
                    content=content,
                    summary=item.summary,
                    author=item.author,
                    published_at=item.published_at,
                    image_url=item.image_url,
                    extra_data=item.metadata,
                )
                stored_articles.append(
                    {
                        "id": str(article.id),
                        "title": article.title,
                        "url": article.url,
                        "content": article.content,
                        "summary": article.summary,
                        "source_name": source.name,
                        "source_categories": source.categories,
                        "source_trust_weight": source.trust_weight,
                        "published_at": article.published_at,
                    }
                )
            except Exception as e:  # noqa: BLE001
                logger.warning("Failed to store article '%s': %s", item.title, e)
                all_skipped.append(
                    {
                        "title": item.title[:120],
                        "reason": f"store error: {str(e)[:100]}",
                        "source": source.name,
                    }
                )
                continue

        await SourceRepository().record_fetch_result(
            str(source.id), item_count=len(stored_articles), error=None
        )

        source_results.append(
            {
                "name": source.name,
                "count": len(stored_articles),
                "error": None,
                "skipped": skipped_count,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "articles": stored_articles,
            }
        )

    @staticmethod
    def _passes_freshness(item, require_published_date: bool, cutoff) -> bool:
        if item.published_at is None:
            if require_published_date:
                logger.debug("Skipped undated article: %s", item.title)
                return False
            return True
        return item.published_at >= cutoff

    # Below this length, feed-provided "content" is almost certainly just a
    # teaser/description rather than the real article body, so full-text
    # extraction is worth attempting even though `content` is non-empty.
    TEASER_LENGTH_THRESHOLD = 500

    async def _resolve_content(self, item) -> str:
        """Return article content, extracting full text if missing or too thin."""
        content = item.content
        if (not content or len(content) < self.TEASER_LENGTH_THRESHOLD) and self.extractor:
            extracted = await self.extractor.extract(item.url)
            if extracted:
                logger.debug("Extracted full content for: %s", item.title)
                return extracted
        return content
