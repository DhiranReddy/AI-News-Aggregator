"""Sign-up is public, so accounts need rate limits and a way out."""

import secrets

import httpx
import pytest

from src.db.models import User


async def _register(api_client: httpx.AsyncClient, password: str = "first-password-123") -> str:
    email = f"recovery-{secrets.token_hex(6)}@example.com"
    response = await api_client.post(
        "/api/v1/auth/register", json={"email": email, "password": password, "name": ""}
    )
    response.raise_for_status()
    return email


@pytest.mark.asyncio
async def test_registration_is_rate_limited(api_client: httpx.AsyncClient):
    """Otherwise a script can create accounts (and trigger mail) all day."""
    for _ in range(5):
        await _register(api_client)

    refused = await api_client.post(
        "/api/v1/auth/register",
        json={
            "email": f"flood-{secrets.token_hex(4)}@example.com",
            "password": "long-enough-password",
            "name": "",
        },
    )
    assert refused.status_code == 429


@pytest.mark.asyncio
async def test_deleting_an_account_takes_its_data_with_it(api_client: httpx.AsyncClient):
    """A product people sign up for has to let them leave — completely."""
    from src.db.models import (
        Digest,
        DigestArticle,
        Interest,
        Source,
        UserNotifierConfig,
        UserPreference,
    )

    email = await _register(api_client)
    user = await User.find_one({"email": email})
    user_id = str(user.id)
    headers = {"Authorization": f"Bearer {user.api_token}"}
    # The token is stored hashed, so log in for a usable one.
    login = await api_client.post(
        "/api/v1/auth/login", json={"email": email, "password": "first-password-123"}
    )
    headers = {"Authorization": f"Bearer {login.json()['token']}"}

    own = await Source(
        name="Mine", source_type="rss", url=f"https://x.test/{user_id}.xml", user_id=user_id
    ).insert()
    shared = await Source(
        name="Everyone's", source_type="rss", url=f"https://s.test/{user_id}.xml"
    ).insert()
    await Interest(name="agents", user_id=user_id).insert()
    await UserPreference(user_id=user_id).insert()
    await UserNotifierConfig(user_id=user_id, channel="email", config_data={}).insert()
    digest = await Digest(title="Yours", summary="", user_id=user_id).insert()
    other = await Digest(title="Someone else's", summary="").insert()
    await DigestArticle(digest=digest, article=None, position=0).insert()

    wrong = await api_client.request(
        "DELETE", "/api/v1/auth/me", headers=headers, json={"password": "not-my-password"}
    )
    assert wrong.status_code == 401
    assert await User.find_one({"email": email}) is not None

    gone = await api_client.request(
        "DELETE", "/api/v1/auth/me", headers=headers, json={"password": "first-password-123"}
    )
    assert gone.status_code == 204

    assert await User.find_one({"email": email}) is None
    for model in (Interest, UserPreference, UserNotifierConfig, Digest):
        assert await model.find({"user_id": user_id}).count() == 0
    assert await DigestArticle.find({"digest.$id": digest.id}).count() == 0
    assert await Source.get(own.id) is None
    # Shared feeds and other people's digests are nobody's to delete.
    assert await Source.get(shared.id) is not None
    assert await Digest.get(other.id) is not None
    await shared.delete()
    await other.delete()
