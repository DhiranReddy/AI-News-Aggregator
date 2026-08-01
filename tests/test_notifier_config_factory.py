"""Tests for database-backed notifier construction helpers."""

from src.config import config as app_config
from src.notifiers.discord_notifier import DiscordNotifier
from src.notifiers.email_notifier import EmailNotifier
from src.notifiers.factory import _string_list, _string_or_none
from src.notifiers.slack_notifier import SlackNotifier
from src.notifiers.telegram_notifier import TelegramNotifier


def test_notifier_constructors_accept_explicit_config():
    assert TelegramNotifier(bot_token="token", chat_ids=["123"]).is_configured()
    assert SlackNotifier(webhook_url="https://hooks.slack.test/demo").is_configured()
    assert DiscordNotifier(webhook_urls=["https://discord.test/webhook"]).is_configured()


def test_email_notifier_recipient_override_and_fallback(monkeypatch):
    # SMTP credentials are global (one app-owned sending account); simulate them.
    monkeypatch.setattr(app_config.email, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(app_config.email, "smtp_user", "mailer@example.com")
    monkeypatch.setattr(app_config.email, "smtp_password", "secret")
    monkeypatch.setattr(app_config.email, "from_email", "mailer@example.com")
    monkeypatch.setattr(app_config.email, "to_emails", ["global@example.com"])

    # A per-user recipient override wins over the global recipient list.
    override = EmailNotifier(to_emails=["user1@example.com"])
    assert override.to_emails == ["user1@example.com"]
    assert override.is_configured()

    # No override falls back to the global TO_EMAILS recipients.
    assert EmailNotifier().to_emails == ["global@example.com"]
    assert EmailNotifier().is_configured()

    # Global SMTP present but no recipient anywhere → not configured.
    monkeypatch.setattr(app_config.email, "to_emails", [])
    assert not EmailNotifier().is_configured()
    assert not EmailNotifier(to_emails=[]).is_configured()


def test_notifier_constructors_reject_missing_explicit_config():
    assert not TelegramNotifier(bot_token="", chat_ids=[]).is_configured()
    assert not SlackNotifier(webhook_url="").is_configured()
    assert not DiscordNotifier(webhook_urls=[]).is_configured()


def test_string_list_normalizes_saved_values():
    assert _string_list("one, two,, three ") == ["one", "two", "three"]
    assert _string_list([" one ", "", 123, "two"]) == ["one", "two"]
    assert _string_list(None) == []


def test_string_or_none_rejects_empty_values():
    assert _string_or_none(" value ") == " value "
    assert _string_or_none("") is None
    assert _string_or_none(["not", "a", "string"]) is None
