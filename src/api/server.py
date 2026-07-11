"""FastAPI REST API for the AI News Aggregator."""

import logging
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from src.config import config
from src.db.repository import ArticleRepository, DigestRepository, SourceRepository
from src.db.session import close_db, init_db
from src.notifiers.factory import get_configured_notifiers
from src.pipeline import NewsPipeline
from src.sources_loader import get_enabled_sources, get_user_interests

logger = logging.getLogger(__name__)

# --- Pydantic Schemas ---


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


# --- Pipeline State ---

_pipeline_running = False
_pipeline_last_run: Optional[str] = None
_pipeline_last_status = "idle"
_pipeline_last_message: Optional[str] = None


async def _fetch_linked_document(link):
    """Resolve a Beanie Link if needed, otherwise return the document."""
    if not link:
        return None
    if hasattr(link, "fetch"):
        return await link.fetch()
    return link


async def _article_source_name(article) -> Optional[str]:
    source = await _fetch_linked_document(article.source)
    return source.name if source else None


async def _digest_article_payload(digest_article) -> Optional[dict]:
    article = await _fetch_linked_document(digest_article.article)
    if not article:
        return None
    return {
        "id": str(article.id),
        "title": article.title,
        "url": article.url,
        "ai_summary": article.ai_summary,
        "relevance_score": article.relevance_score,
    }


