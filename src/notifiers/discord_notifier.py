"""Discord notifier for sending digests via webhooks."""

import logging
from typing import Optional

import httpx

from src.config import config
from src.fetchers.url_safety import assert_public_http_url
from src.notifiers.base import BaseNotifier, digest_sections, strip_html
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

        batches = self._embed_batches(self._build_embeds(digest_data))
        success = True
        errors: list[str] = []

        async with httpx.AsyncClient(timeout=15.0) as client:
            for webhook_url in self.webhook_urls:
                try:
                    await assert_public_http_url(webhook_url)
                    for embeds in batches:
                        payload = {
                            "username": "Vector Daily",
                            "avatar_url": "https://cdn-icons-png.flaticon.com/512/21/21601.png",
                            "embeds": embeds,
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

    def _build_embeds(self, digest_data: dict) -> list[dict]:
        """One embed per topic section, footer on the last one."""
        embeds = [self._build_embed(section) for section in digest_sections(digest_data)]
        embeds[-1]["footer"] = {"text": "Vector Daily · Curated by AI"}
        return embeds

    def _build_embed(self, section: dict) -> dict:
        """Build a Discord embed for one topic section.

        Sized so a single embed always fits Discord's 6000-character message
        budget: title <= 256, description <= 1000, 5 fields of <= 104 + 700.
        """
        category = strip_html(section.get("category") or "News")
        summary = strip_html(section.get("summary", ""))

        fields = []
        for i, article in enumerate(section.get("articles", [])[:5], 1):
            title = strip_html(article.get("title", "No title"))
            url = strip_html(article.get("url", ""))
            source = strip_html(article.get("source_name", "Unknown"))
            ai_summary = strip_html(article.get("ai_summary", ""))

            # Short excerpt so the trailing link survives the 700-char cap.
            field_value = (
                f"[{source[:80]}]({url})\n{ai_summary[:250]}\n[Read full article →]({url})"
            )
            fields.append(
                {"name": f"{i}. {title[:100]}", "value": field_value[:700], "inline": False}
            )

        return {
            "title": f"📰 {category}"[:256],
            "description": summary[:1000],
            "color": 0xC5ED4C,  # Vector Daily lime
            "fields": fields,
        }

    @staticmethod
    def _embed_batches(embeds: list[dict]) -> list[list[dict]]:
        """Group embeds into messages: Discord allows 10 embeds and 6000
        characters (titles, descriptions, fields, footers) per message."""
        batches: list[list[dict]] = []
        batch_chars = 0
        for embed in embeds:
            chars = (
                len(embed["title"])
                + len(embed["description"])
                + sum(len(f["name"]) + len(f["value"]) for f in embed["fields"])
                + len(embed.get("footer", {}).get("text", ""))
            )
            if not batches or len(batches[-1]) == 10 or batch_chars + chars > 6000:
                batches.append([])
                batch_chars = 0
            batches[-1].append(embed)
            batch_chars += chars
        return batches
