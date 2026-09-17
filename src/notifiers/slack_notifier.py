"""Slack notifier for sending digests via webhook."""

import logging
from typing import Optional

import httpx

from src.config import config
from src.fetchers.url_safety import assert_public_http_url
from src.notifiers.base import BaseNotifier, digest_sections, strip_html
from src.retry import async_retry

logger = logging.getLogger(__name__)


class SlackNotifier(BaseNotifier):
    """Send digest messages via Slack webhooks."""

    def __init__(self, webhook_url: str | None = None):
        self.webhook_url = webhook_url if webhook_url is not None else config.slack.webhook_url

    def is_configured(self) -> bool:
        return bool(self.webhook_url)

    async def send_digest(self, digest_data: dict) -> tuple[bool, Optional[str]]:
        """Send a digest as a Slack message with blocks."""
        if not self.is_configured():
            logger.warning("Slack notifier is not configured")
            return False, "Slack notifier is not configured"

        try:
            await assert_public_http_url(self.webhook_url)  # type: ignore[arg-type]
        except ValueError as e:
            logger.error("Refusing to send Slack digest to unsafe webhook URL: %s", e)
            return False, f"Unsafe webhook URL: {e}"

        blocks = self._build_blocks(digest_data)
        text = strip_html(digest_data.get("title") or "Vector Daily briefing")

        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                # Slack rejects messages with more than 50 blocks.
                for start in range(0, len(blocks), 50):
                    payload = {
                        "text": text,
                        "blocks": blocks[start : start + 50],
                        # A briefing has dozens of links; previews would bury it.
                        "unfurl_links": False,
                        "unfurl_media": False,
                    }
                    await self._post(client, payload)
                logger.info("Digest sent to Slack successfully")
                return True, None
        except Exception as e:
            logger.error("Failed to send Slack message: %s", e)
            return False, str(e)[:500]

    @async_retry()
    async def _post(self, client: httpx.AsyncClient, payload: dict) -> None:
        response = await client.post(self.webhook_url, json=payload)  # type: ignore[arg-type]
        response.raise_for_status()

    def _build_blocks(self, digest_data: dict) -> list[dict]:
        """Build Slack Block Kit blocks: a header, brief and stories per topic."""
        blocks: list[dict] = []
        for section in digest_sections(digest_data):
            category = strip_html(section.get("category") or "News")
            summary = strip_html(section.get("summary", ""))
            blocks.append(
                {
                    "type": "header",
                    # Header text is plain_text and capped at 150 characters.
                    "text": {"type": "plain_text", "text": f"📰 {category}"[:150], "emoji": True},
                }
            )
            if summary:
                blocks.append(
                    {"type": "section", "text": {"type": "mrkdwn", "text": summary[:2900]}}
                )

            for article in section.get("articles", [])[:10]:
                title = strip_html(article.get("title", "No title"))
                url = strip_html(article.get("url", ""))
                source = strip_html(article.get("source_name", "Unknown"))
                ai_summary = strip_html(article.get("ai_summary", ""))

                blocks.append(
                    {
                        "type": "section",
                        "text": {
                            "type": "mrkdwn",
                            "text": (
                                f"*<{url}|{title}>*\n_{source}_\n{ai_summary[:900]}"
                                f"\n<{url}|Read full article →>"
                            ),
                        },
                    }
                )
            blocks.append({"type": "divider"})

        blocks.append(
            {
                "type": "context",
                "elements": [
                    {
                        "type": "mrkdwn",
                        "text": "🤖 *Vector Daily* · Curated by AI",
                    }
                ],
            }
        )

        return blocks
