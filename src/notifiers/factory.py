"""Factory for creating configured notifiers."""

import logging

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
