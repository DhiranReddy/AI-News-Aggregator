"""News aggregation pipeline: fetch → summarize → aggregate → notify.

This package splits the monolithic pipeline into focused stages:
    - blocklist:   blocked-keyword filtering
    - sources:     sync YAML sources into the database
    - fetch:       fetch + store articles (freshness, extraction, dedup)
    - summarize:   generate AI summaries
    - aggregate:   group into digests and deliver notifications
    - __init__:    NewsPipeline orchestrator wiring the stages together

The public `NewsPipeline` class keeps the same interface used by
`main.py`, `scheduler.py`, and the API server.
"""

import logging

from src.aggregator.engine import AggregationEngine
from src.fetchers.article_extractor import ArticleExtractor
from src.notifiers.factory import get_configured_notifiers
from src.pipeline.aggregate import DigestDistributor
from src.pipeline.fetch import ArticleFetcher
from src.pipeline.sources import sync_sources
from src.pipeline.summarize import ArticleSummarizer
from src.summarizer.factory import create_summarizer

logger = logging.getLogger(__name__)


class NewsPipeline:
    """End-to-end orchestrator: Fetch → Summarize → Aggregate → Notify."""

    def __init__(self, use_extraction: bool = True):
        self.summarizer = create_summarizer()
        self.aggregator = AggregationEngine()
        self.notifiers = get_configured_notifiers()
        self.fetcher = ArticleFetcher(
            extractor=ArticleExtractor() if use_extraction else None
        )
        self.summarizer_stage = ArticleSummarizer(self.summarizer)
        self.distributor = DigestDistributor(
            self.aggregator, self.summarizer, self.notifiers
        )

    async def run_once(self) -> None:
        """Execute one complete pipeline cycle."""
        logger.info("Starting news pipeline cycle...")
        try:
            await sync_sources()
            articles = await self.fetcher.fetch_all()
            await self.summarizer_stage.summarize_all(articles)
            await self.distributor.run(send_notifications=True)
            logger.info("Pipeline cycle completed successfully")
        except Exception as e:  # noqa: BLE001
            logger.exception("Pipeline cycle failed: %s", e)
            raise

    async def preview(self) -> list[dict]:
        """Run the flow without sending or marking articles digested."""
        logger.info("Starting news pipeline preview...")
        await sync_sources()
        articles = await self.fetcher.fetch_all()
        await self.summarizer_stage.summarize_all(articles)
        digest_data = await self.distributor.run(send_notifications=False)
        logger.info("Pipeline preview completed with %d digests", len(digest_data))
        return digest_data
