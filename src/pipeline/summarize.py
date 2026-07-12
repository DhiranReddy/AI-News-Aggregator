"""Generate AI summaries for fetched articles."""

import asyncio
import logging

from src.config import config
from src.db.repository import ArticleRepository

logger = logging.getLogger(__name__)


class ArticleSummarizer:
    """Runs the configured summarizer over articles with concurrency control."""

    def __init__(self, summarizer):
        self.summarizer = summarizer
        self.semaphore = asyncio.Semaphore(max(1, config.app.max_summary_concurrency))

    async def summarize_all(self, articles: list[dict]) -> int:
        """Summarize all articles. Returns the count of successful summaries."""
        if not articles:
            logger.info("No articles to summarize")
            return 0

        repo = ArticleRepository()
        tasks = [self._summarize_limited(repo, article) for article in articles]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        success_count = sum(1 for r in results if r is True)
        logger.info("AI summaries generated for %d/%d articles", success_count, len(articles))
        return success_count

    async def _summarize_limited(self, repo: ArticleRepository, article: dict) -> bool:
        async with self.semaphore:
            return await self._summarize_one(repo, article)

    async def _summarize_one(self, repo: ArticleRepository, article: dict) -> bool:
        try:
            result = await self.summarizer.summarize(
                title=article["title"],
                content=article.get("content"),
                summary=article.get("summary"),
            )
            await repo.update_ai_fields(
                article_id=article["id"],
                ai_summary=result["ai_summary"],
                ai_categories=result["ai_categories"],
                relevance_score=result["relevance_score"],
            )
            return True
        except Exception as e:  # noqa: BLE001
            logger.warning("Failed to summarize '%s': %s", article.get("title", ""), e)
            return False
