"""Notifier status and notification-attempt endpoints."""

import logging

from fastapi import APIRouter, Query

from src.api.schemas import NotificationAttemptResponse, NotifierStatus
from src.api.state import _fetch_linked_document
from src.db.models import NotificationAttempt
from src.notifiers.factory import get_configured_notifiers

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/notifiers", tags=["Notifiers"])


@router.get("", response_model=list[NotifierStatus])
async def list_notifiers():
    """List all available notifiers and their configuration status."""
    return [
        NotifierStatus(
            name=n.__class__.__name__.replace("Notifier", ""),
            configured=n.is_configured(),
        )
        for n in get_configured_notifiers()
    ]


@router.get(
    "/attempts",
    response_model=list[NotificationAttemptResponse],
)
async def list_notification_attempts(limit: int = Query(50, ge=1, le=200)):
    """List recent notification delivery attempts."""
    attempts = (
        await NotificationAttempt.find()
        .sort(-NotificationAttempt.attempted_at)  # type: ignore[operator]
        .limit(limit)
        .to_list()
    )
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
