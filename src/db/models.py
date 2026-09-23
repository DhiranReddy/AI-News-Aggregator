"""Beanie ODM models for Vector Daily (MongoDB)."""

from datetime import datetime, timezone
from typing import Optional

from beanie import Document, Insert, Link, Replace, before_event
from pydantic import Field
from pymongo import ASCENDING, IndexModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Document):
    """Registered user with login credentials and API token."""

    email: str = Field(max_length=255)
    password_hash: str = Field(max_length=255)
    name: str = Field(max_length=255, default="")
    api_token: str = Field(max_length=128)
    token_issued_at: datetime = Field(default_factory=utcnow)
    failed_login_attempts: int = 0
    locked_until: Optional[datetime] = None
    # Hashes only: a leaked users collection must not hand out working links.
    reset_token_hash: Optional[str] = Field(None, max_length=128)
    reset_token_expires: Optional[datetime] = None
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "users"
        use_state_management = True
        indexes = [
            IndexModel([("email", ASCENDING)], unique=True, name="user_email_unique"),
            IndexModel([("api_token", ASCENDING)], unique=True, name="user_token_unique"),
        ]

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
    url: str
    categories: list[str] = Field(default_factory=list)
    # None = shared (from sources.yaml): everyone reads it, nobody edits it.
    # Otherwise the account that added it, and only their digests use it.
    user_id: Optional[str] = Field(None, max_length=128)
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
        indexes = [
            IndexModel([("url", ASCENDING)], unique=True, name="source_url_unique"),
            "user_id",
        ]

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
    url: str
    content: Optional[str] = None
    summary: Optional[str] = None
    author: Optional[str] = None
    published_at: Optional[datetime] = None
    fetched_at: datetime = Field(default_factory=utcnow)
    # AI-generated fields
    ai_summary: Optional[str] = None
    ai_categories: list[str] = Field(default_factory=list)
    relevance_score: float = 0.0
    # True when the LLM was unavailable and ai_summary/relevance_score are the
    # plain-text excerpt and default score, not real AI output.
    ai_summary_fallback: bool = False
    feedback_score: int = 0  # Development-mode aggregate reader signal: positive = more like this
    is_digested: bool = False
    # Custom metadata
    image_url: Optional[str] = None
    extra_data: dict = Field(default_factory=dict)

    class Settings:
        name = "articles"
        use_state_management = True
        indexes = [
            IndexModel([("url", ASCENDING)], unique=True, name="article_url_unique"),
            "published_at",
            "relevance_score",
            "ai_categories",
        ]

    @before_event(Insert)
    def set_fetched_at(self):
        self.fetched_at = utcnow()

    def __repr__(self) -> str:
        return f"<Article {self.title[:50]}...>"


class SavedArticle(Document):
    """A user's durable reading-list entry for an article."""

    user_id: str = Field(max_length=128)
    article_id: str = Field(max_length=128)
    note: str = Field(default="", max_length=2000)
    tags: list[str] = Field(default_factory=list, max_length=20)
    is_read: bool = False
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "saved_articles"
        use_state_management = True
        indexes = [
            IndexModel(
                [("user_id", ASCENDING), ("article_id", ASCENDING)],
                unique=True,
                name="saved_article_user_article_unique",
            ),
            "user_id",
            "created_at",
        ]

    @before_event(Insert)
    def set_created_at(self):
        self.created_at = utcnow()
        self.updated_at = utcnow()

    @before_event(Replace)
    def set_updated_at(self):
        self.updated_at = utcnow()


class Interest(Document):
    """User interest/topic to track (scoped to user if user_id is set)."""

    name: str = Field(max_length=255)
    keywords: list[str] = Field(default_factory=list)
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


class UserPreference(Document):
    """Per-user briefing settings for digest mode and alerts."""

    user_id: str = Field(max_length=128)
    digest_mode: str = Field(default="balanced", max_length=32)
    alert_keywords: list[str] = Field(default_factory=list)
    personalization_enabled: bool = True
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "user_preferences"
        use_state_management = True
        indexes = [IndexModel([("user_id", ASCENDING)], unique=True, name="user_preference_unique")]

    @before_event(Insert)
    def set_created_at(self):
        self.created_at = utcnow()
        self.updated_at = utcnow()

    @before_event(Replace)
    def set_updated_at(self):
        self.updated_at = utcnow()

    def __repr__(self) -> str:
        return f"<UserPreference user={self.user_id} mode={self.digest_mode}>"


class Digest(Document):
    """Aggregated digest sent to users."""

    title: str = Field(max_length=500)
    summary: Optional[str] = None
    category: Optional[str] = None
    user_id: Optional[str] = Field(None, max_length=128)
    article_count: int = 0
    # Direct article ID references for quick lookups.
    article_ids: list[str] = Field(default_factory=list)
    sent_via: list[str] = Field(default_factory=list)  # email, telegram, discord, slack
    created_at: datetime = Field(default_factory=utcnow)
    sent_at: Optional[datetime] = None

    async def get_articles(self) -> list["Article"]:
        """Fetch all articles linked to this digest."""
        from src.db.models import DigestArticle

        das = await DigestArticle.find({"digest.$id": self.id}).to_list()
        articles: list[Article] = []
        for da in das:
            article = await da.article.fetch()
            if isinstance(article, Article):
                articles.append(article)
        return articles

    class Settings:
        name = "digests"
        use_state_management = True
        indexes = ["user_id", "created_at"]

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
    # Denormalized from the parent digest's user_id at insert time so this
    # collection can be scoped per-user without a join on every read; None
    # means a global (YAML-interests) digest, consistent with Digest.user_id.
    user_id: Optional[str] = Field(None, max_length=128)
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
            "user_id",
        ]

    def __repr__(self) -> str:
        return f"<NotificationAttempt {self.channel} success={self.success}>"


class PipelineRun(Document):
    """Persistent audit record for a manually or scheduler-triggered scan."""

    status: str = Field(max_length=32, default="running")
    message: Optional[str] = None
    fetched_articles: int = 0
    summarized_articles: int = 0
    summarizer_failures: int = 0
    fallback_summaries: int = 0
    digests_created: int = 0
    # Per-source fetch details
    source_results: list[dict] = Field(default_factory=list)
    # Skipped articles with reasons
    skipped: list[dict] = Field(default_factory=list)
    started_at: datetime = Field(default_factory=utcnow)
    finished_at: Optional[datetime] = None

    class Settings:
        name = "pipeline_runs"
        indexes = ["status", "started_at"]


class OutboundEmail(Document):
    """A message the API queued because its own host can't reach an SMTP port.

    Render's free web services block outbound ports 25/465/587, so the API
    writes the message here and asks GitHub Actions — which already sends the
    daily digests over SMTP — to deliver it. Rows are deleted once sent, so a
    live reset link never lingers in the database.
    """

    to_email: str = Field(max_length=320)
    subject: str = Field(max_length=200)
    heading: str = Field(max_length=200)
    body: str = Field(max_length=2000)
    link: str = Field(max_length=2000)
    created_at: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "outbound_emails"
        indexes = ["created_at"]

    def __repr__(self) -> str:
        return f"<OutboundEmail to={self.to_email} subject={self.subject!r}>"
