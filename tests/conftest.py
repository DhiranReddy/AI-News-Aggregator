"""Shared pytest fixtures.

The quality-evaluation tests in ``test_quality_evaluation.py`` exercise the
Beanie ODM against MongoDB. When a MongoDB instance is reachable (e.g. the
service container in CI) we initialize Beanie once per session so those tests
run for real. When it is not available (e.g. a local checkout without Mongo),
we mark those DB-backed tests as skipped instead of letting them fail with
``CollectionWasNotInitialized``.
"""

import os

import httpx
import pytest
import pytest_asyncio

from src.db.models import (
    Article,
    Digest,
    DigestArticle,
    Interest,
    NotificationAttempt,
    PipelineRun,
    SavedArticle,
    Source,
    User,
    UserNotifierConfig,
    UserPreference,
)


def _mongo_available() -> bool:
    """Return True if a MongoDB instance is reachable at the configured URL."""
    try:
        from pymongo import MongoClient

        from src.config import config

        client = MongoClient(config.db.url, serverSelectionTimeoutMS=1500)
        client.admin.command("ping")
        client.close()
        return True
    except Exception:  # noqa: BLE001 - many failure modes, all mean "no DB"
        return False


# Resolve once at collection time so skipping is consistent across the session.
MONGO_AVAILABLE = _mongo_available()


@pytest_asyncio.fixture(scope="session", autouse=True)
async def _init_beanie():
    """Initialize Beanie once per session if MongoDB is available.

    Session-scoped for speed (re-initializing Beanie/Motor per test is slow).
    This relies on `asyncio_default_fixture_loop_scope`/`asyncio_default_test_loop_scope`
    being set to "session" in pyproject.toml so every async test shares the
    same event loop as this fixture — otherwise the Motor client ends up
    bound to a different loop than the test that uses it and raises
    "Future attached to a different loop".
    """
    if not MONGO_AVAILABLE:
        yield
        return

    from beanie import init_beanie
    from motor.motor_asyncio import AsyncIOMotorClient

    from src.config import config

    client = AsyncIOMotorClient(config.db.url)
    # A distinct database name on the same cluster, never the one the running
    # app actually uses — keeps test runs from writing real users/digests/etc.
    # into production data.
    database = client[f"{config.db.db_name}-test"]
    await init_beanie(
        database=database,
        document_models=[
            Source,
            Article,
            SavedArticle,
            Interest,
            Digest,
            DigestArticle,
            NotificationAttempt,
            PipelineRun,
            User,
            UserNotifierConfig,
            UserPreference,
        ],
    )
    yield
    client.close()


@pytest.fixture(autouse=True)
def _never_send_real_mail(monkeypatch):
    """A developer's .env holds working SMTP credentials, and sign-up now mails
    a confirmation link — tests must not send anything to example.com."""

    async def no_send(*args, **kwargs):
        return True

    monkeypatch.setattr("src.notifiers.mailer.send_action_email", no_send)
    monkeypatch.setattr("src.notifiers.email_notifier.EmailNotifier._send", no_send)


@pytest.fixture(autouse=True)
def _reset_rate_limits():
    """The limiter counts per client IP, and every test shares one."""
    from src.api.rate_limit import reset

    reset()
    yield
    reset()


@pytest_asyncio.fixture
async def api_client():
    """An httpx.AsyncClient wired directly to the FastAPI app (no real socket).

    Skips the app's lifespan (which calls ``init_db()``) since Beanie is
    already initialized by ``_init_beanie`` above against the same database.
    """
    from src.api.server import app

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


async def register_user(api_client: httpx.AsyncClient) -> str:
    """Register a fresh user via the real endpoint and return their bearer token."""
    import secrets

    email = f"test-{secrets.token_hex(8)}@example.com"
    response = await api_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "test-password-123", "name": "Test User"},
    )
    response.raise_for_status()
    return response.json()["api_token"]


# Marker applied via ``pytest_collection_modifyitems`` below so the DB tests
# are skipped cleanly when there is no MongoDB.
pytestmark = pytest.mark.skipif(
    not MONGO_AVAILABLE,
    reason="No MongoDB reachable - skipping Beanie-backed test",
)

# Test modules that hit the database (directly or via the API) and should be
# skipped, not failed, when no MongoDB is reachable.
_DB_BACKED_MODULES = (
    os.path.join("tests", "test_quality_evaluation"),
    os.path.join("tests", "test_api_notifier_config"),
    os.path.join("tests", "test_api_notifiers"),
    os.path.join("tests", "test_api_auth"),
    os.path.join("tests", "test_pipeline_lock"),
    os.path.join("tests", "test_interest_scope"),
    os.path.join("tests", "test_brief_mode"),
    os.path.join("tests", "test_api_access"),
    os.path.join("tests", "test_public_signup_isolation"),
    os.path.join("tests", "test_auth_recovery"),
    os.path.join("tests", "test_starter_digest"),
)


def pytest_collection_modifyitems(config, items):
    """Skip DB-backed tests when MongoDB is not available."""
    for item in items:
        if "mongo" in item.keywords or item.nodeid.startswith(_DB_BACKED_MODULES):
            item.add_marker(
                pytest.mark.skipif(
                    not MONGO_AVAILABLE,
                    reason="No MongoDB reachable - skipping Beanie-backed test",
                )
            )
