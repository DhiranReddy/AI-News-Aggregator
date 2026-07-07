"""FastAPI REST API for the AI News Aggregator."""

import logging
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.repository import ArticleRepository, DigestRepository, SourceRepository
from src.db.session import get_session, init_db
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
    created_at: Optional[str] = None

    class Config:
        from_attributes = True


class SourceCreate(BaseModel):
    name: str
    source_type: str  # rss, youtube, web
    url: str
    categories: list[str] = []
    enabled: bool = True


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


class HealthResponse(BaseModel):
    status: str
    database: str
    sources_count: int
    notifiers: list[NotifierStatus]


# --- Pipeline State ---

_pipeline_running = False
_pipeline_last_run: Optional[str] = None
_pipeline_last_status = "idle"
_pipeline_last_message: Optional[str] = None


# --- Dependencies ---


async def get_db() -> AsyncSession:
    async for session in get_session():
        yield session


# --- App ---


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize DB on startup."""
    logger.info("Starting API server...")
    await init_db()
    yield
    logger.info("Shutting down API server...")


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
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- Health & Info ---


@app.get("/api/v1/health", response_model=HealthResponse, tags=["System"])
async def health_check(db: AsyncSession = Depends(get_db)):
    """Health check endpoint."""
    try:
        repo = SourceRepository(db)
        sources = await repo.list_sources()
        db_ok = "connected"
    except Exception:
        db_ok = "disconnected"
        sources = []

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
    )


@app.get("/api/v1/interests", response_model=list[InterestResponse], tags=["System"])
async def list_interests():
    """List configured user interests."""
    return [InterestResponse(**i) for i in get_user_interests()]


# --- Sources ---


@app.get("/api/v1/sources", response_model=list[SourceResponse], tags=["Sources"])
async def list_sources(enabled: Optional[bool] = None, db: AsyncSession = Depends(get_db)):
    """List all sources, optionally filtered by enabled status."""
    repo = SourceRepository(db)
    if enabled is not None:
        all_sources = await repo.list_sources()
        return [s for s in all_sources if s.enabled == enabled]
    return await repo.list_sources()


@app.get("/api/v1/sources/{source_id}", response_model=SourceResponse, tags=["Sources"])
async def get_source(source_id: str, db: AsyncSession = Depends(get_db)):
    """Get a source by ID."""
    repo = SourceRepository(db)
    source = await repo.get_source_by_id(source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    return source


@app.post("/api/v1/sources", response_model=SourceResponse, status_code=201, tags=["Sources"])
async def create_source(source: SourceCreate, db: AsyncSession = Depends(get_db)):
    """Create a new source."""
    repo = SourceRepository(db)
    existing = await repo.get_source_by_url(source.url)
    if existing:
        raise HTTPException(status_code=409, detail="Source with this URL already exists")
    result = await repo.upsert_source(
        name=source.name,
        source_type=source.source_type,
        url=source.url,
        categories=source.categories,
        enabled=source.enabled,
    )
    await db.commit()
    return result


@app.put("/api/v1/sources/{source_id}", response_model=SourceResponse, tags=["Sources"])
async def update_source(source_id: str, source: SourceCreate, db: AsyncSession = Depends(get_db)):
    """Update an existing source."""
    repo = SourceRepository(db)
    existing = await repo.get_source_by_id(source_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Source not found")
    result = await repo.upsert_source(
        name=source.name,
        source_type=source.source_type,
        url=source.url,
        categories=source.categories,
        enabled=source.enabled,
    )
    await db.commit()
    return result


@app.delete("/api/v1/sources/{source_id}", status_code=204, tags=["Sources"])
async def delete_source(source_id: str, db: AsyncSession = Depends(get_db)):
    """Delete a source and its articles."""
    repo = SourceRepository(db)
    source = await repo.get_source_by_id(source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    await db.delete(source)
    await db.commit()


# --- Articles ---


@app.get("/api/v1/articles", response_model=list[ArticleResponse], tags=["Articles"])
async def list_articles(
    source_id: Optional[str] = Query(None, description="Filter by source ID"),
    category: Optional[str] = Query(None, description="Filter by AI category"),
    limit: int = Query(20, ge=1, le=100, description="Number of articles to return"),
    digested: Optional[bool] = Query(None, description="Filter by digested status"),
    db: AsyncSession = Depends(get_db),
):
    """List articles with optional filters."""
    repo = ArticleRepository(db)

    if category:
        articles = await repo.get_articles_by_category(category, limit=limit)
    else:
        # Get recent articles from DB
        from sqlalchemy import desc, select

        from src.db.models import Article

        query = select(Article).order_by(desc(Article.published_at)).limit(limit)
        if source_id:
            query = query.where(Article.source_id == source_id)
        if digested is not None:
            query = query.where(Article.is_digested == digested)

        result = await db.execute(query)
        articles = list(result.scalars().all())

    return [
        ArticleResponse(
            id=a.id,
            title=a.title,
            url=a.url,
            summary=a.summary,
            author=a.author,
            published_at=str(a.published_at) if a.published_at else None,
            ai_summary=a.ai_summary,
            ai_categories=a.ai_categories or [],
            relevance_score=a.relevance_score or 0.0,
            source_name=a.source.name if a.source else None,
            image_url=a.image_url,
        )
        for a in articles
    ]


@app.get("/api/v1/articles/{article_id}", response_model=ArticleResponse, tags=["Articles"])
async def get_article(article_id: str, db: AsyncSession = Depends(get_db)):
    """Get a single article by ID."""
    from sqlalchemy import select

    from src.db.models import Article

    result = await db.execute(select(Article).where(Article.id == article_id))
    article = result.scalar_one_or_none()
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")

    return ArticleResponse(
        id=article.id,
        title=article.title,
        url=article.url,
        summary=article.summary,
        author=article.author,
        published_at=str(article.published_at) if article.published_at else None,
        ai_summary=article.ai_summary,
        ai_categories=article.ai_categories or [],
        relevance_score=article.relevance_score or 0.0,
        source_name=article.source.name if article.source else None,
        image_url=article.image_url,
    )


# --- Digests ---


@app.get("/api/v1/digests", response_model=list[DigestResponse], tags=["Digests"])
async def list_digests(limit: int = Query(10, ge=1, le=50), db: AsyncSession = Depends(get_db)):
    """List recent digests."""
    repo = DigestRepository(db)
    digests = await repo.get_recent_digests(limit=limit)

    result = []
    for digest in digests:
        articles = []
        for da in digest.articles:
            if da.article:
                articles.append(
                    {
                        "id": da.article.id,
                        "title": da.article.title,
                        "url": da.article.url,
                        "ai_summary": da.article.ai_summary,
                        "relevance_score": da.article.relevance_score,
                    }
                )
        result.append(
            DigestResponse(
                id=digest.id,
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
async def get_digest(digest_id: str, db: AsyncSession = Depends(get_db)):
    """Get a single digest by ID."""
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload

    from src.db.models import Digest, DigestArticle

    result = await db.execute(
        select(Digest)
        .where(Digest.id == digest_id)
        .options(selectinload(Digest.articles).selectinload(DigestArticle.article))
    )
    digest = result.scalar_one_or_none()
    if not digest:
        raise HTTPException(status_code=404, detail="Digest not found")

    articles = []
    for da in digest.articles:
        if da.article:
            articles.append(
                {
                    "id": da.article.id,
                    "title": da.article.title,
                    "url": da.article.url,
                    "ai_summary": da.article.ai_summary,
                    "relevance_score": da.article.relevance_score,
                }
            )

    return DigestResponse(
        id=digest.id,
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


# --- Config YAML Reload ---


@app.post("/api/v1/sources/reload", response_model=dict, tags=["Sources"])
async def reload_sources(db: AsyncSession = Depends(get_db)):
    """Reload sources from the YAML config file into the database."""

    repo = SourceRepository(db)
    sources = get_enabled_sources()
    count = 0
    for src in sources:
        await repo.upsert_source(
            name=src["name"],
            source_type=src["type"],
            url=src["url"],
            categories=src.get("categories", []),
            enabled=src.get("enabled", True),
        )
        count += 1
    await db.commit()
    return {"message": f"Reloaded {count} sources from config", "count": count}