# --- App ---


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize DB on startup."""
    logger.info("Starting API server...")
    await init_db()
    try:
        yield
    finally:
        logger.info("Shutting down API server...")
        await close_db()


app = FastAPI(
    title="AI News Aggregator API",
    description=(
        "REST API for managing news sources, articles, "
        "digests, and triggering the aggregation pipeline."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.app.cors_origins,
    allow_credentials=config.app.cors_origins != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- Health & Info ---


@app.get("/api/v1/health", response_model=HealthResponse, tags=["System"])
async def health_check():
    """Health check endpoint."""
    try:
        repo = SourceRepository()
        sources = await repo.list_sources()
        unhealthy = [s for s in sources if s.health_status == "unhealthy"]
        db_ok = "connected"
    except Exception:
        db_ok = "disconnected"
        sources = []
        unhealthy = []

    notifiers = [
        NotifierStatus(
            name=n.__class__.__name__.replace("Notifier", ""),
            configured=n.is_configured(),
        )
        for n in get_configured_notifiers()
    ]

    return HealthResponse(
        status="ok",
        database=db_ok,
        sources_count=len(sources),
        notifiers=notifiers,
        unhealthy_sources=len(unhealthy),
    )


@app.get("/api/v1/sources/health", response_model=list[SourceHealthResponse], tags=["Sources"])
async def list_source_health():
    """List health status for all sources."""
    repo = SourceRepository()
    sources = await repo.list_sources()
    result = []
    for s in sources:
        result.append(
            SourceHealthResponse(
                id=str(s.id),
                name=s.name,
                source_type=s.source_type,
                url=s.url,
                enabled=s.enabled,
                health_status=s.health_status or "unknown",
                consecutive_failures=s.consecutive_failures or 0,
                total_fetches=s.total_fetches or 0,
                total_successes=s.total_successes or 0,
                last_fetch_at=str(s.last_fetch_at) if s.last_fetch_at else None,
                last_success_at=str(s.last_success_at) if s.last_success_at else None,
                last_error=s.last_error[:500] if s.last_error else None,
                last_item_count=s.last_item_count or 0,
                avg_item_count=s.avg_item_count or 0.0,
            )
        )
    return result


@app.get("/api/v1/interests", response_model=list[InterestResponse], tags=["System"])
async def list_interests():
    """List configured user interests."""
    return [InterestResponse(**i) for i in get_user_interests()]


# --- Sources ---


@app.get("/api/v1/sources", response_model=list[SourceResponse], tags=["Sources"])
async def list_sources(enabled: Optional[bool] = None):
    """List all sources, optionally filtered by enabled status."""
    repo = SourceRepository()
    if enabled is not None:
        all_sources = await repo.list_sources()
        return [s for s in all_sources if s.enabled == enabled]
    return await repo.list_sources()


@app.get("/api/v1/sources/{source_id}", response_model=SourceResponse, tags=["Sources"])
async def get_source(source_id: str):
    """Get a source by ID."""
    repo = SourceRepository()
    source = await repo.get_source_by_id(source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    return source


@app.post("/api/v1/sources", response_model=SourceResponse, status_code=201, tags=["Sources"])
async def create_source(source: SourceCreate):
    """Create a new source."""
    repo = SourceRepository()
    existing = await repo.get_source_by_url(source.url)
    if existing:
        raise HTTPException(status_code=409, detail="Source with this URL already exists")
    result = await repo.upsert_source(
        name=source.name,
        source_type=source.source_type,
        url=source.url,
        categories=source.categories,
        enabled=source.enabled,
        freshness_hours=source.freshness_hours,
        trust_weight=source.trust_weight,
        require_published_date=source.require_published_date,
    )
    return result


@app.put("/api/v1/sources/{source_id}", response_model=SourceResponse, tags=["Sources"])
async def update_source(source_id: str, source: SourceCreate):
    """Update an existing source."""
    repo = SourceRepository()
    existing = await repo.get_source_by_id(source_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Source not found")
    result = await repo.upsert_source(
        name=source.name,
        source_type=source.source_type,
        url=source.url,
        categories=source.categories,
        enabled=source.enabled,
        freshness_hours=source.freshness_hours,
        trust_weight=source.trust_weight,
        require_published_date=source.require_published_date,
    )
    return result


@app.delete("/api/v1/sources/{source_id}", status_code=204, tags=["Sources"])
async def delete_source(source_id: str):
    """Delete a source and its articles (including junction records)."""
    from src.db.models import Article, DigestArticle, Source

    source = await Source.get(source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")

    # Delete associated DigestArticle junction records
    articles = await Article.find({"source.$id": source_id}).to_list()
    article_ids = [str(a.id) for a in articles]
    if article_ids:
        await DigestArticle.find({"article.$id": {"$in": article_ids}}).delete()

    # Delete associated articles
    await Article.find({"source.$id": source_id}).delete()
    # Delete the source
    await source.delete()


# --- Articles ---


@app.get("/api/v1/articles", response_model=PaginatedResponse, tags=["Articles"])
async def list_articles(
    source_id: Optional[str] = Query(None, description="Filter by source ID"),
    category: Optional[str] = Query(None, description="Filter by AI category"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    digested: Optional[bool] = Query(None, description="Filter by digested status"),
):
    """List articles with optional filters and pagination."""
    from src.db.models import Article

    if category:
        repo = ArticleRepository()
        articles = await repo.get_articles_by_category(category, limit=page_size)
        total = len(articles)
    else:
        filter_dict: dict = {}
        if source_id:
            filter_dict["source.$id"] = source_id
        if digested is not None:
            filter_dict["is_digested"] = digested
        total = await Article.find(filter_dict).count()
        skip = (page - 1) * page_size
        query = Article.find(filter_dict).sort(-Article.published_at).skip(skip).limit(page_size)
        articles = await query.to_list()

    # Pre-fetch all source names in one batch to avoid N+1
    source_ids = set()
    for a in articles:
        if a.source:
            source_ids.add(str(a.source.id))
    source_repo = SourceRepository()
    source_names = {}
    for sid in source_ids:
        source = await source_repo.get_source_by_id(sid)
        if source:
            source_names[sid] = source.name

    result = []
    for a in articles:
        source_name = source_names.get(str(a.source.id), "Unknown") if a.source else "Unknown"
        result.append(
            ArticleResponse(
                id=str(a.id),
                title=a.title,
                url=a.url,
                summary=a.summary,
                author=a.author,
                published_at=str(a.published_at) if a.published_at else None,
                ai_summary=a.ai_summary,
                ai_categories=a.ai_categories or [],
                relevance_score=a.relevance_score or 0.0,
                source_name=source_name,
                image_url=a.image_url,
            )
        )

    return PaginatedResponse(
        items=[r.model_dump() for r in result],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, (total + page_size - 1) // page_size),
    )


@app.get("/api/v1/articles/{article_id}", response_model=ArticleResponse, tags=["Articles"])
async def get_article(article_id: str):
    """Get a single article by ID."""
    from src.db.models import Article

    article = await Article.get(article_id)
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")

    source_name = await _article_source_name(article)
    return ArticleResponse(
        id=str(article.id),
        title=article.title,
        url=article.url,
        summary=article.summary,
        author=article.author,
        published_at=str(article.published_at) if article.published_at else None,
        ai_summary=article.ai_summary,
        ai_categories=article.ai_categories or [],
        relevance_score=article.relevance_score or 0.0,
        source_name=source_name,
        image_url=article.image_url,
    )


# --- Digests ---


@app.get("/api/v1/digests", response_model=list[DigestResponse], tags=["Digests"])
async def list_digests(limit: int = Query(10, ge=1, le=50)):
    """List recent digests."""
    repo = DigestRepository()
    digests = await repo.get_recent_digests(limit=limit)

    result = []
    for digest in digests:
        # Fetch associated digest articles
        from src.db.models import DigestArticle

        das = await DigestArticle.find({"digest.$id": digest.id}).to_list()
        articles = []
        for da in das:
            article_payload = await _digest_article_payload(da)
            if article_payload:
                articles.append(article_payload)
        result.append(
            DigestResponse(
                id=str(digest.id),
                title=digest.title,
                summary=digest.summary,
                category=digest.category,
                article_count=digest.article_count or 0,
                sent_via=digest.sent_via or [],
                sent_at=str(digest.sent_at) if digest.sent_at else None,
                created_at=str(digest.created_at) if digest.created_at else None,
                articles=articles,
            )
        )
    return result


@app.get("/api/v1/digests/{digest_id}", response_model=DigestResponse, tags=["Digests"])
async def get_digest(digest_id: str):
    """Get a single digest by ID."""
    from src.db.models import Digest, DigestArticle

    digest = await Digest.get(digest_id)
    if not digest:
        raise HTTPException(status_code=404, detail="Digest not found")

    das = await DigestArticle.find({"digest.$id": digest.id}).to_list()
    articles = []
    for da in das:
        article_payload = await _digest_article_payload(da)
        if article_payload:
            articles.append(article_payload)

    return DigestResponse(
        id=str(digest.id),
        title=digest.title,
        summary=digest.summary,
        category=digest.category,
        article_count=digest.article_count or 0,
        sent_via=digest.sent_via or [],
        sent_at=str(digest.sent_at) if digest.sent_at else None,
        created_at=str(digest.created_at) if digest.created_at else None,
        articles=articles,
    )


# --- Pipeline ---


@app.get("/api/v1/pipeline/status", response_model=PipelineStatus, tags=["Pipeline"])
async def get_pipeline_status():
    """Get the current pipeline status."""
    return PipelineStatus(
        status=_pipeline_last_status,
        last_run=_pipeline_last_run,
        message=_pipeline_last_message,
    )


@app.post("/api/v1/pipeline/run", response_model=PipelineStatus, tags=["Pipeline"])
async def trigger_pipeline():
    """Trigger the news aggregation pipeline manually."""
    global _pipeline_running, _pipeline_last_run, _pipeline_last_status, _pipeline_last_message

    if _pipeline_running:
        raise HTTPException(status_code=409, detail="Pipeline is already running")

    _pipeline_running = True
    _pipeline_last_status = "running"

    try:
        pipeline = NewsPipeline()
        await pipeline.run_once()
        _pipeline_last_status = "success"
        _pipeline_last_message = "Pipeline completed successfully"
    except Exception as e:
        _pipeline_last_status = "failed"
        _pipeline_last_message = str(e)
        logger.exception("Pipeline run failed")
    finally:
        _pipeline_running = False
        _pipeline_last_run = datetime.now().isoformat()

    return PipelineStatus(
        status=_pipeline_last_status,
        last_run=_pipeline_last_run,
        message=_pipeline_last_message,
    )


@app.post("/api/v1/pipeline/preview", response_model=list[dict], tags=["Pipeline"])
async def preview_pipeline():
    """Run the pipeline without sending notifications or marking articles digested."""
    pipeline = NewsPipeline()
    return await pipeline.preview()


# --- Notifiers ---


@app.get("/api/v1/notifiers", response_model=list[NotifierStatus], tags=["Notifiers"])
async def list_notifiers():
    """List all available notifiers and their configuration status."""
    return [
        NotifierStatus(
            name=n.__class__.__name__.replace("Notifier", ""),
            configured=n.is_configured(),
        )
        for n in get_configured_notifiers()
    ]


@app.get(
    "/api/v1/notification-attempts",
    response_model=list[NotificationAttemptResponse],
    tags=["Notifiers"],
)
async def list_notification_attempts(limit: int = Query(50, ge=1, le=200)):
    """List recent notification delivery attempts."""
    from src.db.models import NotificationAttempt

    attempts = await NotificationAttempt.find().sort(-NotificationAttempt.attempted_at).limit(limit).to_list()
    result = []
    for attempt in attempts:
        digest = await _fetch_linked_document(attempt.digest)
        result.append(
            NotificationAttemptResponse(
                id=str(attempt.id),
                digest_id=str(digest.id) if digest else "",
                channel=attempt.channel,
                success=attempt.success,
                error=attempt.error,
                attempted_at=str(attempt.attempted_at) if attempt.attempted_at else None,
            )
        )
    return result


# --- Config YAML Reload ---


@app.post("/api/v1/sources/reload", response_model=dict, tags=["Sources"])
async def reload_sources():
    """Reload sources from the YAML config file into the database."""
    repo = SourceRepository()
    sources = get_enabled_sources()
    count = 0
    for src in sources:
        await repo.upsert_source(
            name=src["name"],
            source_type=src["type"],
            url=src["url"],
            categories=src.get("categories", []),
            enabled=src.get("enabled", True),
            freshness_hours=src.get("freshness_hours"),
            trust_weight=float(src.get("trust_weight", 1.0)),
            require_published_date=src.get("require_published_date"),
        )
        count += 1
    return {"message": f"Reloaded {count} sources from config", "count": count}
