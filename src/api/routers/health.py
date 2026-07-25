"""Health, source-health, and interests endpoints."""

import logging

from fastapi import APIRouter, Depends, HTTPException, status

from src.api.routers.auth import get_current_admin
from src.api.schemas import (
    HealthResponse,
    NotifierStatus,
    SourceHealthResponse,
)
from src.db import session
from src.db.repository import SourceRepository
from src.notifiers.factory import get_configured_notifiers

logger = logging.getLogger(__name__)
router = APIRouter(tags=["System"])


@router.get("/health/ready")
async def readiness_check():
    """Readiness probe that verifies the database can answer a request."""
    if session.client is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database client unavailable",
        )
    try:
        await session.client.admin.command("ping")
    except Exception as exc:  # noqa: BLE001
        logger.warning("Readiness probe failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable",
        ) from exc
    return {"status": "ready"}


@router.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint."""
    try:
        repo = SourceRepository()
        sources = await repo.list_sources()
        unhealthy = [s for s in sources if s.health_status == "unhealthy"]
        db_ok = "connected"
    except Exception:  # noqa: BLE001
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


@router.get("/sources/health", response_model=list[SourceHealthResponse])
async def list_source_health(_=Depends(get_current_admin)):
    """List health status for all sources."""
    repo = SourceRepository()
    sources = await repo.list_sources()
    return [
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
        for s in sources
    ]
