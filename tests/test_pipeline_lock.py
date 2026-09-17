"""Tests for the cross-process pipeline lock.

Found via a real bug: the scheduler and API run in separate OS processes
(see docker-compose.yml) and the old in-memory "is running" flag only ever
guarded the API process against itself — two PipelineRun records were found
60ms apart with identical results, proving the scheduler and a manual
trigger really can race.
"""

from types import SimpleNamespace

import pytest

from src.pipeline import _PipelineLock


def test_lock_uses_motor_collection_accessor(monkeypatch):
    """The lock should work with the Beanie collection API provided by this version."""

    class FakeCollection:
        def __init__(self):
            self.database = {"pipeline_locks": SimpleNamespace()}

    fake_collection = FakeCollection()
    fake_database_collection = fake_collection.database["pipeline_locks"]

    def fake_getter():
        return fake_collection

    monkeypatch.setattr("src.pipeline.PipelineRun.get_pymongo_collection", None, raising=False)
    monkeypatch.setattr("src.pipeline.PipelineRun.get_motor_collection", fake_getter, raising=False)

    lock = _PipelineLock()
    assert lock._collection() is fake_database_collection


@pytest.mark.asyncio
async def test_lock_blocks_concurrent_acquisition():
    lock_a = _PipelineLock()
    lock_b = _PipelineLock()
    try:
        assert await lock_a.acquire() is True
        assert await lock_b.acquire() is False
    finally:
        await lock_a.release()
        await lock_b.release()


@pytest.mark.asyncio
async def test_lock_is_reacquirable_after_release():
    lock_a = _PipelineLock()
    lock_b = _PipelineLock()
    try:
        assert await lock_a.acquire() is True
        await lock_a.release()
        assert await lock_b.acquire() is True
    finally:
        await lock_a.release()
        await lock_b.release()


@pytest.mark.asyncio
async def test_stale_lock_can_be_stolen():
    from datetime import datetime, timedelta, timezone

    lock_a = _PipelineLock()
    lock_b = _PipelineLock()
    try:
        assert await lock_a.acquire() is True
        # Simulate a crashed holder by backdating the lock past STALE_AFTER.
        stale_time = datetime.now(timezone.utc) - timedelta(hours=3)
        await lock_a._collection().update_one(
            {"_id": _PipelineLock.LOCK_ID}, {"$set": {"locked_at": stale_time}}
        )
        assert await lock_b.acquire() is True
    finally:
        await lock_a.release()
        await lock_b.release()
