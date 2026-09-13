"""Tests for user-specific briefing preferences and alert configuration."""

import pytest

from tests.conftest import register_user


@pytest.mark.asyncio
async def test_user_preferences_are_saved_and_loaded(api_client):
    token = await register_user(api_client)
    headers = {"Authorization": f"Bearer {token}"}

    response = await api_client.put(
        "/api/v1/preferences",
        headers=headers,
        json={
            "digest_mode": "high-signal",
            "digest_schedule": "evening",
            "digest_timezone": "UTC+09",
            "alert_keywords": ["AI agents", "policy"],
            "personalization_enabled": True,
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["digest_mode"] == "high-signal"
    assert body["digest_schedule"] == "evening"
    assert body["digest_timezone"] == "UTC+09"
    assert body["alert_keywords"] == ["AI agents", "policy"]
    assert body["personalization_enabled"] is True

    get_response = await api_client.get("/api/v1/preferences", headers=headers)
    assert get_response.status_code == 200
    loaded = get_response.json()
    assert loaded["digest_mode"] == "high-signal"
    assert loaded["digest_schedule"] == "evening"
    assert loaded["digest_timezone"] == "UTC+09"
    assert loaded["alert_keywords"] == ["AI agents", "policy"]
