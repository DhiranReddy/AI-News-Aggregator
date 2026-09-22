"""A new account shouldn't stare at an empty feed until the next scheduled run."""

import secrets

import httpx
import pytest

from src.db.models import Article, Digest, Source
from src.pipeline.aggregate import build_starter_digest
from tests.conftest import register_user


async def _seed_article(source: Source, title: str) -> Article:
    return await Article(
        source=source,
        title=title,
        url=f"https://example.com/{secrets.token_hex(8)}",
        ai_summary=f"A summary of {title}.",
        relevance_score=0.9,
    ).insert()


@pytest.mark.asyncio
async def test_adding_a_topic_digests_what_is_already_there(api_client: httpx.AsyncClient):
    token = await register_user(api_client)
    headers = {"Authorization": f"Bearer {token}"}
    me = (await api_client.get("/api/v1/auth/me", headers=headers)).json()

    shared = await Source(
        name="Shared", source_type="rss", url=f"https://feed.test/{secrets.token_hex(6)}.xml"
    ).insert()
    private = await Source(
        name="Someone else's",
        source_type="rss",
        url=f"https://feed.test/{secrets.token_hex(6)}.xml",
        user_id="another-user",
    ).insert()
    wanted = await _seed_article(shared, "Robotics funding hits a new high")
    hidden = await _seed_article(private, "Robotics startup raises a round")

    created = await api_client.post(
        "/api/v1/interests",
        headers=headers,
        json={"name": "Robotics", "keywords": ["robotics"], "enabled": True},
    )
    assert created.status_code == 201

    digest = await Digest.find_one({"user_id": me["id"], "category": "Robotics"})
    assert digest is not None
    assert str(wanted.id) in digest.article_ids
    # Another account's own feed stays out of it.
    assert str(hidden.id) not in digest.article_ids
    # Nothing was consumed: the next scheduled run still sees these articles.
    assert (await Article.get(wanted.id)).is_digested is False

    # Running again doesn't pile up duplicates.
    assert await build_starter_digest(me["id"], "Robotics") is None

    await digest.delete()
    for doc in (wanted, hidden, shared, private):
        await doc.delete()
