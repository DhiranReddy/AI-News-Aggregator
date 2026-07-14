"""Source management endpoints (CRUD + YAML reload)."""

import logging

from bson import ObjectId
from fastapi import APIRouter, HTTPException

from src.api.schemas import SourceCreate, SourceResponse, SourceUpdate
from src.db.repository import SourceRepository
from src.sources_loader import get_enabled_sources

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/sources", tags=["Sources"])


@router.get("", response_model=list[SourceResponse])
async def list_sources(enabled: bool = None):
    """List all sources, optionally filtered by enabled status."""
    repo = SourceRepository()
    if enabled is not None:
        all_sources = await repo.list_sources()
        return [s for s in all_sources if s.enabled == enabled]
    return await repo.list_sources()


@router.get("/{source_id}", response_model=SourceResponse)
async def get_source(source_id: str):
    """Get a source by ID."""
    repo = SourceRepository()
    source = await repo.get_source_by_id(source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    return source


@router.post("", response_model=SourceResponse, status_code=201)
async def create_source(source: SourceCreate):
    """Create a new source."""
    repo = SourceRepository()
    existing = await repo.get_source_by_url(source.url)
    if existing:
        raise HTTPException(status_code=409, detail="Source with this URL already exists")
    return await repo.upsert_source(
        name=source.name,
        source_type=source.source_type,
        url=source.url,
        categories=source.categories,
        enabled=source.enabled,
        freshness_hours=source.freshness_hours,
        trust_weight=source.trust_weight,
        require_published_date=source.require_published_date,
    )


@router.put("/{source_id}", response_model=SourceResponse)
async def update_source(source_id: str, source: SourceUpdate):
    """Update an existing source (partial updates supported)."""
    repo = SourceRepository()
    existing = await repo.get_source_by_id(source_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Source not found")

    data = source.model_dump(exclude_unset=True)
    if "url" in data:
        other = await repo.get_source_by_url(data["url"])
        if other and str(other.id) != source_id:
            raise HTTPException(status_code=409, detail="Source with this URL already exists")

    if data:
        await existing.update({"$set": data})
        existing = await repo.get_source_by_id(source_id)
    return existing


@router.delete("/{source_id}", status_code=204)
async def delete_source(source_id: str):
    """Delete a source and its articles (including junction records)."""
    from src.db.models import Article, DigestArticle, Source

    source = await Source.get(source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")

    try:
        oid = ObjectId(source_id)
    except Exception:  # noqa: BLE001
        oid = None

    if oid is not None:
        articles = await Article.find({"source.$id": oid}).to_list()
        article_ids = [str(a.id) for a in articles]
        if article_ids:
            object_ids = [ObjectId(aid) for aid in article_ids if _is_valid(aid)]
            if object_ids:
                await DigestArticle.find({"article.$id": {"$in": object_ids}}).delete()
        await Article.find({"source.$id": oid}).delete()
    await source.delete()


def _is_valid(raw: str) -> bool:
    try:
        ObjectId(raw)
        return True
    except Exception:  # noqa: BLE001
        return False


@router.post("/reload", response_model=dict)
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
