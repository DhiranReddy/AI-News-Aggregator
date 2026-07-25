"""Notifier status and notification-attempt endpoints."""

import logging

from fastapi import APIRouter, Depends, Query

from src.api.routers.auth import get_current_admin, get_current_user
from src.api.routers.notifier_config import _mask_sensitive
from src.api.schemas import NotificationAttemptResponse, NotifierStatus
from src.api.state import _fetch_linked_document
from src.db.models import Digest, NotificationAttempt, User
from src.notifiers.discord_notifier import DiscordNotifier
from src.notifiers.factory import get_configured_notifiers
from src.notifiers.slack_notifier import SlackNotifier
from src.notifiers.telegram_notifier import TelegramNotifier

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/notifiers", tags=["Notifiers"])


def _global_config_snapshot(notifier) -> dict:
    """Return this global notifier's currently-active (.env-sourced) values.

    Lets the UI show what's actually delivering when a user hasn't set up
    their own per-user config for a channel — otherwise a channel can be
    silently sending via the shared/global config with no visible trace of
    it on the page the user checks.
    """
    if isinstance(notifier, TelegramNotifier):
        return {"bot_token": notifier.bot_token, "chat_ids": notifier.chat_ids}
    if isinstance(notifier, SlackNotifier):
        return {"webhook_url": notifier.webhook_url}
    if isinstance(notifier, DiscordNotifier):
        return {"webhook_urls": notifier.webhook_urls}
    return {}


@router.get("", response_model=list[NotifierStatus])
async def list_notifiers(_=Depends(get_current_admin)):
    """List all available notifiers and their configuration status."""
    return [
        NotifierStatus(
            name=n.__class__.__name__.replace("Notifier", ""),
            configured=n.is_configured(),
            config_data=_mask_sensitive(_global_config_snapshot(n)),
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
