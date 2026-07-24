"""send_digest must return (success, error) so delivery history can show why
a send failed, not just that it did — this was silently missing before."""

import pytest

from src.notifiers.discord_notifier import DiscordNotifier
from src.notifiers.email_notifier import EmailNotifier
from src.notifiers.slack_notifier import SlackNotifier
from src.notifiers.telegram_notifier import TelegramNotifier

DIGEST = {"category": "Test", "summary": "", "articles": []}


@pytest.mark.asyncio
async def test_slack_returns_error_message_when_unconfigured():
    # `webhook_url=None` (the default) would fall through to the real,
    # possibly-set global config — must pass "" to force empty and avoid
    # accidentally posting to a real webhook here.
    success, error = await SlackNotifier(webhook_url="").send_digest(DIGEST)
    assert success is False
    assert error and "not configured" in error


@pytest.mark.asyncio
async def test_discord_returns_error_message_when_unconfigured():
    success, error = await DiscordNotifier(webhook_urls=[]).send_digest(DIGEST)
    assert success is False
    assert error and "not configured" in error


@pytest.mark.asyncio
async def test_telegram_returns_error_message_when_unconfigured():
    success, error = await TelegramNotifier(bot_token="", chat_ids=[]).send_digest(DIGEST)
    assert success is False
    assert error and "not configured" in error


@pytest.mark.asyncio
async def test_email_returns_error_message_when_unconfigured(monkeypatch):
    # EmailNotifier reads global env-backed config directly (no constructor
    # override), so force it unconfigured rather than relying on .env state —
    # otherwise this could attempt a real SMTP send with whatever real
    # credentials happen to be configured in the environment.
    monkeypatch.setattr("src.notifiers.email_notifier.config.email.smtp_host", "")
    success, error = await EmailNotifier().send_digest(DIGEST)
    assert success is False
    assert error and "not configured" in error
