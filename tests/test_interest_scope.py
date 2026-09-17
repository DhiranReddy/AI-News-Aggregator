"""The global (user_id=None) digest target must not pick up users' own topics.

Found in production: the global briefing listed every account's interests,
including a deleted demo user's, instead of the sources.yaml topics.
"""

import pytest

from src.aggregator.engine import AggregationEngine
from src.db.models import Interest


@pytest.mark.asyncio
async def test_global_target_ignores_user_owned_interests(monkeypatch):
    yaml_interests = [{"name": "From YAML", "keywords": ["yaml"], "enabled": True}]
    monkeypatch.setattr("src.aggregator.engine.get_user_interests", lambda: yaml_interests)
    owned = Interest(name="Someone else's topic", keywords=["x"], user_id="scope-test-user")
    await owned.insert()
    try:
        engine = AggregationEngine()
        global_names = [i["name"] for i in await engine.load_interests(None)]
        user_names = [i["name"] for i in await engine.load_interests("scope-test-user")]
    finally:
        await owned.delete()

    assert "Someone else's topic" not in global_names
    assert user_names == ["Someone else's topic"]
