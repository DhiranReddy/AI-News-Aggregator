"""Discord notifier for sending digests via webhooks."""

import logging
from typing import Optional

import httpx

from src.config import config
from src.fetchers.url_safety import assert_public_http_url
from src.notifiers.base import BaseNotifier, strip_html
from src.retry import async_retry

logger = logging.getLogger(__name__)


class DiscordNotifier(BaseNotifier):
    """Send digest messages via Discord webhooks."""

    def __init__(self, webhook_urls: list[str] | None = None):
        self.webhook_urls = (
            webhook_urls if webhook_urls is not None else config.discord.webhook_urls
        )

    def is_configured(self) -> bool:
        return bool(self.webhook_urls)

    async def send_digest(self, digest_data: dict) -> tuple[bool, Optional[str]]:
        """Send a digest as a Discord embed."""
        if not self.is_configured():
            logger.warning("Discord notifier is not configured")
            return False, "Discord notifier is not configured"

        embed = self._build_embed(digest_data)
        success = True
        errors: list[str] = []

        async with httpx.AsyncClient(timeout=15.0) as client:
            for webhook_url in self.webhook_urls:
                try:
                    await assert_public_http_url(webhook_url)
                    payload = {
                        "username": "AI News Aggregator",
                        "avatar_url": "https://cdn-icons-png.flaticon.com/512/21/21601.png",
                        "embeds": [embed],
                    }
                    await self._post_to_webhook(client, webhook_url, payload)
                    logger.info("Digest sent to Discord webhook")
                except Exception as e:
                    logger.error("Failed to send Discord message: %s", e)
                    success = False
                    errors.append(str(e)[:200])

        return success, "; ".join(errors)[:500] or None

    @async_retry()
    async def _post_to_webhook(
        self, client: httpx.AsyncClient, webhook_url: str, payload: dict
    ) -> None:
        response = await client.post(webhook_url, json=payload)
        response.raise_for_status()

    def _build_embed(self, digest_data: dict) -> dict:
        """Build a Discord embed from digest data."""
        category = strip_html(digest_data.get("category", "News"))
        summary = strip_html(digest_data.get("summary", ""))
        articles = digest_data.get("articles", [])

        description = summary[:2000] if summary else ""

        fields = []
        for i, article in enumerate(articles[:5], 1):  # Max 5 articles for Discord embed limits
            title = strip_html(article.get("title", "No title"))
            url = strip_html(article.get("url", ""))
            source = strip_html(article.get("source_name", "Unknown"))
            ai_summary = strip_html(article.get("ai_summary", ""))

            # Leave headroom below the 1024-char field limit for the source
            # line and trailing link so neither gets cut off mid-markdown.
            field_value = f"[{source}]({url})\n{ai_summary[:700]}\n[Read full article →]({url})"
            fields.append(
                {
                    "name": f"{i}. {title[:100]}",
                    "value": field_value[:1024],  # Discord field value limit
                    "inline": False,
                }
            )

        embed = {
            "title": f"📰 {category}",
            "description": description[:2048],  # Discord description limit
            "color": 0x2563EB,  # Blue color
            "fields": fields,
            "footer": {
                "text": "AI News Aggregator · Curated by AI",
            },
            "timestamp": digest_data.get("created_at", ""),
        }

        return embed
