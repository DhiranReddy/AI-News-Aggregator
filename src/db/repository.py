"""Database CRUD operations for sources, articles, and digests using Beanie ODM."""

from datetime import datetime, timedelta, timezone
from typing import Optional

from bson import ObjectId

from src.db.models import Article, Digest, DigestArticle, NotificationAttempt, Source


def _to_object_ids(ids: list[str]) -> list[ObjectId]:
    """Best-effort convert string ids to ObjectIds, dropping invalid ones."""
    result: list[ObjectId] = []
    for raw in ids:
        try:
            result.append(ObjectId(raw))
        except Exception:  # noqa: BLE001
            continue
    return result


class SourceRepository:
    """Repository for Source CRUD operations."""

    async def upsert_source(
        self,
        name: str,
        source_type: str,
        url: str,
        categories: list[str],
        enabled: bool = True,
        freshness_hours: Optional[float] = None,
        trust_weight: float = 1.0,
        require_published_date: Optional[bool] = None,
        user_id: Optional[str] = None,
    ) -> Source:
        """Create or update a source by URL (user_id None = shared feed)."""
        source = await Source.find_one({"url": url})
        if source:
            source.name = name
            source.source_type = source_type
            source.categories = categories
            source.enabled = enabled
            source.freshness_hours = freshness_hours
            source.trust_weight = trust_weight
            source.require_published_date = require_published_date
            source.user_id = user_id
            await source.save()
        else:
            source = Source(
                name=name,
                source_type=source_type,
                url=url,
                categories=categories,
                enabled=enabled,
                freshness_hours=freshness_hours,
                trust_weight=trust_weight,
                require_published_date=require_published_date,
                user_id=user_id,
            )
            await source.insert()
        return source

    async def record_fetch_result(
        self,
        source_id: str,
        item_count: int,
        error: Optional[str] = None,
    ) -> None:
        """Record the result of a source fetch for health reporting."""
        source = await Source.get(source_id)
        if not source:
            return
        now = datetime.now(timezone.utc)
        source.last_fetch_at = now
        source.last_item_count = item_count
        source.total_fetches = (source.total_fetches or 0) + 1

        if error:
            source.last_error = error[:1000]
            source.consecutive_failures = (source.consecutive_failures or 0) + 1
        else:
            source.last_success_at = now
            source.last_error = None
            source.consecutive_failures = 0
            source.total_successes = (source.total_successes or 0) + 1
            source.total_items_fetched = (source.total_items_fetched or 0) + item_count
            # Update running average
            if source.total_successes > 0:
                source.avg_item_count = source.total_items_fetched / source.total_successes

        # Determine health status
        if source.consecutive_failures >= 5:
            source.health_status = "unhealthy"
        elif source.consecutive_failures >= 2:
            source.health_status = "degraded"
        elif source.total_successes > 0:
            source.health_status = "healthy"
        else:
            source.health_status = "unknown"

        await source.save()

    async def get_healthy_sources(self) -> list[Source]:
        """Get enabled sources that are not unhealthy."""
        return await Source.find({"enabled": True, "health_status": {"$ne": "unhealthy"}}).to_list()

    async def get_unhealthy_sources(self) -> list[Source]:
        """Get sources that are unhealthy."""
        return await Source.find({"health_status": "unhealthy"}).to_list()

    async def reset_source_health(self, source_id: str) -> None:
        """Reset health tracking for a source."""
        source = await Source.get(source_id)
        if not source:
            return
        source.consecutive_failures = 0
        source.health_status = "unknown"
        await source.save()

    async def get_enabled_sources(self) -> list[Source]:
        """Get all enabled sources."""
        return await Source.find({"enabled": True}).to_list()

    async def get_source_by_id(self, source_id: str) -> Optional[Source]:
        """Get a source by ID."""
        return await Source.get(source_id)

    async def get_source_by_url(self, url: str) -> Optional[Source]:
        """Get a source by URL."""
        return await Source.find_one({"url": url})

    async def list_sources(self) -> list[Source]:
        """List all sources."""
        return await Source.find().sort("name").to_list()


