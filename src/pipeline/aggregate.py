"""Aggregate summarized articles into digests and deliver notifications.

Per-user dispatch: the distributor finds every user who has interests
(or falls back to global YAML interests) and builds digests for each.
Per-user notifier configs saved via Dispatch UI are used when available;
otherwise global notifiers are used as a fallback.
"""

import logging

from src.aggregator.engine import AggregationEngine
from src.config import config
from src.db.models import Interest, User
from src.db.repository import ArticleRepository, DigestRepository
from src.notifiers.base import BaseNotifier
from src.notifiers.factory import get_user_configured_notifiers
from src.sources_loader import get_user_interests
from src.summarizer import strip_markdown_lite

logger = logging.getLogger(__name__)


class DigestDistributor:
    """Groups articles by interest, builds digests, and sends them via notifiers."""

    def __init__(self, aggregator: AggregationEngine, summarizer, notifiers: list[BaseNotifier]):
        self.aggregator = aggregator
        self.summarizer = summarizer
        self.notifiers = notifiers

    async def run(
        self,
        send_notifications: bool = True,
        persist_digests: bool = True,
        mark_digested: bool = True,
    ) -> list[dict]:
        """Build digests from undigested articles and optionally notify.

        Runs for every user who has interests AND also for the global
        YAML-defined interests so that articles matching global topics
        are never left undigested.
        """
        if send_notifications and not self.notifiers:
            logger.info("No global notifiers configured; creating in-app digests only")

        article_repo = ArticleRepository()

        interval_hours = config.app.fetch_interval_minutes / 60.0
        articles = await article_repo.get_undigested_articles(
            hours=int(interval_hours) + 1,
            top_n=config.app.top_n_articles * 5,
            require_published_date=config.app.require_published_date,
        )

        if not articles:
            logger.info("No undigested articles to aggregate")
            return []

        article_dicts = [await _to_article_dict(a) for a in articles]
        targets = await self._digest_targets()
        digest_data_list: list[dict] = []
        all_article_ids: set[str] = set()

        for target in targets:
            await self.aggregator.load_interests(target["user_id"])
            grouped = self.aggregator.match_articles_to_interests(article_dicts)
            if not grouped:
                logger.info("No articles matched interests for %s", target["label"])
                continue

            target_digests = self.aggregator.build_digest_data(
                grouped, top_n=config.app.top_n_articles
            )
            notifiers = await self._notifiers_for_target(target["user_id"])
            for digest_data in target_digests:
                digest_data["user_id"] = target["user_id"]
                await self._finalize_digest(
                    digest_data,
                    send_notifications,
                    persist_digests,
                    all_article_ids,
                    notifiers,
                )
            digest_data_list.extend(target_digests)

        if not digest_data_list:
            logger.info("No articles matched any configured interests")
            return []

        if mark_digested and all_article_ids:
            await article_repo.mark_as_digested(list(all_article_ids))

        logger.info(
            "Created %d digests with %d articles across %d targets",
            len(digest_data_list),
            len(all_article_ids),
            len(targets),
        )
        return digest_data_list

    async def _finalize_digest(
        self,
        digest_data: dict,
        send_notifications: bool,
        persist_digests: bool,
        all_ids: set[str],
        notifiers: list[BaseNotifier],
    ) -> None:
        """Persist a single digest and optionally send notifications."""
        if self.summarizer and hasattr(self.summarizer, "client") and self.summarizer.client:
            try:
                digest_data["summary"] = strip_markdown_lite(
                    await self.summarizer.generate_digest_summary(
                        articles=digest_data["articles"],
                        category=digest_data["category"],
                    )
                )
            except Exception as e:  # noqa: BLE001
                logger.warning("Digest summary generation failed: %s", e)

        digest = None
        if persist_digests:
            digest_repo = DigestRepository()
            digest = await digest_repo.create_digest(
                title=digest_data["title"],
                summary=str(digest_data.get("summary") or ""),
                category=digest_data["category"],
                article_ids=digest_data["article_ids"],
                user_id=digest_data.get("user_id"),
            )

        if send_notifications and digest is not None:
            for notifier in notifiers:
                try:
                    success, error = await notifier.send_digest(digest_data)
                    channel = type(notifier).__name__.replace("Notifier", "").lower()
                    await digest_repo.record_notification_attempt(
                        str(digest.id), channel, success=success, error=error
                    )
                    if success:
                        await digest_repo.mark_sent(str(digest.id), channel)
                except Exception as e:  # noqa: BLE001
                    logger.warning("Notification via %s failed: %s", type(notifier).__name__, e)

        if persist_digests:
            all_ids.update(digest_data["article_ids"])

    async def _digest_targets(self) -> list[dict]:
        """Return per-user targets (DB interests) plus the global YAML fallback.

        This ensures that:
        1. Every user with saved interests gets personalised digests.
        2. The global YAML interests also produce digests so unclaimed
           articles still end up in the feed.
        """
        targets: list[dict] = []

        # Per-user targets from DB interests
        interests = await Interest.find({"enabled": True, "user_id": {"$ne": None}}).to_list()
        user_ids = sorted({interest.user_id for interest in interests if interest.user_id})
        for uid in user_ids:
            user = await User.get(uid)
            label = user.email if user else f"user:{uid}"
            targets.append({"user_id": str(uid), "label": label})

        # Global YAML fallback – always included so digests appear even
        # when no user-specific interests have been created yet.
        global_interests = get_user_interests()
        if global_interests:
            targets.append({"user_id": None, "label": "global YAML interests"})

        if not targets:
            logger.warning("No interests configured at all (no DB interests, no YAML fallback)")
            return [{"user_id": None, "label": "fallback (no interests)"}]

        return targets

    async def _notifiers_for_target(self, user_id: str | None) -> list[BaseNotifier]:
        """Return per-user notifiers from Dispatch config, falling back to global."""
        if user_id is None:
            return self.notifiers
        user_notifiers = await get_user_configured_notifiers(user_id)
        if user_notifiers:
            return user_notifiers
        return self.notifiers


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
        "feedback_score": article.feedback_score,
        "source_name": source_name,
        "source_categories": source.categories if source else [],
        "source_trust_weight": source.trust_weight if source else 1.0,
        "author": article.author,
        "published_at": article.published_at,
        "image_url": article.image_url,
    }
