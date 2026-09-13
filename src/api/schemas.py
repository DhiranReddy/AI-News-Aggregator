"""Pydantic schemas for the Vector Daily REST API."""

import ipaddress
from typing import Literal, Optional
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _validate_source_url(value: Optional[str]) -> Optional[str]:
    """Allow only public HTTP(S) source URLs; block obvious SSRF targets."""
    if value is None:
        return value
    parsed = urlsplit(value.strip())
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username
        or parsed.password
    ):
        raise ValueError("Source URL must be a plain HTTP(S) URL")
    if parsed.hostname.lower() == "localhost" or parsed.hostname.lower().endswith(".local"):
        raise ValueError("Source URL must not target a private or local address")
    try:
        address = ipaddress.ip_address(parsed.hostname)
        if not address.is_global:
            raise ValueError("Source URL must not target a private or local address")
    except ValueError as exc:
        if "must not target" in str(exc):
            raise
    return value.strip()


class SourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    source_type: str
    url: str
    categories: list[str]
    enabled: bool
    freshness_hours: Optional[float] = None
    trust_weight: float = 1.0
    require_published_date: Optional[bool] = None
    last_fetch_at: Optional[str] = None
    last_success_at: Optional[str] = None
    last_error: Optional[str] = None
    last_item_count: int = 0
    created_at: Optional[str] = None
    health_status: Optional[str] = None


class SourceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    source_type: Literal["rss", "youtube", "web"]
    url: str = Field(max_length=2048)
    categories: list[str] = Field(default_factory=list, max_length=20)
    enabled: bool = True
    freshness_hours: Optional[float] = Field(None, gt=0, le=24 * 31)
    trust_weight: float = Field(1.0, ge=0.1, le=5.0)
    require_published_date: Optional[bool] = None

    _source_url = field_validator("url")(_validate_source_url)

    @model_validator(mode="after")
    def _default_lower_trust_for_web_scraping(self) -> "SourceCreate":
        """Web-scraped sources default to lower trust than RSS/YouTube.

        Heuristic HTML scraping (see WebFetcher) is materially less reliable
        than parsing a real feed, so it should rank lower in digests unless
        the caller explicitly overrides trust_weight.
        """
        if self.source_type == "web" and "trust_weight" not in self.model_fields_set:
            self.trust_weight = 0.85
        return self


class SourceUpdate(BaseModel):
    """Partial update payload for a source (all fields optional)."""

    name: Optional[str] = Field(None, min_length=1, max_length=255)
    source_type: Optional[Literal["rss", "youtube", "web"]] = None
    url: Optional[str] = Field(None, max_length=2048)
    categories: Optional[list[str]] = Field(None, max_length=20)
    enabled: Optional[bool] = None
    freshness_hours: Optional[float] = Field(None, gt=0, le=24 * 31)
    trust_weight: Optional[float] = Field(None, ge=0.1, le=5.0)
    require_published_date: Optional[bool] = None

    _source_url = field_validator("url")(_validate_source_url)


class ArticleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    title: str
    url: str
    summary: Optional[str] = None
    author: Optional[str] = None
    published_at: Optional[str] = None
    ai_summary: Optional[str] = None
    ai_categories: list[str] = []
    relevance_score: float = 0.0
    feedback_score: int = 0
    source_name: Optional[str] = None
    image_url: Optional[str] = None


class ArticleFeedback(BaseModel):
    direction: str

    @field_validator("direction")
    @classmethod
    def valid_direction(cls, value: str) -> str:
        if value not in {"more", "less"}:
            raise ValueError("Direction must be 'more' or 'less'")
        return value


class SavedArticleCreate(BaseModel):
    article_id: str = Field(min_length=1, max_length=128)
    note: str = Field(default="", max_length=2000)
    tags: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, value: list[str]) -> list[str]:
        return list(dict.fromkeys(tag.strip() for tag in value if tag.strip()))


class SavedArticleUpdate(BaseModel):
    note: Optional[str] = Field(None, max_length=2000)
    tags: Optional[list[str]] = Field(None, max_length=20)
    is_read: Optional[bool] = None

    _clean_tags = field_validator("tags")(SavedArticleCreate.clean_tags)


