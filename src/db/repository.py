"""Database CRUD operations for sources, articles, and digests."""

from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.db.models import Article, Digest, DigestArticle, Source


class SourceRepository:
    """Repository for Source CRUD operations."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def upsert_source(
        self,
        name: str,
        source_type: str,
        url: str,
        categories: list[str],
        enabled: bool = True,
    ) -> Source:
        """Create or update a source by URL."""
        stmt = select(Source).where(Source.url == url)
        result = await self.session.execute(stmt)
        source = result.scalar_one_or_none()

        if source:
            source.name = name
            source.source_type = source_type
            source.categories = categories
            source.enabled = enabled
        else:
            source = Source(
                name=name,
                source_type=source_type,
                url=url,
                categories=categories,
                enabled=enabled,
            )
            self.session.add(source)

        await self.session.flush()
        return source

    async def get_enabled_sources(self) -> list[Source]:
        """Get all enabled sources."""
        stmt = select(Source).where(Source.enabled == True)  # noqa: E712
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_source_by_id(self, source_id: str) -> Optional[Source]:
        """Get a source by ID."""
        stmt = select(Source).where(Source.id == source_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_source_by_url(self, url: str) -> Optional[Source]:
        """Get a source by URL."""
        stmt = select(Source).where(Source.url == url)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_sources(self) -> list[Source]:
        """List all sources."""
        stmt = select(Source).order_by(Source.name)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())


class ArticleRepository:
    """Repository for Article CRUD operations."""

    def __init__(self, session: AsyncSession):
        self.session = session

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
        stmt = select(Article).where(Article.url == url)
        result = await self.session.execute(stmt)
        article = result.scalar_one_or_none()

        if article:
            # Update fields if article already exists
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
        else:
            article = Article(
                source_id=source_id,
                title=title,
                url=url,
                content=content,
                summary=summary,
                author=author,
                published_at=published_at,
                image_url=image_url,
                extra_data=extra_data or {},
            )
            self.session.add(article)

        await self.session.flush()
        return article

    async def get_undigested_articles(
        self, hours: Optional[int] = None, top_n: int = 10
    ) -> list[Article]:
        """Get articles that haven't been digested yet, ordered by relevance."""
        query = select(Article).where(
            and_(
                Article.is_digested == False,  # noqa: E712
                Article.ai_summary.isnot(None),
            )
        )

        if hours:
            cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
            query = query.where(Article.fetched_at >= cutoff)

        query = query.order_by(Article.relevance_score.desc()).limit(top_n)
        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def get_articles_by_category(self, category: str, limit: int = 10) -> list[Article]:
        """Get articles matching a specific AI category."""
        stmt = (
            select(Article)
            .where(Article.ai_categories.any(category))
            .order_by(Article.relevance_score.desc())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def mark_as_digested(self, article_ids: list[str]) -> None:
        """Mark articles as digested."""
        stmt = select(Article).where(Article.id.in_(article_ids))
        result = await self.session.execute(stmt)
        articles = result.scalars().all()
        for article in articles:
            article.is_digested = True
        await self.session.flush()

    async def get_duplicate(
        self, title: str, url: str, window_hours: int = 48
    ) -> Optional[Article]:
        """Check if an article with similar title or URL exists within window."""
        cutoff = datetime.now(timezone.utc) - timedelta(hours=window_hours)
        stmt = select(Article).where(
            and_(
                (Article.title == title) | (Article.url == url),
                Article.fetched_at >= cutoff,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def update_ai_fields(
        self,
        article_id: str,
        ai_summary: Optional[str] = None,
        ai_categories: Optional[list[str]] = None,
        relevance_score: Optional[float] = None,
    ) -> None:
        """Update AI-generated fields on an article."""
        article = await self.session.get(Article, article_id)
        if not article:
            return
        if ai_summary is not None:
            article.ai_summary = ai_summary
        if ai_categories is not None:
            article.ai_categories = ai_categories
        if relevance_score is not None:
            article.relevance_score = relevance_score
        await self.session.flush()


class DigestRepository:
    """Repository for Digest CRUD operations."""

    def __init__(self, session: AsyncSession):
        self.session = session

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
        self.session.add(digest)
        await self.session.flush()

        if article_ids:
            for i, article_id in enumerate(article_ids):
                da = DigestArticle(digest_id=digest.id, article_id=article_id, position=i)
                self.session.add(da)
            await self.session.flush()

        return digest

    async def mark_sent(self, digest_id: str, channel: str) -> None:
        """Mark a digest as sent via a specific channel."""
        digest = await self.session.get(Digest, digest_id)
        if digest:
            if channel not in (digest.sent_via or []):
                digest.sent_via = (digest.sent_via or []) + [channel]
            digest.sent_at = datetime.now(timezone.utc)
            await self.session.flush()

    async def get_recent_digests(self, limit: int = 10) -> list[Digest]:
        """Get the most recent digests."""
        stmt = (
            select(Digest)
            .order_by(Digest.created_at.desc())
            .limit(limit)
            .options(selectinload(Digest.articles).selectinload(DigestArticle.article))
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
