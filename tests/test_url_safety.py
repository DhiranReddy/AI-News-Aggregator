"""Tests for safeguards around user-configurable source URLs."""

from unittest.mock import patch

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from src.api.routers.notifier_config import _assert_safe_webhook_urls
from src.api.schemas import SourceCreate
from src.fetchers.url_safety import assert_public_http_url


@pytest.mark.parametrize(
    "url", ["file:///etc/passwd", "http://127.0.0.1/feed", "http://localhost/feed"]
)
def test_source_schema_rejects_unsafe_urls(url):
    with pytest.raises(ValidationError):
        SourceCreate(name="Unsafe", source_type="rss", url=url)


def test_source_schema_allows_public_http_url():
    source = SourceCreate(name="Example", source_type="rss", url="https://example.com/feed")
    assert source.url == "https://example.com/feed"


@pytest.mark.asyncio
async def test_fetch_safety_rejects_private_dns_result():
    result = [(2, 1, 6, "", ("10.0.0.8", 443, 0, 0))]
    with patch("src.fetchers.url_safety.socket.getaddrinfo", return_value=result):
        with pytest.raises(ValueError, match="private or local"):
            await assert_public_http_url("https://public-looking.example/feed")


@pytest.mark.asyncio
async def test_fetch_safety_allows_global_dns_result():
    result = [(2, 1, 6, "", ("93.184.216.34", 443, 0, 0))]
    with patch("src.fetchers.url_safety.socket.getaddrinfo", return_value=result):
        await assert_public_http_url("https://example.com/feed")


@pytest.mark.asyncio
async def test_notifier_config_rejects_unsafe_slack_webhook():
    """Saving a Slack webhook pointed at a local address must be refused."""
    with pytest.raises(HTTPException) as exc_info:
        await _assert_safe_webhook_urls("slack", {"webhook_url": "http://localhost/hook"})
    assert exc_info.value.status_code == 400


@pytest.mark.asyncio
async def test_notifier_config_rejects_unsafe_discord_webhook():
    """Saving a Discord webhook pointed at a local address must be refused.

    The unsafe URL is listed first so this exercises the reject path without
    depending on a real DNS lookup for a public hostname.
    """
    with pytest.raises(HTTPException) as exc_info:
        await _assert_safe_webhook_urls(
            "discord",
            {"webhook_urls": ["http://127.0.0.1/hook", "https://discord.com/api/webhooks/1"]},
        )
    assert exc_info.value.status_code == 400


@pytest.mark.asyncio
async def test_notifier_config_allows_safe_webhooks():
    """Public webhook URLs should pass through without raising."""
    result = [(2, 1, 6, "", ("93.184.216.34", 443, 0, 0))]
    with patch("src.fetchers.url_safety.socket.getaddrinfo", return_value=result):
        await _assert_safe_webhook_urls(
            "slack", {"webhook_url": "https://hooks.slack.com/services/x"}
        )
