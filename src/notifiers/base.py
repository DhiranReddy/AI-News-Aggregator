"""Base notifier interface for sending digests."""

import html
import re
from abc import ABC, abstractmethod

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


class BaseNotifier(ABC):
    """Abstract base class for notification channels."""

    @abstractmethod
    async def send_digest(self, digest_data: dict) -> bool:
        """
        Send a digest notification.

        Args:
            digest_data: Dict with keys: category, title, summary, articles

        Returns:
            True if sent successfully, False otherwise
        """
        ...

    @abstractmethod
    def is_configured(self) -> bool:
        """Check if this notifier has the necessary configuration."""
        ...
