"""Base notifier interface for sending digests."""

from abc import ABC, abstractmethod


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
