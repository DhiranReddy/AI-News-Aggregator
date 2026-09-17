"""Telegram notifier for sending digests via a bot."""

import html
import logging
from typing import Optional

import httpx

from src.config import config
from src.notifiers.base import BaseNotifier, digest_sections, strip_html
from src.retry import async_retry

logger = logging.getLogger(__name__)


class TelegramNotifier(BaseNotifier):
    """Send digest messages via a Telegram bot."""

    MAX_MESSAGE_LENGTH = 3900

    def __init__(self, bot_token: str | None = None, chat_ids: list[str] | None = None):
        self.bot_token = bot_token if bot_token is not None else config.telegram.bot_token
        self.chat_ids = chat_ids if chat_ids is not None else config.telegram.chat_ids

    def is_configured(self) -> bool:
        return bool(self.bot_token and self.chat_ids)

    async def send_digest(self, digest_data: dict) -> tuple[bool, Optional[str]]:
        """Send a digest as a formatted Telegram message."""
        if not self.is_configured():
            logger.warning("Telegram notifier is not configured")
            return False, "Telegram notifier is not configured"

        messages = self._build_messages(digest_data)
        success = True
        errors: list[str] = []

        async with httpx.AsyncClient(timeout=15.0) as client:
            for chat_id in self.chat_ids:
                for message in messages:
                    try:
                        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
                        payload = {
                            "chat_id": chat_id,
                            "text": message,
                            "parse_mode": "HTML",
                            "disable_web_page_preview": False,
                        }
                        response = await self._post(client, url, payload)
                        if response.is_error:
                            error_detail = response.text[:200]
                            logger.error(
                                "Telegram API rejected message for chat %s: HTTP %s - %s",
                                chat_id,
                                response.status_code,
                                error_detail,
                            )
                            success = False
                            errors.append(f"chat {chat_id}: HTTP {response.status_code}")
                            continue
                        logger.info("Digest sent to Telegram chat %s", chat_id)
                    except Exception as e:
                        logger.error("Failed to send Telegram message to %s: %s", chat_id, e)
                        success = False
                        errors.append(f"chat {chat_id}: {str(e)[:150]}")

        return success, "; ".join(errors)[:500] or None

    @async_retry()
    async def _post(self, client: httpx.AsyncClient, url: str, payload: dict) -> httpx.Response:
        """POST to the Telegram API, retrying on transient network failures.

        Deliberately does not raise on 4xx/5xx (Telegram API rejections like a
        bad chat_id are permanent, not transient) — the caller inspects
        `response.is_error` itself, same as before this helper existed.
        """
        return await client.post(url, json=payload)

    def _build_messages(self, digest_data: dict) -> list[str]:
        """Build one or more formatted Telegram messages from a digest or briefing."""
        sections = digest_sections(digest_data)
        stories = sum(len(section.get("articles", [])) for section in sections)

        messages: list[str] = []
        current = "<b>Vector Daily</b>"
        if stories:
            current += f" · {stories} {'story' if stories == 1 else 'stories'}"

        for section in sections:
            header = [f"\n<b>{self._escape(section.get('category') or 'News')}</b>"]
            summary = self._escape(section.get("summary", ""))
            if summary:
                header.append(f"<i>{self._truncate(summary, 700)}</i>")
            current = self._append_or_split(current, "\n".join(header) + "\n", messages)

            for i, article in enumerate(section.get("articles", [])[:10], 1):
                title = self._escape(article.get("title", "No title"))
                url = self._escape_url(article.get("url", "#"))
                source = self._escape(article.get("source_name", "Unknown"))
                ai_summary = self._escape(article.get("ai_summary", ""))

                article_lines = [
                    f'{i}. <a href="{url}">{self._truncate(title, 160)}</a>',
                    f"   <i>{self._truncate(source, 120)}</i>",
                ]
                if ai_summary:
                    # Short excerpt: a whole run's briefing should read like a chat, not a wall.
                    article_lines.append(f"   {self._truncate(ai_summary, 300)}")
                article_lines.append(f'   <a href="{url}">Read full article →</a>')
                article_lines.append("")

                current = self._append_or_split(current, "\n".join(article_lines), messages)

        current = self._append_or_split(current, "<i>Curated by Vector Daily</i>", messages)
        if current:
            messages.append(current)

        return messages

    def _append_or_split(self, current: str, block: str, messages: list[str]) -> str:
        if len(current) + len(block) + 2 <= self.MAX_MESSAGE_LENGTH:
            return f"{current}\n{block}"

        if current:
            messages.append(current)
        return block[: self.MAX_MESSAGE_LENGTH]

    def _escape(self, value: object) -> str:
        return html.escape(strip_html(value), quote=False)

    def _escape_url(self, value: object) -> str:
        return html.escape(strip_html(value) or "#", quote=True)

    def _truncate(self, value: str, max_length: int) -> str:
        if len(value) <= max_length:
            return value
        return value[: max_length - 3].rstrip() + "..."
