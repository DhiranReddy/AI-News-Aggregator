"""Every signed-in account has the same rights: there are no admin accounts.

Sources and scan history used to answer "Administrator access required" to
anyone outside ADMIN_EMAILS, which made those pages useless for other users.
"""

import secrets

import httpx
import pytest

from tests.conftest import register_user

SHARED_ENDPOINTS = [
    "/api/v1/sources",
    "/api/v1/sources/health",
    "/api/v1/pipeline/status",
    "/api/v1/pipeline/runs",
    "/api/v1/notifiers",
]


@pytest.mark.asyncio
@pytest.mark.parametrize("endpoint", SHARED_ENDPOINTS)
async def test_any_account_can_read_shared_pages(api_client: httpx.AsyncClient, endpoint):
    token = await register_user(api_client)
    response = await api_client.get(endpoint, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200


@pytest.mark.asyncio
@pytest.mark.parametrize("endpoint", SHARED_ENDPOINTS)
async def test_sign_in_is_still_required(api_client: httpx.AsyncClient, endpoint):
    assert (await api_client.get(endpoint)).status_code == 401


@pytest.mark.asyncio
async def test_any_account_can_manage_sources(api_client: httpx.AsyncClient):
    headers = {"Authorization": f"Bearer {await register_user(api_client)}"}
    url = f"https://example.com/feed-{secrets.token_hex(6)}.xml"

    created = await api_client.post(
        "/api/v1/sources",
        headers=headers,
        json={"name": "Added by a regular account", "source_type": "rss", "url": url},
    )
    assert created.status_code == 201
    source_id = created.json()["id"]

    updated = await api_client.put(
        f"/api/v1/sources/{source_id}", headers=headers, json={"enabled": False}
    )
    assert updated.status_code == 200
    assert updated.json()["enabled"] is False

    assert (
        await api_client.delete(f"/api/v1/sources/{source_id}", headers=headers)
    ).status_code == 204


@pytest.mark.asyncio
async def test_added_sources_belong_to_the_account_that_added_them(api_client: httpx.AsyncClient):
    mine = {"Authorization": f"Bearer {await register_user(api_client)}"}
    theirs = {"Authorization": f"Bearer {await register_user(api_client)}"}
    url = f"https://example.com/private-{secrets.token_hex(6)}.xml"

    created = await api_client.post(
        "/api/v1/sources", headers=mine, json={"name": "My feed", "source_type": "rss", "url": url}
    )
    assert created.status_code == 201
    source_id = created.json()["id"]

    # Only the owner sees it, and only the owner can change it.
    assert url in [s["url"] for s in (await api_client.get("/api/v1/sources", headers=mine)).json()]
    assert url not in [
        s["url"] for s in (await api_client.get("/api/v1/sources", headers=theirs)).json()
    ]
    assert (await api_client.get(f"/api/v1/sources/{source_id}", headers=theirs)).status_code == 404
    assert (
        await api_client.delete(f"/api/v1/sources/{source_id}", headers=theirs)
    ).status_code == 404

    assert (
        await api_client.delete(f"/api/v1/sources/{source_id}", headers=mine)
    ).status_code == 204


@pytest.mark.asyncio
async def test_shared_sources_cannot_be_edited_or_deleted(api_client: httpx.AsyncClient):
    """They come from sources.yaml and everyone's digests depend on them."""
    from src.db.models import Source

    shared = Source(
        name="Shared feed",
        type="rss",
        url=f"https://example.com/shared-{secrets.token_hex(6)}.xml",
        categories=[],
    )
    await shared.insert()
    headers = {"Authorization": f"Bearer {await register_user(api_client)}"}
    try:
        listed = (await api_client.get("/api/v1/sources", headers=headers)).json()
        assert shared.url in [s["url"] for s in listed]

        edit = await api_client.put(
            f"/api/v1/sources/{shared.id}", headers=headers, json={"enabled": False}
        )
        assert edit.status_code == 403
        assert (
            await api_client.delete(f"/api/v1/sources/{shared.id}", headers=headers)
        ).status_code == 403
    finally:
        await shared.delete()


@pytest.mark.asyncio
async def test_scan_is_rate_limited_for_everyone(api_client: httpx.AsyncClient):
    """A scan fetches every source and mails every user, so it has a cooldown."""
    from src.db.models import PipelineRun

    recent = PipelineRun(status="success", message="cooldown test")
    await recent.insert()
    headers = {"Authorization": f"Bearer {await register_user(api_client)}"}
    try:
        response = await api_client.post("/api/v1/pipeline/run", headers=headers)
        assert response.status_code == 429
        assert "Try again" in response.json()["detail"]
    finally:
        await recent.delete()
