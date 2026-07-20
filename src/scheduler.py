"""Scheduler for running the news pipeline on a periodic interval."""

import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from src.config import config
from src.pipeline import NewsPipeline

logger = logging.getLogger(__name__)


class NewsScheduler:
    """Schedules and runs the news aggregation pipeline periodically."""

    def __init__(self):
        self.pipeline = NewsPipeline()
        self.scheduler = AsyncIOScheduler()

    def start(self) -> None:
        """Start the scheduler with the configured interval."""
        interval_minutes = config.app.fetch_interval_minutes

        self.scheduler.add_job(
            self._run_pipeline,
            trigger=IntervalTrigger(minutes=interval_minutes),
            id="news_pipeline",
            name="Fetch, summarize, aggregate, and notify",
            replace_existing=True,
            misfire_grace_time=300,
            max_instances=1,
            coalesce=True,
        )

        self.scheduler.start()
        logger.info(
            "Scheduler started. Pipeline will run every %d minutes.",
            interval_minutes,
        )

    async def _run_pipeline(self) -> None:
        """Execute the pipeline, handling errors gracefully."""
        try:
            await self.pipeline.run_once()
        except Exception as e:
            logger.exception("Pipeline run failed: %s", e)

    async def run_once_now(self) -> None:
        """Run the pipeline immediately (useful for testing)."""
        logger.info("Running pipeline immediately...")
        await self._run_pipeline()

    def stop(self) -> None:
        """Stop the scheduler."""
        self.scheduler.shutdown(wait=False)
        logger.info("Scheduler stopped.")
