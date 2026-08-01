"""Factory for creating configured notifiers."""

import logging

from src.db.models import User, UserNotifierConfig
from src.notifiers.base import BaseNotifier
from src.notifiers.discord_notifier import DiscordNotifier
from src.notifiers.email_notifier import EmailNotifier
from src.notifiers.slack_notifier import SlackNotifier
from src.notifiers.telegram_notifier import TelegramNotifier

logger = logging.getLogger(__name__)


def get_configured_notifiers() -> list[BaseNotifier]:
    """Get all notifiers that have the necessary configuration."""
    notifiers: list[BaseNotifier] = [
        EmailNotifier(),
        TelegramNotifier(),
        DiscordNotifier(),
        SlackNotifier(),
    ]

    configured = [n for n in notifiers if n.is_configured()]
    logger.info("Configured notifiers: %s", [type(n).__name__ for n in configured])
    return configured


async def get_user_configured_notifiers(user_id: str) -> list[BaseNotifier]:
    """Build notifiers from saved per-user dispatch settings."""
    configs = await UserNotifierConfig.find({"user_id": user_id, "enabled": True}).to_list()
    notifiers: list[BaseNotifier] = []
    for saved in configs:
        data = saved.config_data or {}
        if saved.channel == "telegram":
            notifier: BaseNotifier = TelegramNotifier(
                bot_token=_string_or_none(data.get("bot_token")),
                chat_ids=_string_list(data.get("chat_ids")),
            )
        elif saved.channel == "email":
            # SMTP credentials are global (one app-owned sending account); only
            # the recipient is per-user. Fall back to the account email when the
            # user didn't set an explicit "send to" address.
            recipients = _string_list(data.get("to_email"))
            if not recipients:
                account = await User.get(user_id)
                if account and account.email:
                    recipients = [account.email]
            notifier = EmailNotifier(to_emails=recipients)
        elif saved.channel == "slack":
            notifier = SlackNotifier(webhook_url=_string_or_none(data.get("webhook_url")))
        elif saved.channel == "discord":
            notifier = DiscordNotifier(webhook_urls=_string_list(data.get("webhook_urls")))
        else:
            logger.warning("Unknown notifier channel saved for user %s: %s", user_id, saved.channel)
            continue

        if notifier.is_configured():
            notifiers.append(notifier)

    logger.info(
        "User %s configured notifiers: %s",
        user_id,
        [type(n).__name__ for n in notifiers],
    )
    return notifiers


def _string_or_none(value: object) -> str | None:
    return value if isinstance(value, str) and value.strip() else None


def _string_list(value: object) -> list[str]:
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    if isinstance(value, list):
        return [item.strip() for item in value if isinstance(item, str) and item.strip()]
    return []
