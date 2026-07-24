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
from datetime import datetime, timezone
from typing import Optional

from src.aggregator.engine import AggregationEngine
from src.db.models import PipelineRun
from src.fetchers.article_extractor import ArticleExtractor
from src.notifiers.factory import get_configured_notifiers
from src.pipeline.aggregate import DigestDistributor
from src.pipeline.fetch import ArticleFetcher
from src.pipeline.sources import sync_sources
from src.pipeline.summarize import ArticleSummarizer
from src.summarizer.factory import create_summarizer

logger = logging.getLogger(__name__)


class PipelineRunLog:
    """In-memory observability record for a single pipeline cycle.

    Stores detailed telemetry: per-source fetch results, summarizer
    outcomes, skipped articles with reasons, and overall counters.
    """

    def __init__(self, run_id: Optional[str] = None):
        self.started_at: datetime = datetime.now(timezone.utc)
        self.finished_at: Optional[datetime] = None
        self.status: str = "running"
        self.message: Optional[str] = None
        self.fetched_articles: int = 0
        self.summarized_articles: int = 0
        self.summarizer_failures: int = 0
        self.fallback_summaries: int = 0
        self.digests_created: int = 0
        # Per-source detail
        self.source_results: list[dict] = []
        # Skipped articles with reasons
        self.skipped: list[dict] = []
        # Run ID if persisted
        self.run_id = run_id

    def record_source_fetch(
        self, source_name: str, item_count: int, error: Optional[str] = None
    ) -> None:
        self.source_results.append(
            {
                "source_name": source_name,
                "item_count": item_count,
                "error": error,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )

    def record_skipped(self, title: str, reason: str, source: Optional[str] = None) -> None:
        self.skipped.append(
            {
                "title": title[:120],
                "reason": reason,
                "source": source or "unknown",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )

    def to_dict(self) -> dict:
        return {
            "run_id": self.run_id,
            "status": self.status,
            "message": self.message,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
            "fetched_articles": self.fetched_articles,
            "summarized_articles": self.summarized_articles,
            "summarizer_failures": self.summarizer_failures,
            "fallback_summaries": self.fallback_summaries,
            "digests_created": self.digests_created,
            "source_results": self.source_results,
            "skipped": self.skipped,
        }

    async def persist(self) -> str:
        """Create or update the persistent record for this pipeline cycle."""
        existing_run = await PipelineRun.get(self.run_id) if self.run_id else None
        run = existing_run
        if run is None:
            run = PipelineRun(started_at=self.started_at)
        run.status = self.status
        run.message = self.message
        run.fetched_articles = self.fetched_articles
        run.summarized_articles = self.summarized_articles
        run.summarizer_failures = self.summarizer_failures
        run.fallback_summaries = self.fallback_summaries
        run.digests_created = self.digests_created
        run.source_results = self.source_results
        run.skipped = self.skipped
        run.finished_at = self.finished_at or datetime.now(timezone.utc)
        if existing_run:
            await run.save()
        else:
            await run.insert()
        self.run_id = str(run.id)
        return self.run_id


class NewsPipeline:
    """End-to-end orchestrator: Fetch → Summarize → Aggregate → Notify.

    Each ``run_once()`` call produces a ``PipelineRunLog`` that captures
    detailed telemetry for observability.
    """

    def __init__(self, use_extraction: bool = True):
        self.summarizer = create_summarizer()
        self.aggregator = AggregationEngine()
        self.notifiers = get_configured_notifiers()
        self.fetcher = ArticleFetcher(extractor=ArticleExtractor() if use_extraction else None)
        self.summarizer_stage = ArticleSummarizer(self.summarizer)
        self.distributor = DigestDistributor(self.aggregator, self.summarizer, self.notifiers)

    async def run_once(self, run_id: Optional[str] = None) -> dict[str, int | str]:
        """Execute one complete pipeline cycle with observability."""
        log = PipelineRunLog(run_id=run_id)
        logger.info("Starting news pipeline cycle...")

        try:
            # 1. Sync sources
            await sync_sources()

            # 2. Fetch articles
            fetch_log = await self.fetcher.fetch_all_with_log()
            articles = fetch_log["articles"]
            log.fetched_articles = len(articles)
            for sr in fetch_log.get("source_results", []):
                log.record_source_fetch(sr["name"], sr["count"], sr.get("error"))
            for skip in fetch_log.get("skipped", []):
                log.record_skipped(skip["title"], skip["reason"], skip.get("source"))

            if log.fetched_articles == 0:
                logger.info("No new articles fetched; skipping summarization")
                log.status = "success"
                log.message = "No new articles"
                log.finished_at = datetime.now(timezone.utc)
                await log.persist()
                return {"fetched_articles": 0, "digests_created": 0, "run_id": log.run_id or ""}

            # 3. Summarize articles
            summary_result = await self.summarizer_stage.summarize_all_with_log(articles)
            log.summarized_articles = summary_result["success_count"]
            log.summarizer_failures = summary_result["failure_count"]
            log.fallback_summaries = summary_result["fallback_count"]

            # 4. Aggregate into digests
            digests = await self.distributor.run(send_notifications=True)
            log.digests_created = len(digests)

            log.status = "success"
            log.message = (
                f"Pipeline completed: {log.fetched_articles} articles, "
                f"{log.digests_created} digests"
            )
            log.finished_at = datetime.now(timezone.utc)
            await log.persist()
            logger.info(log.message)
            return {
                "fetched_articles": log.fetched_articles,
                "digests_created": log.digests_created,
                "run_id": log.run_id or "",
            }

        except Exception as e:  # noqa: BLE001
            log.status = "failed"
            log.message = str(e)[:1000]
            log.finished_at = datetime.now(timezone.utc)
            await log.persist()
            logger.exception("Pipeline cycle failed: %s", e)
            raise

    async def dry_run(self) -> list[dict]:
        """Sync sources and fetch articles without summarizing or notifying."""
        await sync_sources()
        return await self.fetcher.fetch_all()

    async def preview(self) -> list[dict]:
        """Run the flow without sending or marking articles digested."""
        logger.info("Starting news pipeline preview...")
        await sync_sources()
        articles = await self.fetcher.fetch_all()
        await self.summarizer_stage.summarize_all(articles)
        digest_data = await self.distributor.run(
            send_notifications=False,
            persist_digests=False,
            mark_digested=False,
        )
        logger.info("Pipeline preview completed with %d digests", len(digest_data))
        return digest_data
