"""Per-user notifier configuration endpoints (Telegram, Slack, Discord, Email)."""

import logging

from fastapi import APIRouter, Depends, HTTPException, status

from src.api.routers.auth import get_current_user
from src.api.schemas import NotifierConfigCreate, NotifierConfigResponse
from src.db.models import User, UserNotifierConfig
from src.fetchers.url_safety import assert_public_http_url

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/notifier-config", tags=["Notifier Config"])


def _mask_sensitive(data: dict) -> dict:
    """Mask sensitive fields like tokens before returning."""
    masked = dict(data)
    for key in ("bot_token", "webhook_url", "webhook_urls"):
        if key in masked and masked[key]:
            val = masked[key]
            if isinstance(val, str) and len(val) > 8:
                masked[key] = val[:4] + "****" + val[-4:]
            elif isinstance(val, list):
                masked[key] = [
                    (v[:4] + "****" + v[-4:]) if isinstance(v, str) and len(v) > 8 else v
                    for v in val
                ]
    return masked


async def _assert_safe_webhook_urls(channel: str, config_data: dict) -> None:
    """Reject webhook URLs that resolve to private/local network ranges.

    Runs at save time so a scheduled pipeline run never blindly POSTs digest
    content to an internal address; notifiers also re-check at send time
    since DNS can change after a URL is saved.
    """
    urls: list[str] = []
    if channel == "slack" and config_data.get("webhook_url"):
        urls.append(config_data["webhook_url"])
    elif channel == "discord":
        urls.extend(u for u in config_data.get("webhook_urls", []) if isinstance(u, str))

    for url in urls:
        try:
            await assert_public_http_url(url)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsafe webhook URL: {exc}",
            ) from exc


def _merge_config_data(existing: dict, incoming: dict) -> dict:
    """Keep stored secrets when the UI submits their masked display value on edit."""
    merged = dict(existing)
    for key, value in incoming.items():
        if key in {"bot_token", "webhook_url", "webhook_urls"}:
            if isinstance(value, str) and "****" in value:
                continue
            if isinstance(value, list) and any(
                isinstance(item, str) and "****" in item for item in value
            ):
                continue
        merged[key] = value
    return merged


@router.get("", response_model=list[NotifierConfigResponse])
async def list_notifier_configs(user: User = Depends(get_current_user)):
    """List all notifier configurations for the current user."""
    configs = await UserNotifierConfig.find({"user_id": str(user.id)}).to_list()
    return [
        NotifierConfigResponse(
            id=str(c.id),
            user_id=c.user_id,
            channel=c.channel,
            config_data=_mask_sensitive(c.config_data),
            enabled=c.enabled,
            created_at=str(c.created_at) if c.created_at else None,
            updated_at=str(c.updated_at) if c.updated_at else None,
        )
        for c in configs
    ]


@router.get("/{channel}", response_model=NotifierConfigResponse)
async def get_notifier_config(channel: str, user: User = Depends(get_current_user)):
    """Get a specific notifier configuration by channel."""
    config = await UserNotifierConfig.find_one({"user_id": str(user.id), "channel": channel})
    if not config:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notifier config not found",
        )
    return NotifierConfigResponse(
        id=str(config.id),
        user_id=config.user_id,
        channel=config.channel,
        config_data=_mask_sensitive(config.config_data),
        enabled=config.enabled,
        created_at=str(config.created_at) if config.created_at else None,
        updated_at=str(config.updated_at) if config.updated_at else None,
    )


@router.put("/{channel}", response_model=NotifierConfigResponse)
async def upsert_notifier_config(
    channel: str,
    req: NotifierConfigCreate,
    user: User = Depends(get_current_user),
):
    """Create or update a notifier configuration."""
    if channel != req.channel:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Channel mismatch")

    existing = await UserNotifierConfig.find_one({"user_id": str(user.id), "channel": channel})
    if existing:
        merged_data = _merge_config_data(existing.config_data, req.config_data)
        await _assert_safe_webhook_urls(channel, merged_data)
        existing.config_data = merged_data
        existing.enabled = req.enabled
        await existing.save()
        config = existing
    else:
        await _assert_safe_webhook_urls(channel, req.config_data)
        config = UserNotifierConfig(
            user_id=str(user.id),
            channel=channel,
            config_data=req.config_data,
            enabled=req.enabled,
        )
        await config.insert()

    logger.info("Notifier config %s updated for user %s", channel, user.email)
    return NotifierConfigResponse(
        id=str(config.id),
        user_id=config.user_id,
        channel=config.channel,
        config_data=_mask_sensitive(config.config_data),
        enabled=config.enabled,
        created_at=str(config.created_at) if config.created_at else None,
        updated_at=str(config.updated_at) if config.updated_at else None,
    )


