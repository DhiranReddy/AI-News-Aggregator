"""Notifier status and notification-attempt endpoints."""

import logging

from fastapi import APIRouter, Depends, Query

from src.api.routers.auth import get_current_user
from src.api.schemas import NotificationAttemptResponse, NotifierStatus
from src.api.state import _fetch_linked_document
from src.db.models import Digest, NotificationAttempt, User
from src.notifiers.factory import get_configured_notifiers

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/notifiers", tags=["Notifiers"])


@router.get("", response_model=list[NotifierStatus])
async def list_notifiers(_=Depends(get_current_user)):
    """Which channels this server can send through at all.

    Only whether a channel is available — never the owner's own tokens or
    webhooks, which nobody else's account has any business seeing.
    """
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
async def list_notification_attempts(
    limit: int = Query(50, ge=1, le=200),
    user: User = Depends(get_current_user),
):
    """List recent notification delivery attempts for the current user.

    Includes global (YAML-interests) attempts, which have no user_id, the
    same convention already used by DigestRepository.get_recent_digests.
    """
    attempts = (
        await NotificationAttempt.find({"$or": [{"user_id": str(user.id)}, {"user_id": None}]})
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
                digest_id=str(digest.id) if isinstance(digest, Digest) else "",
                channel=attempt.channel,
                success=attempt.success,
                error=attempt.error,
                attempted_at=str(attempt.attempted_at) if attempt.attempted_at else None,
            )
        )
    return result
