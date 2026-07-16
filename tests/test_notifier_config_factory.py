"""Tests for database-backed notifier construction helpers."""

from src.notifiers.discord_notifier import DiscordNotifier
from src.notifiers.factory import _string_list, _string_or_none
from src.notifiers.slack_notifier import SlackNotifier
from src.notifiers.telegram_notifier import TelegramNotifier


def test_notifier_constructors_accept_explicit_config():
    assert TelegramNotifier(bot_token="token", chat_ids=["123"]).is_configured()
    assert SlackNotifier(webhook_url="https://hooks.slack.test/demo").is_configured()
    assert DiscordNotifier(webhook_urls=["https://discord.test/webhook"]).is_configured()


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
