"""Pydantic schemas for the AI News Aggregator REST API."""

from typing import Optional

from pydantic import BaseModel


class SourceResponse(BaseModel):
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

    class Config:
        from_attributes = True


class SourceCreate(BaseModel):
    name: str
    source_type: str  # rss, youtube, web
    url: str
    categories: list[str] = []
    enabled: bool = True
    freshness_hours: Optional[float] = None
    trust_weight: float = 1.0
    require_published_date: Optional[bool] = None


class SourceUpdate(BaseModel):
    """Partial update payload for a source (all fields optional)."""

    name: Optional[str] = None
    source_type: Optional[str] = None
    url: Optional[str] = None
    categories: Optional[list[str]] = None
    enabled: Optional[bool] = None
    freshness_hours: Optional[float] = None
    trust_weight: Optional[float] = None
    require_published_date: Optional[bool] = None


class ArticleResponse(BaseModel):
    id: str
    title: str
    url: str
    summary: Optional[str] = None
    author: Optional[str] = None
    published_at: Optional[str] = None
    ai_summary: Optional[str] = None
    ai_categories: list[str] = []
    relevance_score: float = 0.0
    source_name: Optional[str] = None
    image_url: Optional[str] = None

    class Config:
        from_attributes = True


class DigestResponse(BaseModel):
    id: str
    title: str
    summary: Optional[str] = None
    category: Optional[str] = None
    article_count: int = 0
    sent_via: list[str] = []
    sent_at: Optional[str] = None
    created_at: Optional[str] = None
    articles: list[dict] = []

    class Config:
        from_attributes = True


class PipelineStatus(BaseModel):
    status: str  # idle, running, success, failed
    last_run: Optional[str] = None
    message: Optional[str] = None


class InterestResponse(BaseModel):
    name: str
    keywords: list[str]
    enabled: bool
    user_id: Optional[str] = None
    id: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None

    class Config:
        from_attributes = True


class InterestCreate(BaseModel):
    """Partial create payload for an interest (frontend sends name/keywords/enabled)."""

    name: str
    keywords: list[str] = []
    enabled: bool = True
    user_id: Optional[str] = None


class NotifierStatus(BaseModel):
    name: str
    configured: bool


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
    channel: str  # telegram, slack, discord
    config_data: dict
    enabled: bool
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class NotifierConfigCreate(BaseModel):
    """Create or update a notifier configuration."""

    channel: str  # telegram, slack, discord
    config_data: dict
    enabled: bool = True