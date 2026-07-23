"""Digest listing and retrieval endpoints."""

import logging
from typing import Optional

from bson import ObjectId
from fastapi import APIRouter, Header, HTTPException, Query

from src.api.schemas import DigestResponse
from src.api.state import _fetch_linked_document
from src.db.models import Article, Digest, DigestArticle, User
from src.db.repository import DigestRepository

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/digests", tags=["Digests"])


async def _digest_article_payload(digest_article) -> Optional[dict]:
    article = await _fetch_linked_document(digest_article.article)
    if not isinstance(article, Article):
        return None
    return {
        "id": str(article.id),
        "title": article.title,
        "url": article.url,
        "ai_summary": article.ai_summary,
        "relevance_score": article.relevance_score,
    }


async def _build_digest_response(digest) -> DigestResponse:
    digest_oid = digest.id
    try:
        digest_oid = ObjectId(digest_oid)
    except Exception:  # noqa: BLE001
        pass
    das = await DigestArticle.find({"digest.$id": digest_oid}).to_list()
    articles = []
    for da in das:
        payload = await _digest_article_payload(da)
        if payload:
            articles.append(payload)
    return DigestResponse(
        id=str(digest.id),
        title=digest.title,
        summary=digest.summary,
        category=digest.category,
        user_id=digest.user_id,
        article_count=digest.article_count or 0,
        sent_via=digest.sent_via or [],
        sent_at=str(digest.sent_at) if digest.sent_at else None,
        created_at=str(digest.created_at) if digest.created_at else None,
        articles=articles,
    )


async def _optional_user_id(authorization: str = Header("")) -> str | None:
    if not authorization.startswith("Bearer "):
        return None
    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        return None
    user = await User.find_one({"api_token": token})
    return str(user.id) if user else None


@router.get("", response_model=list[DigestResponse])
async def list_digests(
    limit: int = Query(10, ge=1, le=50),
    authorization: str = Header(""),
):
    """List recent digests."""
    repo = DigestRepository()
    digests = await repo.get_recent_digests(
        limit=limit,
        user_id=await _optional_user_id(authorization),
    )
    return [await _build_digest_response(d) for d in digests]


@router.get("/{digest_id}", response_model=DigestResponse)
async def get_digest(digest_id: str):
    """Get a single digest by ID."""
    digest = await Digest.get(digest_id)
    if not digest:
        raise HTTPException(status_code=404, detail="Digest not found")
    return await _build_digest_response(digest)