class ArticleRepository:
    """Repository for Article CRUD operations."""

    async def upsert_article(
        self,
        source_id: str,
        title: str,
        url: str,
        content: Optional[str] = None,
        summary: Optional[str] = None,
        author: Optional[str] = None,
        published_at: Optional[datetime] = None,
        image_url: Optional[str] = None,
        extra_data: Optional[dict] = None,
    ) -> Article:
        """Create or update an article by URL."""
        article = await Article.find_one({"url": url})
        if article:
            if content:
                article.content = content
            if summary:
                article.summary = summary
            if author:
                article.author = author
            if image_url:
                article.image_url = image_url
            if extra_data:
                article.extra_data = {**(article.extra_data or {}), **extra_data}
            await article.save()
        else:
            # Fetch the source document to create a Link
            source = await Source.get(source_id)
            if not source:
                raise ValueError(f"Source with id {source_id} not found")
            article = Article(
                source=source,
                title=title,
                url=url,
                content=content,
                summary=summary,
                author=author,
                published_at=published_at,
                image_url=image_url,
                extra_data=extra_data or {},
            )
            await article.insert()
        return article

    async def get_undigested_articles(
        self,
        hours: Optional[int] = None,
        top_n: int = 10,
        require_published_date: bool = True,
    ) -> list[Article]:
        """Get articles that haven't been digested yet, ordered by relevance."""
        filter_dict: dict = {
            "is_digested": False,
            "ai_summary": {"$ne": None},
        }

        if hours:
            cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
            filter_dict["fetched_at"] = {"$gte": cutoff}
            if require_published_date:
                filter_dict["published_at"] = {"$gte": cutoff}
        elif require_published_date:
            filter_dict["published_at"] = {"$ne": None}

        return (
            await Article.find(filter_dict)
            .sort(-Article.relevance_score)  # type: ignore[arg-type]
            .limit(top_n)
            .to_list()
        )

    async def get_articles_by_category(self, category: str, limit: int = 10) -> list[Article]:
        """Get articles matching a specific AI category."""
        return (
            await Article.find({"ai_categories": category})
            .sort(-Article.relevance_score)  # type: ignore[arg-type]
            .limit(limit)
            .to_list()
        )

    async def mark_as_digested(self, article_ids: list[str]) -> None:
        """Mark articles as digested using bulk update."""
        if not article_ids:
            return
        object_ids = _to_object_ids(article_ids)
        if not object_ids:
            return
        await Article.find({"_id": {"$in": object_ids}}).update({"$set": {"is_digested": True}})

    async def get_duplicate(
        self, title: str, url: str, window_hours: int = 48
    ) -> Optional[Article]:
        """Check if an article with similar title or URL exists within window."""
        cutoff = datetime.now(timezone.utc) - timedelta(hours=window_hours)
        return await Article.find_one(
            {
                "$or": [{"title": title}, {"url": url}],
                "fetched_at": {"$gte": cutoff},
            }
        )

    async def update_ai_fields(
        self,
        article_id: str,
        ai_summary: Optional[str] = None,
        ai_categories: Optional[list[str]] = None,
        relevance_score: Optional[float] = None,
        is_fallback: Optional[bool] = None,
    ) -> None:
        """Update AI-generated fields on an article."""
        article = await Article.get(article_id)
        if not article:
            return
        if ai_summary is not None:
            article.ai_summary = ai_summary
        if ai_categories is not None:
            article.ai_categories = ai_categories
        if relevance_score is not None:
            article.relevance_score = relevance_score
        if is_fallback is not None:
            article.ai_summary_fallback = is_fallback
        await article.save()


class DigestRepository:
    """Repository for Digest CRUD operations."""

    async def create_digest(
        self,
        title: str,
        summary: str,
        category: Optional[str] = None,
        article_ids: Optional[list[str]] = None,
        user_id: Optional[str] = None,
    ) -> Digest:
        """Create a new digest with optional article associations."""
        digest = Digest(
            title=title,
            summary=summary,
            category=category,
            user_id=user_id,
            article_count=len(article_ids) if article_ids else 0,
            article_ids=article_ids or [],
        )
        await digest.insert()

        if article_ids:
            # Bulk fetch articles
            object_ids = _to_object_ids(article_ids)
            articles = await Article.find({"_id": {"$in": object_ids}}).to_list()
            article_map = {str(a.id): a for a in articles}
            for i, article_id in enumerate(article_ids):
                article = article_map.get(article_id)
                if article:
                    da = DigestArticle(digest=digest, article=article, position=i)
                    await da.insert()

        return digest

    async def mark_sent(self, digest_id: str, channel: str) -> None:
        """Mark a digest as sent via a specific channel."""
        digest = await Digest.get(digest_id)
        if digest:
            if channel not in (digest.sent_via or []):
                digest.sent_via = (digest.sent_via or []) + [channel]
            digest.sent_at = datetime.now(timezone.utc)
            await digest.save()

    async def record_notification_attempt(
        self,
        digest_id: str,
        channel: str,
        success: bool,
        error: Optional[str] = None,
    ) -> None:
        """Record a digest notification attempt."""
        digest = await Digest.get(digest_id)
        if not digest:
            return
        attempt = NotificationAttempt(
            digest=digest,
            user_id=digest.user_id,
            channel=channel,
            success=success,
            error=error[:1000] if error else None,
        )
        await attempt.insert()

    async def get_recent_digests(
        self, limit: int = 10, user_id: Optional[str] = None
    ) -> list[Digest]:
        """Get the most recent digests.

        When a ``user_id`` is provided, returns that user's digests plus
        the global (no user) digests so the dashboard always has content.
        When ``user_id`` is None, returns only global digests.
        """
        if user_id:
            query: dict[str, object] = {"$or": [{"user_id": user_id}, {"user_id": None}]}
        else:
            query = {"user_id": None}
        return (
            await Digest.find(query)
            .sort(-Digest.created_at)  # type: ignore[operator]
            .limit(limit)
            .to_list()
        )
