"""Fetch articles from configured sources and persist new ones."""

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from src.config import config
from src.db.repository import ArticleRepository, SourceRepository
from src.fetchers.article_extractor import ArticleExtractor
from src.fetchers.base import BaseFetcher
from src.fetchers.factory import create_fetcher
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
        """Fetch articles from every enabled and healthy source."""
        repo = SourceRepository()
        article_repo = ArticleRepository()
        sources = await repo.get_healthy_sources()

        if not sources:
            logger.info("No healthy sources to fetch from")
            return []

        tasks = []
        for source in sources:
            try:
                fetcher = create_fetcher(source.source_type, source.name, source.url)
            except ValueError as e:
                logger.warning("Skipping source '%s': %s", source.name, e)
                continue
            tasks.append(self._fetch_source_limited(fetcher, source, article_repo))

        results = await asyncio.gather(*tasks, return_exceptions=True)

        all_articles: list[dict] = []
        for result in results:
            if isinstance(result, Exception):
                logger.error("Fetch error: %s", result)
            elif result:
                all_articles.extend(result)

        logger.info("Total new/updated articles fetched: %d", len(all_articles))
        return all_articles

    async def _fetch_source_limited(
        self, fetcher: BaseFetcher, source, article_repo: ArticleRepository
    ) -> list[dict]:
        """Fetch from a single source while respecting the concurrency limit."""
        async with self.semaphore:
            return await self._fetch_source(fetcher, source, article_repo)

    async def _fetch_source(
        self, fetcher: BaseFetcher, source, article_repo: ArticleRepository
    ) -> list[dict]:
        """Fetch from one source, applying freshness, blocklist, and dedup filters."""
        try:
            items = await fetcher.fetch()
        except Exception as e:  # noqa: BLE001
            logger.error("Failed to fetch from '%s': %s", source.name, e)
            await SourceRepository().record_fetch_result(str(source.id), item_count=0, error=str(e))
            return []

        interval_hours = source.freshness_hours or (config.app.fetch_interval_minutes / 60.0)
        cutoff = datetime.now(timezone.utc) - timedelta(hours=interval_hours)
        require_published_date = (
            source.require_published_date
            if source.require_published_date is not None
            else config.app.require_published_date
        )

        stored_articles: list[dict] = []
        for item in items:
            try:
                if not self._passes_freshness(item, require_published_date, cutoff):
                    continue

                if self.blocklist.is_blocked(item.title, item.content or ""):
                    logger.debug("Skipped blocked article: %s", item.title)
                    continue

                content = await self._resolve_content(item)

                if await article_repo.get_duplicate(
                    item.title, item.url, window_hours=config.app.dedup_window_hours
                ):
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
                continue

        await SourceRepository().record_fetch_result(
            str(source.id), item_count=len(stored_articles), error=None
        )
        return stored_articles

    @staticmethod
    def _passes_freshness(item, require_published_date: bool, cutoff) -> bool:
        if item.published_at is None:
            if require_published_date:
                logger.debug("Skipped undated article: %s", item.title)
                return False
            return True
        return item.published_at >= cutoff

    async def _resolve_content(self, item) -> str:
        """Return article content, extracting full text if missing."""
        content = item.content
        if not content and self.extractor:
            extracted = await self.extractor.extract(item.url)
            if extracted:
                logger.debug("Extracted full content for: %s", item.title)
                return extracted
        return content
