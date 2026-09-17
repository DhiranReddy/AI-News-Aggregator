"""The Dashboard brief mode decides how many stories each topic gets."""

import pytest

from src.aggregator.engine import AggregationEngine
from src.config import config
from src.db.models import UserPreference


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        ("high-signal", 3),
        ("balanced", config.app.top_n_articles),
        ("deep-dive", config.app.top_n_articles * 2),
    ],
)
async def test_saved_brief_mode_sets_stories_per_topic(mode, expected):
    prefs = UserPreference(user_id=f"brief-mode-{mode}", digest_mode=mode)
    await prefs.insert()
    try:
        engine = AggregationEngine()
        await engine.load_interests(prefs.user_id)
        assert engine.stories_per_topic() == expected
    finally:
        await prefs.delete()


@pytest.mark.asyncio
async def test_mode_does_not_leak_to_the_next_target():
    prefs = UserPreference(user_id="brief-mode-leak", digest_mode="high-signal")
    await prefs.insert()
    try:
        engine = AggregationEngine()
        await engine.load_interests(prefs.user_id)
        await engine.load_interests(None)  # the global target has no preferences
        assert engine.stories_per_topic() == config.app.top_n_articles
    finally:
        await prefs.delete()
