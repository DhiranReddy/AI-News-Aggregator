"""The API host blocks outbound SMTP, so mail is queued and GitHub Actions sends it."""

import secrets
from datetime import datetime, timedelta, timezone

import pytest

from src.db.models import OutboundEmail
from src.notifiers import mailer


@pytest.fixture
def relay_on(monkeypatch):
    from src.config import config as app_config

    monkeypatch.setattr(app_config.email, "github_repository", "someone/their-repo")
    monkeypatch.setattr(app_config.email, "github_dispatch_token", "a-token")


def _message(**overrides) -> dict:
    return {
        "to_email": f"queued-{secrets.token_hex(4)}@example.com",
        "subject": "Reset your password",
        "heading": "Set a new password",
        "body": "Use the link below within the hour.",
        "link": "https://vector.example/reset-password?token=abc123",
        **overrides,
    }


@pytest.mark.asyncio
async def test_a_blocked_host_queues_instead_of_sending(relay_on, monkeypatch):
    sent: list = []

    async def record(*args, **kwargs):
        sent.append(args)
        return True

    monkeypatch.setattr(mailer, "_send_now", record)
    payload = _message()

    assert await mailer.send_action_email(**payload) is True
    assert sent == []  # nothing left this process

    queued = await OutboundEmail.find_one({"to_email": payload["to_email"]})
    assert queued is not None
    assert queued.link == payload["link"]
    await queued.delete()


@pytest.mark.asyncio
async def test_the_relay_sends_the_queue_and_clears_it(monkeypatch):
    sent: list = []

    async def record(to_email, subject, heading, body, link):
        sent.append(to_email)
        return True

    monkeypatch.setattr(mailer, "_send_now", record)
    payload = _message()
    queued = await OutboundEmail(**payload).insert()

    assert await mailer.flush_outbox() == 1
    assert sent == [payload["to_email"]]
    # Deleted once sent: a live reset link shouldn't linger in the database.
    assert await OutboundEmail.get(queued.id) is None


@pytest.mark.asyncio
async def test_a_failed_send_stays_queued_for_the_next_run(monkeypatch):
    async def refuse(*args, **kwargs):
        return False

    monkeypatch.setattr(mailer, "_send_now", refuse)
    queued = await OutboundEmail(**_message()).insert()

    assert await mailer.flush_outbox() == 0
    assert await OutboundEmail.get(queued.id) is not None
    await queued.delete()


@pytest.mark.asyncio
async def test_mail_whose_link_has_expired_is_dropped_not_sent(monkeypatch):
    sent: list = []

    async def record(*args, **kwargs):
        sent.append(args)
        return True

    monkeypatch.setattr(mailer, "_send_now", record)
    stale = await OutboundEmail(
        **_message(), created_at=datetime.now(timezone.utc) - timedelta(hours=5)
    ).insert()

    assert await mailer.flush_outbox() == 0
    assert sent == []
    assert await OutboundEmail.get(stale.id) is None
