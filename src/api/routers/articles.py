"""Article listing and retrieval endpoints."""

import logging
from typing import Optional

from bson import ObjectId
from fastapi import APIRouter, HTTPException, Query

from src.api.schemas import ArticleFeedback, ArticleResponse, PaginatedResponse
from src.api.state import _fetch_linked_document
from src.db.models import Article
from src.db.repository import ArticleRepository, SourceRepository

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/articles", tags=["Articles"])


async def _build_article_response(a) -> ArticleResponse:
    source_name = "Unknown"
    if a.source:
        source = await _fetch_linked_document(a.source)
        source_name = source.name if source else "Unknown"
    return ArticleResponse(
        id=str(a.id),
        title=a.title,
        url=a.url,
        summary=a.summary,
        author=a.author,
        published_at=str(a.published_at) if a.published_at else None,
        ai_summary=a.ai_summary,
        ai_categories=a.ai_categories or [],
        relevance_score=a.relevance_score or 0.0,
        feedback_score=a.feedback_score or 0,
        source_name=source_name,
        image_url=a.image_url,
    )


def _to_object_id(raw: str) -> Optional[ObjectId]:
    try:
        return ObjectId(raw)
    except Exception:  # noqa: BLE001
        return None


@router.get("", response_model=PaginatedResponse)
async def list_articles(
    source_id: Optional[str] = Query(None, description="Filter by source ID"),
    category: Optional[str] = Query(None, description="Filter by AI category"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    digested: Optional[bool] = Query(None, description="Filter by digested status"),
):
    """List articles with optional filters and pagination."""
    if category:
        repo = ArticleRepository()
        articles = await repo.get_articles_by_category(category, limit=page_size)
        total = len(articles)
    else:
        filter_dict: dict = {}
        if source_id:
            oid = _to_object_id(source_id)
            if oid is not None:
                filter_dict["source.$id"] = oid
        if digested is not None:
            filter_dict["is_digested"] = digested
        total = await Article.find(filter_dict).count()
        skip = (page - 1) * page_size
        query = Article.find(filter_dict).sort(-Article.published_at).skip(skip).limit(page_size)
        articles = await query.to_list()

    source_ids = {str(a.source.id) for a in articles if a.source}
    source_repo = SourceRepository()
    source_names = {}
    for sid in source_ids:
        source = await source_repo.get_source_by_id(sid)
        if source:
            source_names[sid] = source.name

    result = [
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
            feedback_score=a.feedback_score or 0,
            source_name=source_names.get(str(a.source.id), "Unknown") if a.source else "Unknown",
            image_url=a.image_url,
        )
        for a in articles
    ]

    return PaginatedResponse(
        items=[r.model_dump() for r in result],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, (total + page_size - 1) // page_size),
    )


@router.get("/{article_id}", response_model=ArticleResponse)
async def get_article(article_id: str):
    """Get a single article by ID."""
    article = await Article.get(article_id)
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    return await _build_article_response(article)


@router.post("/{article_id}/feedback", response_model=ArticleResponse)
async def record_article_feedback(article_id: str, feedback: ArticleFeedback):
    """Record a development-mode aggregate preference signal for an article."""
    article = await Article.get(article_id)
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    delta = 1 if feedback.direction == "more" else -1
    article.feedback_score = max(-20, min(20, (article.feedback_score or 0) + delta))
    await article.save()
    return await _build_article_response(article)
