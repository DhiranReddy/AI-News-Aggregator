"""Seed development data for the local AI news aggregator UI.

Refuses to run against a non-local DATABASE_URL (e.g. Atlas) unless
--allow-remote is passed, so demo users and fake notifier settings never
leak into a real deployment.
"""

from __future__ import annotations

import asyncio
import sys
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.api.routers.auth import _hash_password, _hash_token  # noqa: E402
from src.config import config  # noqa: E402
from src.db.models import (  # noqa: E402
    Article,
    Digest,
    DigestArticle,
    Interest,
    PipelineRun,
    Source,
    User,
    UserNotifierConfig,
    utcnow,
)
from src.db.session import close_db, init_db  # noqa: E402

DEMO_EMAIL = "demo@signal.ai"
DEMO_PASSWORD = "password123"
LOCAL_DB_HOSTS = {"localhost", "127.0.0.1", "::1"}


def is_local_db(url: str) -> bool:
    """True only for plain mongodb:// URLs whose every host is this machine."""
    parts = urlsplit(url)
    hosts = [h.rsplit(":", 1)[0].strip("[]") for h in parts.netloc.rsplit("@", 1)[-1].split(",")]
    return parts.scheme == "mongodb" and all(host in LOCAL_DB_HOSTS for host in hosts)


async def upsert_user() -> User:
    user = await User.find_one({"email": DEMO_EMAIL})
    if user:
        user.name = "Demo Operator"
        user.password_hash = _hash_password(DEMO_PASSWORD)
        await user.save()
        return user

    user = User(
        email=DEMO_EMAIL,
        name="Demo Operator",
        password_hash=_hash_password(DEMO_PASSWORD),
        api_token=_hash_token("antok_demo_development_token_change_me"),
    )
    await user.insert()
    return user


async def upsert_sources() -> list[Source]:
    rows = [
        {
            "name": "DeepLearning.AI Blog",
            "type": "rss",
            "url": "https://www.deeplearning.ai/blog/feed/",
            "categories": ["research", "education"],
            "trust_weight": 1.15,
            "last_item_count": 18,
            "health_status": "healthy",
        },
        {
            "name": "The Gradient",
            "type": "rss",
            "url": "https://thegradient.pub/rss/",
            "categories": ["research", "ml-systems"],
            "trust_weight": 1.08,
            "last_item_count": 7,
            "health_status": "healthy",
        },
        {
            "name": "AI Engineering Notes",
            "type": "web",
            "url": "https://example.com/ai-engineering-notes",
            "categories": ["agents", "infrastructure"],
            "trust_weight": 0.92,
            "last_item_count": 4,
            "health_status": "degraded",
            "last_error": "Demo source: last crawl returned fewer items than usual.",
        },
    ]
    sources: list[Source] = []
    for row in rows:
        source = await Source.find_one({"url": row["url"]})
        if not source:
            source = Source(
                name=row["name"],
                type=row["type"],
                url=row["url"],
                categories=row["categories"],
                trust_weight=row["trust_weight"],
            )
            await source.insert()
        source.name = row["name"]
        source.source_type = row["type"]
        source.categories = row["categories"]
        source.trust_weight = row["trust_weight"]
        source.enabled = True
        source.last_fetch_at = utcnow()
        source.last_success_at = utcnow() if row["health_status"] == "healthy" else None
        source.last_item_count = row["last_item_count"]
        source.total_fetches = max(source.total_fetches, 3)
        source.total_successes = max(source.total_successes, 2)
        source.health_status = row["health_status"]
        source.last_error = row.get("last_error")
        await source.save()
        sources.append(source)
    return sources


async def upsert_interests(user: User) -> None:
    rows = [
        ("AI agents", ["agents", "tool use", "planning", "automation"]),
        ("Model releases", ["frontier model", "open weights", "benchmark", "inference"]),
        ("AI infrastructure", ["serving", "vector database", "evals", "observability"]),
        ("Safety and policy", ["alignment", "regulation", "risk", "governance"]),
    ]
    for name, keywords in rows:
        interest = await Interest.find_one({"name": name, "user_id": str(user.id)})
        if not interest:
            interest = Interest(name=name, user_id=str(user.id))
            await interest.insert()
        interest.keywords = keywords
        interest.enabled = True
        await interest.save()


