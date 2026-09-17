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
        result = await self.summarize_all_with_log(articles)
        return result["success_count"]

    async def summarize_all_with_log(self, articles: list[dict]) -> dict:
        """Summarize all articles with detailed telemetry.

        "success" only means the summarizer call didn't raise — it's still
        counted as a success when the summarizer gracefully degrades to a
        non-AI fallback (e.g. no API key, exhausted quota). `fallback_count`
        tracks how many of those successes were real AI summaries vs. not,
        so a systemic AI outage (like the one that motivated this) shows up
        in the numbers instead of looking identical to a normal run.

        Returns::
            {
                "success_count": int,
                "failure_count": int,
                "fallback_count": int,
                "failures": [{"title", "error"}, ...],
            }
        """
        if not articles:
            logger.info("No articles to summarize")
            return {"success_count": 0, "failure_count": 0, "fallback_count": 0, "failures": []}

        repo = ArticleRepository()
        tasks = [self._summarize_limited(repo, article) for article in articles]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        success_count = 0
        failure_count = 0
        fallback_count = 0
        failures: list[dict] = []

        for i, result in enumerate(results):
            if isinstance(result, dict):
                if result["success"]:
                    success_count += 1
                    if result["is_fallback"]:
                        fallback_count += 1
                else:
                    failure_count += 1
                    failures.append(
                        {
                            "title": articles[i].get("title", "")[:120],
                            "error": "summarizer returned failure",
                        }
                    )
            elif isinstance(result, Exception):
                failure_count += 1
                failures.append(
                    {
                        "title": articles[i].get("title", "")[:120],
                        "error": str(result)[:200],
                    }
                )

        logger.info(
            "AI summaries generated for %d/%d articles (%d failures, %d fell back to non-AI text)",
            success_count,
            len(articles),
            failure_count,
            fallback_count,
        )
        if success_count and fallback_count > success_count / 2:
            logger.warning(
                "Majority of this run's summaries (%d/%d) fell back to non-AI text — "
                "the configured LLM backend may be misconfigured, rate-limited, or out of quota.",
                fallback_count,
                success_count,
            )
        return {
            "success_count": success_count,
            "failure_count": failure_count,
            "fallback_count": fallback_count,
            "failures": failures,
        }

    async def _summarize_limited(self, repo: ArticleRepository, article: dict) -> dict:
        async with self.semaphore:
            return await self._summarize_one(repo, article)

    async def _summarize_one(self, repo: ArticleRepository, article: dict) -> dict:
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
                is_fallback=bool(result.get("is_fallback", False)),
            )
            return {"success": True, "is_fallback": bool(result.get("is_fallback", False))}
        except Exception as e:  # noqa: BLE001
            logger.warning("Failed to summarize '%s': %s", article.get("title", ""), e)
            return {"success": False, "is_fallback": False}
