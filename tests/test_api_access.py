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
