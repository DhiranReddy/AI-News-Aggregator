"""One message per recipient per run: merging digests, and fitting channel limits."""

import pytest

from src.notifiers.discord_notifier import DiscordNotifier
from src.notifiers.email_notifier import EmailNotifier
from src.notifiers.slack_notifier import SlackNotifier
from src.pipeline.aggregate import DigestDistributor, build_briefing


def _article(n: int, heavy: bool = False) -> dict:
    return {
        "id": str(n),
        "title": ("T" * 300) if heavy else f"Story {n}",
        "url": f"https://example.com/{'p' * 150 if heavy else n}/{n}",
        "ai_summary": "x" * (2000 if heavy else 40),
        "source_name": ("S" * 200) if heavy else "Source",
    }


def _digest(category: str, ids, heavy: bool = False) -> dict:
    return {
        "category": category,
        "summary": ("s" * 3000) if heavy else f"{category} brief",
        "articles": [_article(i, heavy) for i in ids],
    }


def test_briefing_merges_same_topic_and_lists_each_story_once():
    briefing = build_briefing(
        [_digest("AI Agents", [1, 2]), _digest("ai agents", [2, 3]), _digest("ML", [1])],
        top_n=10,
    )
    # "ML" only had story 1, already shown under AI Agents, so the topic is dropped.
    assert [s["category"] for s in briefing["sections"]] == ["AI Agents"]
    assert [a["id"] for a in briefing["sections"][0]["articles"]] == ["1", "2", "3"]
    assert briefing["title"] == "Vector Daily · 3 stories on AI Agents"


def test_briefing_title_names_two_topics_and_counts_the_rest():
    briefing = build_briefing([_digest(t, [i]) for i, t in enumerate("ABCD")], top_n=10)
    assert briefing["title"] == "Vector Daily · 4 stories on A, B +2 more"


def _big_briefing() -> dict:
    return build_briefing(
        [_digest(f"Topic {t}", range(t * 10, t * 10 + 10), heavy=True) for t in range(12)],
        top_n=10,
    )


@pytest.mark.asyncio
async def test_discord_splits_big_briefing_within_message_limits(monkeypatch):
    sent: list[dict] = []

    async def no_check(url):
        return None

    async def capture(self, client, url, payload):
        sent.append(payload)

    monkeypatch.setattr("src.notifiers.discord_notifier.assert_public_http_url", no_check)
    monkeypatch.setattr(DiscordNotifier, "_post_to_webhook", capture)

    ok, _ = await DiscordNotifier(webhook_urls=["https://discord.test/x"]).send_digest(
        _big_briefing()
    )

    assert ok
    assert sum(len(p["embeds"]) for p in sent) == 12
    for payload in sent:
        chars = sum(
            len(e["title"])
            + len(e["description"])
            + sum(len(f["name"]) + len(f["value"]) for f in e["fields"])
            + len(e.get("footer", {}).get("text", ""))
            for e in payload["embeds"]
        )
        assert len(payload["embeds"]) <= 10
        assert chars <= 6000


@pytest.mark.asyncio
async def test_slack_splits_big_briefing_into_50_block_messages(monkeypatch):
    sent: list[dict] = []

    async def no_check(url):
        return None

    async def capture(self, client, payload):
        sent.append(payload)

    monkeypatch.setattr("src.notifiers.slack_notifier.assert_public_http_url", no_check)
    monkeypatch.setattr(SlackNotifier, "_post", capture)

    briefing = _big_briefing()
    ok, _ = await SlackNotifier(webhook_url="https://hooks.slack.test/x").send_digest(briefing)

    assert ok
    assert len(sent) > 1
    assert all(len(p["blocks"]) <= 50 for p in sent)
    assert sum(len(p["blocks"]) for p in sent) == len(SlackNotifier()._build_blocks(briefing))


def test_email_renders_every_topic_in_html_and_plain_text():
    briefing = build_briefing([_digest("Robotics", [1]), _digest("OpenAI", [2])], top_n=10)
    notifier = EmailNotifier()
    html_body, text_body = notifier._build_html(briefing), notifier._build_text(briefing)
    for expected in ("Robotics", "OpenAI", "https://example.com/2/2"):
        assert expected in html_body
        assert expected in text_body
    assert "TOPIC 02 / 02" in html_body


def test_email_hides_match_score_for_fallback_summaries():
    article = {**_article(1), "relevance_score": 0.5}
    assert "50% MATCH" in EmailNotifier()._build_html({"category": "AI", "articles": [article]})
    fallback = {**article, "is_fallback": True}
    assert "% MATCH" not in EmailNotifier()._build_html({"category": "AI", "articles": [fallback]})


class _WorkingNotifier:
    async def send_digest(self, payload):
        return True, None


class _BrokenNotifier:
    async def send_digest(self, payload):
        return False, "SMTP authentication failed"


class _CrashingNotifier:
    async def send_digest(self, payload):
        raise RuntimeError("webhook revoked")


@pytest.mark.asyncio
async def test_failed_sends_are_collected_so_the_run_can_fail(monkeypatch):
    class _Repo:
        async def record_notification_attempt(self, *args, **kwargs):
            return None

        async def mark_sent(self, *args, **kwargs):
            return None

    monkeypatch.setattr("src.pipeline.aggregate.DigestRepository", _Repo)
    distributor = DigestDistributor(aggregator=None, summarizer=None, notifiers=[])

    await distributor._send_briefing(
        [_WorkingNotifier(), _BrokenNotifier(), _CrashingNotifier()],
        [_digest("AI", [1])],
        ["digest-1"],
    )

    assert distributor.delivery_failures == [
        "_broken: SMTP authentication failed",
        "_crashing: webhook revoked",
    ]