async def upsert_articles(sources: list[Source]) -> list[Article]:
    now = utcnow()
    rows = [
        (
            sources[0],
            "Open-source agent frameworks converge on tool reliability",
            "https://example.com/demo/open-source-agent-frameworks",
            (
                "Framework maintainers are standardizing retries, structured tool results, "
                "and evaluation hooks for production agents."
            ),
            ["agents", "infrastructure"],
            0.91,
            4,
        ),
        (
            sources[1],
            "Small language models get better at private enterprise search",
            "https://example.com/demo/small-model-enterprise-search",
            (
                "New retrieval recipes combine reranking, query rewriting, and compact models "
                "for lower-latency internal knowledge systems."
            ),
            ["retrieval", "model releases"],
            0.84,
            2,
        ),
        (
            sources[2],
            "Evaluation pipelines move closer to continuous monitoring",
            "https://example.com/demo/continuous-ai-evals",
            "Teams are treating evals as a live product metric, not a one-time launch checklist.",
            ["evals", "ml-systems"],
            0.78,
            1,
        ),
        (
            sources[0],
            "AI policy teams publish practical model deployment checklists",
            "https://example.com/demo/policy-deployment-checklists",
            (
                "The latest guidance focuses on incident reporting, provenance, and internal "
                "access controls for generated content."
            ),
            ["policy", "safety"],
            0.73,
            -1,
        ),
    ]
    articles: list[Article] = []
    for index, (source, title, url, summary, categories, score, feedback) in enumerate(rows):
        article = await Article.find_one({"url": url})
        if not article:
            article = Article(source=source, title=title, url=url)
            await article.insert()
        article.title = title
        article.source = source
        article.summary = summary
        article.ai_summary = summary
        article.ai_categories = categories
        article.relevance_score = score
        article.feedback_score = feedback
        article.published_at = now - timedelta(hours=2 + index * 5)
        article.fetched_at = now - timedelta(hours=1 + index * 4)
        article.author = "Signal Demo Desk"
        article.is_digested = index < 3
        await article.save()
        articles.append(article)
    return articles


async def upsert_digest(user: User, articles: list[Article]) -> None:
    title = "Today in agents, evals, and private search"
    digest = await Digest.find_one({"title": title, "user_id": str(user.id)})
    article_ids = [str(article.id) for article in articles[:3]]
    if not digest:
        digest = Digest(
            title=title,
            summary=(
                "Agent frameworks, enterprise retrieval, and continuous evals are becoming "
                "the practical center of AI product work."
            ),
            category="AI operations",
            user_id=str(user.id),
            article_count=len(article_ids),
            article_ids=article_ids,
            sent_via=["in-app"],
            sent_at=utcnow(),
        )
        await digest.insert()
    else:
        digest.summary = (
            "Agent frameworks, enterprise retrieval, and continuous evals are becoming "
            "the practical center of AI product work."
        )
        digest.category = "AI operations"
        digest.user_id = str(user.id)
        digest.article_count = len(article_ids)
        digest.article_ids = article_ids
        digest.sent_via = ["in-app"]
        digest.sent_at = utcnow()
        await digest.save()

    existing_links = await DigestArticle.find({"digest.$id": digest.id}).to_list()
    linked_ids: set[str] = set()
    for link in existing_links:
        linked_article = await link.article.fetch()
        if linked_article:
            linked_ids.add(str(linked_article.id))
    for position, article in enumerate(articles[:3]):
        if str(article.id) in linked_ids:
            continue
        await DigestArticle(digest=digest, article=article, position=position).insert()


async def upsert_dispatch(user: User) -> None:
    rows = [
        ("telegram", {"bot_token": "demo-token-not-real", "chat_ids": ["123456789"]}, True),
        ("slack", {"webhook_url": "https://hooks.slack.com/services/demo/not-real"}, False),
        ("discord", {"webhook_urls": ["https://discord.com/api/webhooks/demo/not-real"]}, False),
    ]
    for channel, config_data, enabled in rows:
        config = await UserNotifierConfig.find_one({"user_id": str(user.id), "channel": channel})
        if not config:
            config = UserNotifierConfig(user_id=str(user.id), channel=channel)
            await config.insert()
        config.config_data = config_data
        config.enabled = enabled
        await config.save()


async def upsert_pipeline_run() -> None:
    latest = await PipelineRun.find_one({"message": "Demo seed scan"})
    if not latest:
        latest = PipelineRun(message="Demo seed scan")
        await latest.insert()
    latest.status = "success"
    latest.fetched_articles = 4
    latest.digests_created = 1
    latest.started_at = utcnow() - timedelta(minutes=8)
    latest.finished_at = utcnow() - timedelta(minutes=7)
    await latest.save()


async def main() -> None:
    if not is_local_db(config.db.url) and "--allow-remote" not in sys.argv:
        sys.exit(
            "Refusing to seed demo data into a non-local database. "
            "Point DATABASE_URL at localhost, or pass --allow-remote if you really mean it."
        )
    await init_db()
    try:
        user = await upsert_user()
        sources = await upsert_sources()
        await upsert_interests(user)
        articles = await upsert_articles(sources)
        await upsert_digest(user, articles)
        await upsert_dispatch(user)
        await upsert_pipeline_run()
    finally:
        await close_db()
    print(f"Seeded demo data. Login with {DEMO_EMAIL} / {DEMO_PASSWORD}")


if __name__ == "__main__":
    asyncio.run(main())
