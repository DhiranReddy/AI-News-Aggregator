"""SQLAlchemy ORM models for the AI News Aggregator."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


class Source(Base):
    """Content source (RSS feed, YouTube channel, website, etc.)."""

    __tablename__ = "sources"

    id = Column(UUID(as_uuid=False), primary_key=True, default=new_uuid)
    name = Column(String(255), nullable=False)
    source_type = Column("type", String(50), nullable=False)  # rss, youtube, web
    url = Column(Text, nullable=False, unique=True)
    categories = Column(ARRAY(String), default=[])
    enabled = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    articles = relationship("Article", back_populates="source", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<Source {self.name} ({self.source_type})>"


class Article(Base):
    """Fetched news article/video/content item."""

    __tablename__ = "articles"

    id = Column(UUID(as_uuid=False), primary_key=True, default=new_uuid)
    source_id = Column(
        UUID(as_uuid=False), ForeignKey("sources.id", ondelete="CASCADE"), nullable=False
    )
    title = Column(String(500), nullable=False)
    url = Column(Text, nullable=False, unique=True)
    content = Column(Text, nullable=True)
    summary = Column(Text, nullable=True)
    author = Column(String(255), nullable=True)
    published_at = Column(DateTime(timezone=True), nullable=True)
    fetched_at = Column(DateTime(timezone=True), default=utcnow)
    # AI-generated fields
    ai_summary = Column(Text, nullable=True)
    ai_categories = Column(ARRAY(String), default=[])
    relevance_score = Column(Float, default=0.0)
    is_digested = Column(Boolean, default=False)
    # Custom metadata
    image_url = Column(Text, nullable=True)
    extra_data = Column("extra_data", JSON, default=dict)

    source = relationship("Source", back_populates="articles")

    __table_args__ = (
        Index("idx_articles_published_at", "published_at"),
        Index("idx_articles_relevance", "relevance_score"),
        Index("idx_articles_categories", "ai_categories", postgresql_using="gin"),
    )

    def __repr__(self) -> str:
        return f"<Article {self.title[:50]}...>"


class Digest(Base):
    """Aggregated digest sent to users."""

    __tablename__ = "digests"

    id = Column(UUID(as_uuid=False), primary_key=True, default=new_uuid)
    title = Column(String(500), nullable=False)
    summary = Column(Text, nullable=True)
    category = Column(String(100), nullable=True)
    article_count = Column(Integer, default=0)  # noqa: F821
    sent_via = Column(ARRAY(String), default=[])  # email, telegram, discord, slack
    created_at = Column(DateTime(timezone=True), default=utcnow)
    sent_at = Column(DateTime(timezone=True), nullable=True)

    articles = relationship("DigestArticle", back_populates="digest", cascade="all, delete-orphan")


class DigestArticle(Base):
    """Junction table linking digests to articles."""

    __tablename__ = "digest_articles"

    id = Column(UUID(as_uuid=False), primary_key=True, default=new_uuid)
    digest_id = Column(
        UUID(as_uuid=False), ForeignKey("digests.id", ondelete="CASCADE"), nullable=False
    )
    article_id = Column(
        UUID(as_uuid=False), ForeignKey("articles.id", ondelete="CASCADE"), nullable=False
    )
    position = Column(Integer, default=0)  # noqa: F821

    digest = relationship("Digest", back_populates="articles")
    article = relationship("Article")
