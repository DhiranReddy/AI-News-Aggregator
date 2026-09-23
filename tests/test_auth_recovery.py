"""Sign-up is public, so accounts need confirmation, recovery and limits."""

import secrets
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from src.api.routers.auth import _hash_token
from src.db.models import User


async def _register(api_client: httpx.AsyncClient, password: str = "first-password-123") -> str:
    email = f"recovery-{secrets.token_hex(6)}@example.com"
    response = await api_client.post(
        "/api/v1/auth/register", json={"email": email, "password": password, "name": ""}
    )
    response.raise_for_status()
    return email


@pytest.mark.asyncio
async def test_new_accounts_start_unconfirmed_and_can_confirm(api_client: httpx.AsyncClient):
    email = await _register(api_client)
    user = await User.find_one({"email": email})
    assert user.email_verified is False
    assert user.verify_token_hash  # a link was generated

    # Only the token from the email works.
    bad = await api_client.post("/api/v1/auth/verify-email", json={"token": "not-the-token"})
    assert bad.status_code == 400

    token = secrets.token_hex(16)
    user.verify_token_hash = _hash_token(token)
    await user.save()
    ok = await api_client.post("/api/v1/auth/verify-email", json={"token": token})
    assert ok.status_code == 200

    user = await User.find_one({"email": email})
    assert user.email_verified is True
    assert user.verify_token_hash is None  # single use


@pytest.mark.asyncio
async def test_password_can_be_reset_and_old_sessions_end(api_client: httpx.AsyncClient):
    email = await _register(api_client)
    login = await api_client.post(
        "/api/v1/auth/login", json={"email": email, "password": "first-password-123"}
    )
    old_token = login.json()["token"]

    # The endpoint never reveals whether an address has an account.
    assert (
        await api_client.post("/api/v1/auth/forgot-password", json={"email": email})
    ).status_code == 200
    assert (
        await api_client.post("/api/v1/auth/forgot-password", json={"email": "nobody@example.com"})
    ).status_code == 200

    user = await User.find_one({"email": email})
    reset_token = secrets.token_hex(16)
    user.reset_token_hash = _hash_token(reset_token)
    user.reset_token_expires = datetime.now(timezone.utc) + timedelta(hours=1)
    await user.save()

    reset = await api_client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "password": "second-password-123"},
    )
    assert reset.status_code == 200

    # New password works, old one doesn't, and the old session is dead.
    assert (
        await api_client.post(
            "/api/v1/auth/login", json={"email": email, "password": "second-password-123"}
        )
    ).status_code == 200
    assert (
        await api_client.post(
            "/api/v1/auth/login", json={"email": email, "password": "first-password-123"}
        )
    ).status_code == 401
    assert (
        await api_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {old_token}"})
    ).status_code == 401


@pytest.mark.asyncio
async def test_expired_reset_links_are_refused(api_client: httpx.AsyncClient):
    email = await _register(api_client)
    user = await User.find_one({"email": email})
    stale = secrets.token_hex(16)
    user.reset_token_hash = _hash_token(stale)
    user.reset_token_expires = datetime.now(timezone.utc) - timedelta(minutes=1)
    await user.save()

    response = await api_client.post(
        "/api/v1/auth/reset-password", json={"token": stale, "password": "another-password-123"}
    )
    assert response.status_code == 400
    assert "expired" in response.json()["detail"].lower()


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
