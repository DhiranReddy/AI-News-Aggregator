"""HTTP-layer regression tests for the notifier-config SSRF guard.

Exercises the actual PUT /notifier-config/{channel} endpoint (via an ASGI
transport, no real socket) rather than calling the internal validation
function directly, so a future refactor that forgets to wire the check into
the route would be caught here.
"""

from unittest.mock import patch

import httpx
import pytest

from tests.conftest import register_user


@pytest.mark.asyncio
async def test_rejects_unsafe_slack_webhook_at_save_time(api_client: httpx.AsyncClient):
    token = await register_user(api_client)
    response = await api_client.put(
        "/api/v1/notifier-config/slack",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "channel": "slack",
            "config_data": {"webhook_url": "http://localhost/hook"},
            "enabled": True,
        },
    )
    assert response.status_code == 400
    assert "Unsafe webhook URL" in response.json()["detail"]


@pytest.mark.asyncio
async def test_rejects_unsafe_discord_webhook_at_save_time(api_client: httpx.AsyncClient):
    token = await register_user(api_client)
    response = await api_client.put(
        "/api/v1/notifier-config/discord",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "channel": "discord",
            "config_data": {"webhook_urls": ["http://127.0.0.1/hook"]},
            "enabled": True,
        },
    )
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_accepts_safe_slack_webhook_at_save_time(api_client: httpx.AsyncClient):
    token = await register_user(api_client)
    dns_result = [(2, 1, 6, "", ("93.184.216.34", 443, 0, 0))]
    with patch("src.fetchers.url_safety.socket.getaddrinfo", return_value=dns_result):
        response = await api_client.put(
            "/api/v1/notifier-config/slack",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "channel": "slack",
                "config_data": {"webhook_url": "https://hooks.slack.com/services/x"},
                "enabled": True,
            },
        )
    assert response.status_code == 200
    assert response.json()["channel"] == "slack"
