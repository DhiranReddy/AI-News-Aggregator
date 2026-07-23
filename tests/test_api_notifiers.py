"""HTTP-layer regression tests for per-user scoping on GET /notifiers/attempts."""

import httpx
import pytest

from src.db.models import Digest, NotificationAttempt
from tests.conftest import register_user


async def _make_attempt(user_id: str | None, channel: str) -> str:
    """Create a Digest + NotificationAttempt pair and return the digest id."""
    digest = Digest(title="Test digest", summary="", category="ai", user_id=user_id)
    await digest.insert()
    attempt = NotificationAttempt(digest=digest, user_id=user_id, channel=channel, success=True)
    await attempt.insert()
    return str(digest.id)


@pytest.mark.asyncio
async def test_attempts_scoped_to_current_user_plus_global(api_client: httpx.AsyncClient):
    # This suite runs against a real, persistent database that may already
    # contain unrelated attempts, so assertions key off this run's unique
    # digest ids rather than channel names (which aren't unique).
    token_a = await register_user(api_client)
    token_b = await register_user(api_client)

    # Need the actual user id (not just the token) to tag attempts as user A's.
    resp_a = await api_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token_a}"})
    resp_b = await api_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token_b}"})
    me_a, me_b = resp_a.json(), resp_b.json()

    mine_digest_id = await _make_attempt(user_id=me_a["id"], channel="slack")
    others_digest_id = await _make_attempt(user_id=me_b["id"], channel="discord")
    global_digest_id = await _make_attempt(user_id=None, channel="telegram")

    response = await api_client.get(
        "/api/v1/notifiers/attempts",
        headers={"Authorization": f"Bearer {token_a}"},
        params={"limit": 200},
    )
    assert response.status_code == 200
    digest_ids = {a["digest_id"] for a in response.json()}
    assert mine_digest_id in digest_ids
    assert global_digest_id in digest_ids
    assert others_digest_id not in digest_ids


@pytest.mark.asyncio
async def test_attempts_requires_authentication(api_client: httpx.AsyncClient):
    response = await api_client.get("/api/v1/notifiers/attempts")
    assert response.status_code == 401
