"""Sign-up is open, so one account's digests must never leave through another's
channels — or through the shared mail account to a third party.
"""

import secrets

import pytest

from src.db.models import User, UserNotifierConfig
from src.notifiers.email_notifier import EmailNotifier
from src.notifiers.factory import get_user_configured_notifiers
from src.notifiers.telegram_notifier import TelegramNotifier
from src.pipeline.aggregate import DigestDistributor


async def _make_user() -> User:
    user = User(
        email=f"isolation-{secrets.token_hex(6)}@example.com",
        password_hash="x",
        api_token=secrets.token_hex(16),
    )
    await user.insert()
    return user


@pytest.mark.asyncio
async def test_account_without_channels_gets_no_channels_at_all():
    """Not the operator's env-configured ones: those are for sources.yaml topics."""
    user = await _make_user()
    server_channels = [TelegramNotifier(bot_token="operator-token", chat_ids=["999"])]
    distributor = DigestDistributor(aggregator=None, summarizer=None, notifiers=server_channels)
    try:
        recipient, notifiers = await distributor._notifiers_for_target(str(user.id))
        assert recipient == str(user.id)
        assert notifiers == []

        # The global target still uses them.
        assert await distributor._notifiers_for_target(None) == (None, server_channels)
    finally:
        await user.delete()


@pytest.mark.asyncio
async def test_email_channel_only_mails_the_account_address(monkeypatch):
    from src.config import config as app_config

    monkeypatch.setattr(app_config.email, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(app_config.email, "smtp_user", "mailer@example.com")
    monkeypatch.setattr(app_config.email, "smtp_password", "secret")
    monkeypatch.setattr(app_config.email, "from_email", "mailer@example.com")

    user = await _make_user()
    saved = UserNotifierConfig(
        user_id=str(user.id),
        channel="email",
        # Someone trying to use the shared mail account as a relay.
        config_data={"to_email": "victim@example.com"},
        enabled=True,
    )
    await saved.insert()
    try:
        notifiers = await get_user_configured_notifiers(str(user.id))
        assert len(notifiers) == 1
        email = notifiers[0]
        assert isinstance(email, EmailNotifier)
        assert email.to_emails == [user.email]
    finally:
        await saved.delete()
        await user.delete()
