"""Aggregate summarized articles into digests and deliver notifications."""

import logging

from src.aggregator.engine import AggregationEngine
from src.config import config
from src.db.repository import ArticleRepository, DigestRepository
from src.notifiers.base import BaseNotifier  # type: ignore

logger = logging.getLogger(__name__)


class DigestDistributor:
    """Groups articles by interest, builds digests, and sends them via notifiers."""

    def __init__(self, aggregator: AggregationEngine, summarizer, notifiers: list[BaseNotifier]):
        self.aggregator = aggregator
        self.summarizer = summarizer
        self.notifiers = notifiers

    async def run(self, send_notifications: bool = True) -> list[dict]:
        """Build digests from undigested articles and optionally notify."""
        if send_notifications and not self.notifiers:
            logger.info("No notifiers configured, skipping notification step")
            return []

        article_repo = ArticleRepository()

        interval_hours = config.app.fetch_interval_minutes / 60.0
        articles = await article_repo.get_undigested_articles(
            hours=int(interval_hours) + 1,  # Add 1h buffer
            top_n=config.app.top_n_articles * 5,  # Fetch more for better grouping
            require_published_date=config.app.require_published_date,
        )

        if not articles:
            logger.info("No undigested articles to aggregate")
            return []

        article_dicts = [await _to_article_dict(a) for a in articles]

        grouped = self.aggregator.match_articles_to_interests(article_dicts)
        if not grouped:
            logger.info("No articles matched any user interests")
            return []

        digest_data_list = self.aggregator.build_digest_data(
            grouped, top_n=config.app.top_n_articles
        )

        all_article_ids = set()
        for digest_data in digest_data_list:
            await self._finalize_digest(digest_data, send_notifications, all_article_ids)

        if all_article_ids:
            await article_repo.mark_as_digested(list(all_article_ids))

        logger.info(
            "Created %d digests with %d articles and sent via %d channels",
            len(digest_data_list),
            len(all_article_ids),
            len(self.notifiers),
        )
        return digest_data_list

    async def _finalize_digest(
        self, digest_data: dict, send_notifications: bool, all_ids: set
    ) -> None:
        if self.summarizer.client:
            digest_data["summary"] = await self.summarizer.generate_digest_summary(
                articles=digest_data["articles"],
                category=digest_data["category"],
            )

        if not send_notifications:
            return

        digest_repo = DigestRepository()
        digest = await digest_repo.create_digest(
            title=digest_data["title"],
            summary=digest_data["summary"],
            category=digest_data["category"],
            article_ids=digest_data["article_ids"],
        )

        sent_any = False
        for notifier in self.notifiers:
            success = await notifier.send_digest(digest_data)
            channel = type(notifier).__name__.replace("Notifier", "").lower()
            await digest_repo.record_notification_attempt(str(digest.id), channel, success=success)
            if success:
                sent_any = True
                await digest_repo.mark_sent(str(digest.id), channel)

        if sent_any:
            all_ids.update(digest_data["article_ids"])


async def _to_article_dict(article) -> dict:
    """Convert a persisted Article document into the aggregator's dict shape."""
    source = None
    source_name = "Unknown"
    if article.source:
        try:
            source = await article.source.fetch()
            source_name = source.name if source else "Unknown"
        except Exception:  # noqa: BLE001
            source_name = "Unknown"

    return {
        "id": str(article.id),
        "title": article.title,
        "url": article.url,
        "content": article.content,
        "ai_summary": article.ai_summary,
        "ai_categories": article.ai_categories,
        "relevance_score": article.relevance_score,
        "source_name": source_name,
        "source_categories": source.categories if source else [],
        "source_trust_weight": source.trust_weight if source else 1.0,
        "author": article.author,
        "published_at": article.published_at,
        "image_url": article.image_url,
    }
