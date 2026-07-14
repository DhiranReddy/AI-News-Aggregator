"""Beanie ODM models for the AI News Aggregator (MongoDB)."""

from datetime import datetime, timezone
from typing import Optional

from beanie import Document, Insert, Link, Replace, before_event
from pydantic import Field


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Document):
    """Registered user with login credentials and API token."""

    email: str = Field(unique=True, max_length=255)
    password_hash: str = Field(max_length=255)
    name: str = Field(max_length=255, default="")
    api_token: str = Field(unique=True, max_length=128)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "users"
        use_state_management = True
        indexes = ["email", "api_token"]

    @before_event(Insert)
    def set_created_at(self):
        self.created_at = utcnow()
        self.updated_at = utcnow()

    @before_event(Replace)
    def set_updated_at(self):
        self.updated_at = utcnow()

    def __repr__(self) -> str:
        return f"<User {self.email}>"


class UserNotifierConfig(Document):
    """Per-user notification channel configuration."""

    user_id: str = Field(max_length=128)  # Reference to User.id
    channel: str = Field(max_length=50)  # telegram, slack, discord
    config_data: dict = Field(default_factory=dict)
    # telegram: {"bot_token": "...", "chat_ids": ["..."]}
    # slack: {"webhook_url": "..."}
    # discord: {"webhook_urls": ["..."]}
    enabled: bool = True
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "user_notifier_configs"
        use_state_management = True
        indexes = ["user_id", ("user_id", "channel")]

    @before_event(Insert)
    def set_created_at(self):
        self.created_at = utcnow()
        self.updated_at = utcnow()

    @before_event(Replace)
    def set_updated_at(self):
        self.updated_at = utcnow()

    def __repr__(self) -> str:
        return f"<UserNotifierConfig user={self.user_id} channel={self.channel}>"


class Source(Document):
    """Content source (RSS feed, YouTube channel, website, etc.)."""

    name: str = Field(max_length=255)
    source_type: str = Field(alias="type", max_length=50)  # rss, youtube, web
    url: str = Field(unique=True)
    categories: list[str] = []
    enabled: bool = True
    freshness_hours: Optional[float] = None
    trust_weight: float = 1.0
    require_published_date: Optional[bool] = None
    last_fetch_at: Optional[datetime] = None
    last_success_at: Optional[datetime] = None
    last_error: Optional[str] = None
    last_item_count: int = 0
    # Health tracking fields
    consecutive_failures: int = 0
    total_fetches: int = 0
    total_successes: int = 0
    total_items_fetched: int = 0
    avg_item_count: float = 0.0
    health_status: str = "unknown"  # healthy, degraded, unhealthy
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "sources"
        use_state_management = True
        indexes = ["url"]  # unique index on url

    @before_event(Insert)
    def set_created_at(self):
        self.created_at = utcnow()
        self.updated_at = utcnow()

    @before_event(Replace)
    def set_updated_at(self):
        self.updated_at = utcnow()

    def __repr__(self) -> str:
        return f"<Source {self.name} ({self.source_type})>"


class Article(Document):
    """Fetched news article/video/content item."""

    source: Link[Source]
    title: str = Field(max_length=500)
    url: str = Field(unique=True)
    content: Optional[str] = None
    summary: Optional[str] = None
    author: Optional[str] = None
    published_at: Optional[datetime] = None
    fetched_at: datetime = Field(default_factory=utcnow)
    # AI-generated fields
    ai_summary: Optional[str] = None
    ai_categories: list[str] = []
    relevance_score: float = 0.0
    is_digested: bool = False
    # Custom metadata
    image_url: Optional[str] = None
    extra_data: dict = Field(default_factory=dict)

    class Settings:
        name = "articles"
        use_state_management = True
        indexes = [
            "published_at",
            "relevance_score",
            "ai_categories",
        ]

    @before_event(Insert)
    def set_fetched_at(self):
        self.fetched_at = utcnow()

    def __repr__(self) -> str:
        return f"<Article {self.title[:50]}...>"


class Interest(Document):
    """User interest/topic to track (scoped to user if user_id is set)."""

    name: str = Field(max_length=255)
    keywords: list[str] = []
    enabled: bool = True
    user_id: Optional[str] = Field(None, max_length=128)  # Reference to User.id, None = global
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "interests"
        use_state_management = True
        indexes = ["name", "user_id"]

    @before_event(Insert)
    def set_created_at(self):
        self.created_at = utcnow()
        self.updated_at = utcnow()

    @before_event(Replace)
    def set_updated_at(self):
        self.updated_at = utcnow()

    def __repr__(self) -> str:
        return f"<Interest {self.name}>"


class Digest(Document):
    """Aggregated digest sent to users."""

    title: str = Field(max_length=500)
    summary: Optional[str] = None
    category: Optional[str] = None
    article_count: int = 0
    article_ids: list[str] = []  # Direct article ID references for quick lookups
    sent_via: list[str] = []  # email, telegram, discord, slack
    created_at: datetime = Field(default_factory=utcnow)
    sent_at: Optional[datetime] = None

    async def get_articles(self) -> list["Article"]:
        """Fetch all articles linked to this digest."""
        from src.db.models import DigestArticle

        das = await DigestArticle.find({"digest.$id": self.id}).to_list()
        articles = []
        for da in das:
            article = await da.article.fetch()
            if article:
                articles.append(article)
        return articles

    class Settings:
        name = "digests"
        use_state_management = True

    @before_event(Insert)
    def set_created_at(self):
        self.created_at = utcnow()

    def __repr__(self) -> str:
        return f"<Digest {self.title[:50]}...>"


class DigestArticle(Document):
    """Junction document linking digests to articles."""

    digest: Link[Digest]
    article: Link[Article]
    position: int = 0

    class Settings:
        name = "digest_articles"
        use_state_management = True

    def __repr__(self) -> str:
        return f"<DigestArticle digest={self.digest} article={self.article}>"


class NotificationAttempt(Document):
    """Delivery attempt for a digest notification channel."""

    digest: Link[Digest]
    channel: str = Field(max_length=50)
    success: bool = False
    error: Optional[str] = None
    attempted_at: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "notification_attempts"
        use_state_management = True
        indexes = [
            "channel",
            "success",
            "attempted_at",
        ]

    def __repr__(self) -> str:
        return f"<NotificationAttempt {self.channel} success={self.success}>"