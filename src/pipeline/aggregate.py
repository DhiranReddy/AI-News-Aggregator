"""Aggregate summarized articles into digests and deliver notifications.

Per-user dispatch: the distributor finds every user who has interests
(or falls back to global YAML interests) and builds digests for each.
Per-user notifier configs saved via Dispatch UI are used when available;
otherwise global notifiers are used as a fallback.

Digests are persisted one per topic (the web app lists them), but each
recipient gets a single briefing per run: all of its topics merged into one
message instead of one message per topic per channel.
"""

import logging

from src.aggregator.engine import AggregationEngine
from src.config import config
from src.db.models import Article, Digest, Interest, User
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
        # "channel: error" for every send that failed in the latest run().
        self.delivery_failures: list[str] = []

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
        self.delivery_failures = []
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
        # recipient key (user id, or None for the global channels) -> what to send
        briefings: dict[str | None, dict] = {}

        for target in targets:
            await self.aggregator.load_interests(target["user_id"])
            # Shared feeds reach everyone; a source someone added is theirs alone.
            visible = [
                article
                for article in article_dicts
                if article["source_user_id"] in (None, target["user_id"])
            ]
            grouped = self.aggregator.match_articles_to_interests(visible)
            if not grouped:
                logger.info("No articles matched interests for %s", target["label"])
                continue

            target_digests = self.aggregator.build_digest_data(
                grouped, top_n=self.aggregator.stories_per_topic()
            )
            recipient, notifiers = await self._notifiers_for_target(target["user_id"])
            briefing = briefings.setdefault(
                recipient, {"notifiers": notifiers, "digests": [], "digest_ids": []}
            )
            for digest_data in target_digests:
                digest_data["user_id"] = target["user_id"]
                digest_id = await self._finalize_digest(
                    digest_data, persist_digests, all_article_ids
                )
                briefing["digests"].append(digest_data)
                if digest_id:
                    briefing["digest_ids"].append(digest_id)
            digest_data_list.extend(target_digests)

        if not digest_data_list:
            logger.info("No articles matched any configured interests")
            return []

        if send_notifications and persist_digests:
            for briefing in briefings.values():
                if briefing["digests"]:  # never send an empty briefing
                    await self._send_briefing(**briefing)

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
        persist_digests: bool,
        all_ids: set[str],
    ) -> str | None:
        """Summarize and persist a single digest; returns its id when persisted."""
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

        if not persist_digests:
            return None
        digest = await DigestRepository().create_digest(
            title=digest_data["title"],
            summary=str(digest_data.get("summary") or ""),
            category=digest_data["category"],
            article_ids=digest_data["article_ids"],
            user_id=digest_data.get("user_id"),
        )
        all_ids.update(digest_data["article_ids"])
        return str(digest.id)

    async def _send_briefing(
        self, notifiers: list[BaseNotifier], digests: list[dict], digest_ids: list[str]
    ) -> None:
        """Send one merged message per channel and log it against every digest in it."""
        # Digests already honour each user's brief mode; this cap only bounds
        # same-name topics merged from several targets.
        payload = build_briefing(digests, top_n=max(len(d["articles"]) for d in digests))
        digest_repo = DigestRepository()
        for notifier in notifiers:
            channel = type(notifier).__name__.replace("Notifier", "").lower()
            try:
                success, error = await notifier.send_digest(payload)
            except Exception as e:  # noqa: BLE001
                logger.warning("Notification via %s failed: %s", type(notifier).__name__, e)
                success, error = False, str(e)[:500]
            if not success:
                self.delivery_failures.append(f"{channel}: {error or 'unknown error'}")
            for digest_id in digest_ids:
                await digest_repo.record_notification_attempt(
                    digest_id, channel, success=success, error=error
                )
                if success:
                    await digest_repo.mark_sent(digest_id, channel)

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
            if not user:
                # Interests outlive a deleted account; don't build or send for it.
                logger.warning("Skipping interests of deleted user %s", uid)
                continue
            targets.append({"user_id": str(uid), "label": user.email})

        # Global YAML fallback – always included so digests appear even
        # when no user-specific interests have been created yet.
        global_interests = get_user_interests()
        if global_interests:
            targets.append({"user_id": None, "label": "global YAML interests"})

        if not targets:
            logger.warning("No interests configured at all (no DB interests, no YAML fallback)")
            return [{"user_id": None, "label": "fallback (no interests)"}]

        return targets

    async def _notifiers_for_target(
        self, user_id: str | None
    ) -> tuple[str | None, list[BaseNotifier]]:
        """Return (recipient key, notifiers) for one target.

        A user gets only the channels they set up themselves. Sign-up is open,
        so falling back to the env-configured channels would send a stranger's
        digests to the owner's Telegram/Discord/Slack and TO_EMAILS. Those
        channels serve the global (sources.yaml) target alone; a user with no
        channel of their own still gets digests in the app.
        """
        if user_id is not None:
            return user_id, await get_user_configured_notifiers(user_id)
        return None, self.notifiers


