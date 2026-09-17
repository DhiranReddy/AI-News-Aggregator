"""HTTP-layer regression tests for login lockout, token expiry, and logout."""

import secrets
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from src.api.routers import auth as auth_module
from src.api.routers.auth import MAX_FAILED_LOGIN_ATTEMPTS, _hash_token
from src.db.models import User
from tests.conftest import register_user

# Captured at import, before conftest's autouse fixture swaps in an allow-all.
REAL_SIGNUP_ALLOWED = auth_module._signup_allowed


async def _register_with_password(api_client: httpx.AsyncClient, password: str) -> str:
    email = f"test-{secrets.token_hex(8)}@example.com"
    response = await api_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "name": "Test User"},
    )
    response.raise_for_status()
    return email


@pytest.mark.asyncio
async def test_login_locks_out_after_max_failed_attempts(api_client: httpx.AsyncClient):
    email = await _register_with_password(api_client, "correct-password-123")

    for _ in range(MAX_FAILED_LOGIN_ATTEMPTS):
        response = await api_client.post(
            "/api/v1/auth/login", json={"email": email, "password": "wrong-password"}
        )
        assert response.status_code == 401

    # Even the correct password is now rejected until the lockout expires.
    response = await api_client.post(
        "/api/v1/auth/login", json={"email": email, "password": "correct-password-123"}
    )
    assert response.status_code == 429


@pytest.mark.asyncio
async def test_login_resets_failed_attempts_on_success(api_client: httpx.AsyncClient):
    email = await _register_with_password(api_client, "correct-password-123")

    # A couple of failures, but not enough to lock out.
    for _ in range(MAX_FAILED_LOGIN_ATTEMPTS - 1):
        await api_client.post("/api/v1/auth/login", json={"email": email, "password": "wrong"})

    response = await api_client.post(
        "/api/v1/auth/login", json={"email": email, "password": "correct-password-123"}
    )
    assert response.status_code == 200

    user = await User.find_one({"email": email})
    assert user.failed_login_attempts == 0
    assert user.locked_until is None


@pytest.mark.asyncio
async def test_token_expires_after_lifetime(api_client: httpx.AsyncClient):
    token = await register_user(api_client)
    user = await User.find_one({"api_token": _hash_token(token)})
    user.token_issued_at = datetime.now(timezone.utc) - timedelta(days=31)
    await user.save()

    response = await api_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_logout_invalidates_the_current_token(api_client: httpx.AsyncClient):
    token = await register_user(api_client)

    logout_response = await api_client.post(
        "/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"}
    )
    assert logout_response.status_code == 204

    me_response = await api_client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}
    )
    assert me_response.status_code == 401


@pytest.mark.asyncio
async def test_database_stores_only_a_hash_of_the_token(api_client: httpx.AsyncClient):
    token = await register_user(api_client)
    assert await User.find_one({"api_token": token}) is None
    assert await User.find_one({"api_token": _hash_token(token)}) is not None

    me = await api_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["api_token"] is None  # never echoed back after sign-up/login


@pytest.mark.asyncio
async def test_signups_close_to_unapproved_emails_once_an_account_exists(
    api_client: httpx.AsyncClient, monkeypatch
):
    await register_user(api_client)  # an account exists
    friend = f"friend-{secrets.token_hex(6)}@example.com"
    monkeypatch.setattr(auth_module, "_signup_allowed", REAL_SIGNUP_ALLOWED)
    monkeypatch.setattr(auth_module.config.app, "allowed_emails", [friend])

    def body(email: str) -> dict:
        return {"email": email, "password": "long-enough-password", "name": ""}

    stranger = f"stranger-{secrets.token_hex(6)}@example.com"
    assert (await api_client.post("/api/v1/auth/register", json=body(stranger))).status_code == 403
    assert (await api_client.post("/api/v1/auth/register", json=body(friend))).status_code == 201
