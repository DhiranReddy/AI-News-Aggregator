"""Regression tests: every notifier must show the article link below the summary.

Each channel's render method is tested directly (no network) using a
representative digest built from a single article.
"""

from src.notifiers.discord_notifier import DiscordNotifier
from src.notifiers.email_notifier import EmailNotifier
from src.notifiers.slack_notifier import SlackNotifier
from src.notifiers.telegram_notifier import TelegramNotifier

DIGEST = {
    "category": "AI & Machine Learning",
    "summary": "Roundup of today's AI news.",
    "articles": [
        {
            "title": "A real headline about AI",
            "url": "https://example.com/real-article",
            "source_name": "Example News",
            "ai_summary": "A factual summary of what actually happened in the article.",
            "author": "Jane Doe",
            "published_at": "2026-07-23",
        }
    ],
}


def _summary_then_link_index(text: str, summary: str, url: str) -> tuple[int, int]:
    return text.index(summary), text.index(url, text.index(summary))


def test_telegram_shows_link_after_summary():
    message = TelegramNotifier(bot_token="t", chat_ids=["1"])._build_messages(DIGEST)[0]
    summary_i, link_i = _summary_then_link_index(
        message, "A factual summary", "https://example.com/real-article"
    )
    assert "Read full article" in message
    assert link_i > summary_i


def test_slack_shows_link_after_summary():
    blocks = SlackNotifier(webhook_url="https://hooks.slack.test/x")._build_blocks(DIGEST)
    article_block = next(
        b for b in blocks if "A factual summary" in b.get("text", {}).get("text", "")
    )
    text = article_block["text"]["text"]
    summary_i, link_i = _summary_then_link_index(
        text, "A factual summary", "https://example.com/real-article"
    )
    assert "Read full article" in text
    assert link_i > summary_i


def test_discord_shows_link_after_summary():
    embed = DiscordNotifier(webhook_urls=["https://discord.test/x"])._build_embed(DIGEST)
    value = embed["fields"][0]["value"]
    summary_i, link_i = _summary_then_link_index(
        value, "A factual summary", "https://example.com/real-article"
    )
    assert "Read full article" in value
    assert link_i > summary_i


def test_email_shows_link_after_summary():
    html = EmailNotifier()._build_html(DIGEST)
    summary_i, link_i = _summary_then_link_index(
        html, "A factual summary", "https://example.com/real-article"
    )
    assert "Read full article" in html
    assert link_i > summary_i