async def build_starter_digest(user_id: str, interest_name: str) -> str | None:
    """Digest what has already been fetched for a topic the user just added.

    Without this a new account sits empty until the next scheduled run, which
    can be six hours away. Nothing is fetched, no AI call is made and no
    article is marked digested, so the next run behaves exactly as it would
    have. Returns the new digest id, or None when there was nothing to show.
    """
    if await Digest.find({"user_id": user_id, "category": interest_name}).count():
        return None

    engine = AggregationEngine()
    await engine.load_interests(user_id)
    articles = (
        await Article.find({"ai_summary": {"$ne": None}})
        .sort(-Article.relevance_score)  # type: ignore[arg-type]
        .limit(config.app.top_n_articles * 10)
        .to_list()
    )
    article_dicts = [await _to_article_dict(a) for a in articles]
    visible = [a for a in article_dicts if a["source_user_id"] in (None, user_id)]
    matched = engine.match_articles_to_interests(visible).get(interest_name)
    if not matched:
        return None

    built = engine.build_digest_data({interest_name: matched}, top_n=engine.stories_per_topic())
    if not built:
        return None
    digest_data = built[0]
    stories = len(digest_data["articles"])
    digest = await DigestRepository().create_digest(
        title=digest_data["title"],
        summary=(
            f"{stories} {'story' if stories == 1 else 'stories'} on {interest_name} "
            "from what your sources have already published."
        ),
        category=digest_data["category"],
        article_ids=digest_data["article_ids"],
        user_id=user_id,
    )
    logger.info("Starter digest on %r for user %s", interest_name, user_id)
    return str(digest.id)


def build_briefing(digests: list[dict], top_n: int) -> dict:
    """Merge one recipient's digests into a single message payload.

    Topics with the same name (any casing) merge into one section, and a story
    matched by several topics is listed only under the first one.
    """
    sections: dict[str, dict] = {}
    seen: set[str] = set()
    for digest in digests:
        section = sections.setdefault(
            digest["category"].strip().lower(),
            {
                "category": digest["category"],
                "summary": digest.get("summary") or "",
                "articles": [],
            },
        )
        for article in digest["articles"]:
            key = article.get("id") or article.get("url")
            if key in seen or len(section["articles"]) >= top_n:
                continue
            seen.add(key)
            section["articles"].append(article)

    kept = [section for section in sections.values() if section["articles"]]
    stories = sum(len(section["articles"]) for section in kept)
    topics = [section["category"] for section in kept]
    shown = ", ".join(topics[:2]) + (f" +{len(topics) - 2} more" if len(topics) > 2 else "")
    return {
        "title": f"Vector Daily · {stories} {'story' if stories == 1 else 'stories'} on {shown}",
        "sections": kept,
    }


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
        "is_fallback": article.ai_summary_fallback,
        "feedback_score": article.feedback_score,
        "source_name": source_name,
        # None for the shared feeds; otherwise only that account sees it.
        "source_user_id": source.user_id if source else None,
        "source_categories": source.categories if source else [],
        "source_trust_weight": source.trust_weight if source else 1.0,
        "author": article.author,
        "published_at": article.published_at,
        "image_url": article.image_url,
    }