class SavedArticleResponse(BaseModel):
    id: str
    article: ArticleResponse
    note: str = ""
    tags: list[str] = []
    is_read: bool = False
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class DigestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    title: str
    summary: Optional[str] = None
    category: Optional[str] = None
    user_id: Optional[str] = None
    article_count: int = 0
    sent_via: list[str] = []
    sent_at: Optional[str] = None
    created_at: Optional[str] = None
    articles: list[dict] = []


class PipelineStatus(BaseModel):
    status: str  # idle, running, success, failed
    last_run: Optional[str] = None
    message: Optional[str] = None


class PipelineRunResponse(BaseModel):
    id: str
    status: str
    message: Optional[str] = None
    fetched_articles: int = 0
    summarized_articles: int = 0
    summarizer_failures: int = 0
    fallback_summaries: int = 0
    digests_created: int = 0
    source_results: list[dict] = []
    skipped: list[dict] = []
    started_at: Optional[str] = None
    finished_at: Optional[str] = None


class InterestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    name: str
    keywords: list[str]
    enabled: bool
    user_id: Optional[str] = None
    id: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class UserPreferenceResponse(BaseModel):
    """User-scoped briefing preferences."""

    user_id: str
    digest_mode: str = "balanced"
    digest_schedule: str = "morning"
    digest_timezone: str = "UTC+00"
    alert_keywords: list[str] = []
    personalization_enabled: bool = True
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class UserPreferenceUpdate(BaseModel):
    digest_mode: Optional[str] = Field(None, min_length=1, max_length=32)
    digest_schedule: Optional[str] = Field(None, min_length=1, max_length=32)
    digest_timezone: Optional[str] = Field(None, min_length=1, max_length=32)
    alert_keywords: Optional[list[str]] = Field(None, max_length=20)
    personalization_enabled: Optional[bool] = None

    @field_validator("alert_keywords")
    @classmethod
    def clean_alert_keywords(cls, value: Optional[list[str]]) -> Optional[list[str]]:
        if value is None:
            return value
        cleaned = list(
            dict.fromkeys(keyword.strip() for keyword in value if keyword and keyword.strip())
        )
        return cleaned


class InterestCreate(BaseModel):
    """Partial create payload for an interest (frontend sends name/keywords/enabled)."""

    name: str = Field(min_length=1, max_length=80)
    keywords: list[str] = Field(default_factory=list, max_length=30)
    enabled: bool = True
    user_id: Optional[str] = None

    @field_validator("keywords")
    @classmethod
    def clean_keywords(cls, value: list[str]) -> list[str]:
        cleaned = list(dict.fromkeys(keyword.strip() for keyword in value if keyword.strip()))
        if not cleaned:
            raise ValueError("Add at least one keyword")
        if any(len(keyword) > 80 for keyword in cleaned):
            raise ValueError("Keywords must be 80 characters or fewer")
        return cleaned


class NotifierStatus(BaseModel):
    name: str
    configured: bool
    # Masked global (.env-configured) values, present only when `configured`
    # is true — lets the UI show what's actually delivering when a user
    # hasn't set up their own per-user config for this channel.
    config_data: dict = {}


class NotificationAttemptResponse(BaseModel):
    id: str
    digest_id: str
    channel: str
    success: bool
    error: Optional[str] = None
    attempted_at: Optional[str] = None


class HealthResponse(BaseModel):
    status: str
    database: str
    sources_count: int
    notifiers: list[NotifierStatus]
    unhealthy_sources: int = 0


class SourceHealthResponse(BaseModel):
    id: str
    name: str
    source_type: str
    url: str
    enabled: bool
    health_status: str
    consecutive_failures: int
    total_fetches: int
    total_successes: int
    last_fetch_at: Optional[str] = None
    last_success_at: Optional[str] = None
    last_error: Optional[str] = None
    last_item_count: int = 0
    avg_item_count: float = 0.0


class PaginatedResponse(BaseModel):
    items: list[dict]
    total: int
    page: int
    page_size: int
    total_pages: int


class UserResponse(BaseModel):
    """Public user profile."""

    id: str
    email: str
    name: str
    api_token: str
    created_at: Optional[str] = None


class NotifierConfigResponse(BaseModel):
    """Per-user notifier configuration."""

    id: Optional[str] = None
    user_id: str
    channel: str  # telegram, slack, discord, email
    config_data: dict
    enabled: bool
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class NotifierConfigCreate(BaseModel):
    """Create or update a notifier configuration."""

    channel: Literal["telegram", "slack", "discord", "email"]
    config_data: dict
    enabled: bool = True