@router.delete("/{channel}", status_code=204)
async def delete_notifier_config(channel: str, user: User = Depends(get_current_user)):
    """Delete a notifier configuration."""
    config = await UserNotifierConfig.find_one({"user_id": str(user.id), "channel": channel})
    if not config:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notifier config not found",
        )
    await config.delete()
    logger.info("Notifier config %s deleted for user %s", channel, user.email)


@router.post("/test/{channel}")
async def test_notifier(channel: str, user: User = Depends(get_current_user)):
    """Test a notifier by sending a test message."""
    config = await UserNotifierConfig.find_one({"user_id": str(user.id), "channel": channel})
    if not config:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notifier config not found",
        )
    if not config.enabled:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Notifier is disabled")

    # Attempt to send a test message
    try:
        if channel == "telegram":
            import httpx

            bot_token = config.config_data.get("bot_token", "")
            chat_ids = config.config_data.get("chat_ids", [])
            if not bot_token or not chat_ids:
                raise HTTPException(status_code=400, detail="Missing bot_token or chat_ids")
            async with httpx.AsyncClient(timeout=15.0) as client:
                for chat_id in chat_ids:
                    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
                    payload = {
                        "chat_id": chat_id,
                        "text": (
                            "🧪 *Test message* from Vector Daily!\n\n"
                            "Your Telegram notifier is working correctly."
                        ),
                        "parse_mode": "Markdown",
                    }
                    resp = await client.post(url, json=payload)
                    if resp.is_error:
                        raise HTTPException(
                            status_code=400,
                            detail=f"Telegram error: {resp.text[:300]}",
                        )

        elif channel == "slack":
            import httpx

            webhook_url = config.config_data.get("webhook_url", "")
            if not webhook_url:
                raise HTTPException(status_code=400, detail="Missing webhook_url")
            await assert_public_http_url(webhook_url)
            payload = {
                "text": (
                    "🧪 Test message from Vector Daily!\n\n"
                    "Your Slack notifier is working correctly."
                ),
            }
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(webhook_url, json=payload)
                resp.raise_for_status()

        elif channel == "discord":
            import httpx

            webhook_urls = config.config_data.get("webhook_urls", [])
            if not webhook_urls:
                raise HTTPException(status_code=400, detail="Missing webhook_urls")
            payload = {
                "content": (
                    "🧪 **Test message** from Vector Daily!\n\n"
                    "Your Discord notifier is working correctly."
                ),
            }
            async with httpx.AsyncClient(timeout=15.0) as client:
                for webhook_url in webhook_urls:
                    await assert_public_http_url(webhook_url)
                    resp = await client.post(webhook_url, json=payload)
                    resp.raise_for_status()

        elif channel == "email":
            from src.notifiers.email_notifier import EmailNotifier

            # SMTP account is global; the recipient is per-user (defaulting to
            # the account email when no explicit "send to" address is saved).
            recipients = [
                addr.strip()
                for addr in str(config.config_data.get("to_email", "")).split(",")
                if addr.strip()
            ]
            if not recipients and user.email:
                recipients = [user.email]
            if not recipients:
                raise HTTPException(status_code=400, detail="No recipient email address set")

            notifier = EmailNotifier(to_emails=recipients)
            if not notifier.is_configured():
                raise HTTPException(
                    status_code=400,
                    detail=(
                        "Server email (SMTP) is not configured; ask the administrator "
                        "to set SMTP credentials before sending email digests."
                    ),
                )
            ok, error = await notifier.send_digest(
                {
                    "title": "🧪 Test — Vector Daily",
                    "category": "Test",
                    "summary": "Your email notifier is working correctly.",
                    "articles": [],
                }
            )
            if not ok:
                raise HTTPException(status_code=400, detail=f"Email error: {error}")

        else:
            raise HTTPException(status_code=400, detail=f"Unknown channel: {channel}")

        return {"status": "ok", "message": f"Test message sent to {channel}"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to send test to %s: %s", channel, e)
        raise HTTPException(status_code=400, detail=str(e)) from e
