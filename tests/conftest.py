"""Shared pytest fixtures.

The quality-evaluation tests in ``test_quality_evaluation.py`` exercise the
Beanie ODM against MongoDB. When a MongoDB instance is reachable (e.g. the
service container in CI) we initialize Beanie once per session so those tests
run for real. When it is not available (e.g. a local checkout without Mongo),
we mark those DB-backed tests as skipped instead of letting them fail with
``CollectionWasNotInitialized``.
"""

import os

import pytest
import pytest_asyncio

from src.db.models import (
    Article,
    Digest,
    DigestArticle,
    Interest,
    NotificationAttempt,
    PipelineRun,
    Source,
    User,
    UserNotifierConfig,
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
    """Initialize Beanie for the session if MongoDB is available."""
    if not MONGO_AVAILABLE:
        yield
        return

    from beanie import init_beanie
    from motor.motor_asyncio import AsyncIOMotorClient

    from src.config import config

    client = AsyncIOMotorClient(config.db.url)
    database = client[config.db.db_name]
    await init_beanie(
        database=database,
        document_models=[
            Source,
            Article,
            Interest,
            Digest,
            DigestArticle,
            NotificationAttempt,
            PipelineRun,
            User,
            UserNotifierConfig,
        ],
    )
    yield
    client.close()


# Marker applied via ``pytest_collection_modifyitems`` below so the DB tests
# are skipped cleanly when there is no MongoDB.
pytestmark = pytest.mark.skipif(
    not MONGO_AVAILABLE,
    reason="No MongoDB reachable - skipping Beanie-backed test",
)


def pytest_collection_modifyitems(config, items):
    """Skip DB-backed tests when MongoDB is not available."""
    for item in items:
        if "mongo" in item.keywords or item.nodeid.startswith(
            os.path.join("tests", "test_quality_evaluation")
        ):
            item.add_marker(
                pytest.mark.skipif(
                    not MONGO_AVAILABLE,
                    reason="No MongoDB reachable - skipping Beanie-backed test",
                )
            )
