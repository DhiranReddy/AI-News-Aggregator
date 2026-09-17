"""Base notifier interface for sending digests."""

import html
import re
from abc import ABC, abstractmethod
from typing import Optional

# Matches any HTML/XML tag, e.g. <p>, <br/>, <a href="...">
_TAG_RE = re.compile(r"<[^>]+>")


def strip_html(value: object) -> str:
    """Remove HTML tags and decode entities from a value.

    Article content (titles, summaries, AI summaries) often arrives with
    embedded markup from RSS feeds or content extraction. Stripping it keeps
    messages clean across every notification channel.
    """
    text = str(value or "")
    text = _TAG_RE.sub("", text)
    return html.unescape(text).strip()


def digest_sections(digest_data: dict) -> list[dict]:
    """Topic sections of a briefing; a lone digest is its own single section.

    Each section has ``category``, ``summary`` and ``articles``.
    """
    return digest_data.get("sections") or [digest_data]


class BaseNotifier(ABC):
    """Abstract base class for notification channels."""

    @abstractmethod
    async def send_digest(self, digest_data: dict) -> tuple[bool, Optional[str]]:
        """
        Send a digest notification.

        Args:
            digest_data: Either one digest (keys: title, category, summary,
                articles) or a briefing (keys: title, sections) — read it
                through ``digest_sections()``.

        Returns:
            (success, error_message) — error_message is None on success, and
            a short human-readable reason on failure (persisted so delivery
            history can show *why* something failed, not just that it did).
        """
        ...

    @abstractmethod
    def is_configured(self) -> bool:
        """Check if this notifier has the necessary configuration."""
        ...
