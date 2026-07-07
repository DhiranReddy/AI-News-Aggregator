"""Telegram notifier for sending digests via a bot."""

import logging

import httpx

from src.config import config
from src.notifiers.base import BaseNotifier

logger = logging.getLogger(__name__)


class TelegramNotifier(BaseNotifier):
    """Send digest messages via a Telegram bot."""

    def is_configured(self) -> bool:
        return bool(config.telegram.bot_token and config.telegram.chat_ids)

    async def send_digest(self, digest_data: dict) -> bool:
        """Send a digest as a formatted Telegram message."""
        if not self.is_configured():
            logger.warning("Telegram notifier is not configured")
            return False

        message = self._build_message(digest_data)
        success = True

        async with httpx.AsyncClient(timeout=15.0) as client:
            for chat_id in config.telegram.chat_ids:
                try:
                    url = f"https://api.telegram.org/bot{config.telegram.bot_token}/sendMessage"
                    payload = {
                        "chat_id": chat_id,
                        "text": message,
                        "parse_mode": "HTML",
                        "disable_web_page_preview": False,
                    }
                    response = await client.post(url, json=payload)
                    response.raise_for_status()
                    logger.info("Digest sent to Telegram chat %s", chat_id)
                except Exception as e:
                    logger.error("Failed to send Telegram message to %s: %s", chat_id, e)
                    success = False

        return success

    def _build_message(self, digest_data: dict) -> str:
        """Build a formatted Telegram message from digest data."""
        category = digest_data.get("category", "News")
        summary = digest_data.get("summary", "")
        articles = digest_data.get("articles", [])

        lines = [
            f"<b>📰 {category}</b>",
            f"<i>{summary}</i>",
            "",
            "<b>Top Articles:</b>",
            "",
        ]

        for i, article in enumerate(articles[:10], 1):
            title = article.get("title", "No title")
            url = article.get("url", "#")
            source = article.get("source_name", "Unknown")
            ai_summary = article.get("ai_summary", "")

            lines.append(f"{i}. <a href='{url}'>{title}</a>")
            lines.append(f"   <i>{source}</i>")
            if ai_summary:
                # Truncate summary for Telegram message length limits
                short_summary = ai_summary[:200] + "..." if len(ai_summary) > 200 else ai_summary
                lines.append(f"   {short_summary}")
            lines.append("")

        lines.append("🤖 <i>Curated by AI News Aggregator</i>")

        return "\n".join(lines)
