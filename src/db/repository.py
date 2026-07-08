"""Database CRUD operations for sources, articles, and digests using Beanie ODM."""

from datetime import datetime, timedelta, timezone
from typing import Optional

from pymongo import DESCENDING

from src.db.models import Article, Digest, DigestArticle, Source


class SourceRepository:
    """Repository for Source CRUD operations."""

    def __init__(self, session=None):
        self.session = session  # Kept for API compatibility; Beanie doesn't use sessions

    async def upsert_source(
        self,
        name: str,
        source_type: str,
        url: str,
        categories: list[str],
        enabled: bool = True,
    ) -> Source:
        """Create or update a source by URL."""
        source = await Source.find_one(Source.url == url)
        if source:
            source.name = name
            source.source_type = source_type
            source.categories = categories
            source.enabled = enabled
            await source.save()
        else:
            source = Source(
                name=name,
                source_type=source_type,
                url=url,
                categories=categories,
                enabled=enabled,
            )
            await source.insert()
        return source

    async def get_enabled_sources(self) -> list[Source]:
        """Get all enabled sources."""
        return await Source.find(Source.enabled == True).to_list()  # noqa: E712

    async def get_source_by_id(self, source_id: str) -> Optional[Source]:
        """Get a source by ID."""
        return await Source.get(source_id)

    async def get_source_by_url(self, url: str) -> Optional[Source]:
        """Get a source by URL."""
        return await Source.find_one(Source.url == url)

    async def list_sources(self) -> list[Source]:
        """List all sources."""
        return await Source.find().sort(Source.name).to_list()


class ArticleRepository:
    """Repository for Article CRUD operations."""

    def __init__(self, session=None):
        self.session = session  # Kept for API compatibility; Beanie doesn't use sessions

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
        article = await Article.find_one(Article.url == url)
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
        self, hours: Optional[int] = None, top_n: int = 10
    ) -> list[Article]:
        """Get articles that haven't been digested yet, ordered by relevance."""
        query = Article.find(
            Article.is_digested == False,  # noqa: E712
            Article.ai_summary != None,  # noqa: E711
        )

        if hours:
            cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
            query = query.find(Article.fetched_at >= cutoff)

        return await query.sort(Article.relevance_score, DESCENDING).limit(top_n).to_list()

    async def get_articles_by_category(self, category: str, limit: int = 10) -> list[Article]:
        """Get articles matching a specific AI category."""
        return (
            await Article.find(Article.ai_categories.contains(category))
            .sort(Article.relevance_score, DESCENDING)
            .limit(limit)
            .to_list()
        )

    async def mark_as_digested(self, article_ids: list[str]) -> None:
        """Mark articles as digested."""
        for article_id in article_ids:
            article = await Article.get(article_id)
            if article:
                article.is_digested = True
                await article.save()

    async def get_duplicate(
        self, title: str, url: str, window_hours: int = 48
    ) -> Optional[Article]:
        """Check if an article with similar title or URL exists within window."""
        cutoff = datetime.now(timezone.utc) - timedelta(hours=window_hours)
        return await Article.find_one(
            (Article.title == title) | (Article.url == url),
            Article.fetched_at >= cutoff,
        )

    async def update_ai_fields(
        self,
        article_id: str,
        ai_summary: Optional[str] = None,
        ai_categories: Optional[list[str]] = None,
        relevance_score: Optional[float] = None,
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
        await article.save()


class DigestRepository:
    """Repository for Digest CRUD operations."""

    def __init__(self, session=None):
        self.session = session  # Kept for API compatibility; Beanie doesn't use sessions

    async def create_digest(
        self,
        title: str,
        summary: str,
        category: Optional[str] = None,
        article_ids: Optional[list[str]] = None,
    ) -> Digest:
        """Create a new digest with optional article associations."""
        digest = Digest(
            title=title,
            summary=summary,
            category=category,
            article_count=len(article_ids) if article_ids else 0,
        )
        await digest.insert()

        if article_ids:
            for i, article_id in enumerate(article_ids):
                article = await Article.get(article_id)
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

    async def get_recent_digests(self, limit: int = 10) -> list[Digest]:
        """Get the most recent digests."""
        return (
            await Digest.find()
            .sort(Digest.created_at, DESCENDING)
            .limit(limit)
            .to_list()
        )