"""Base fetcher interface for all content sources."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class FetchedItem:
    """Normalized content item from any source type."""

    title: str
    url: str
    content: Optional[str] = None
    summary: Optional[str] = None
    author: Optional[str] = None
    published_at: Optional[datetime] = None
    image_url: Optional[str] = None
    metadata: Optional[dict] = None


class BaseFetcher(ABC):
    """Abstract base class for content fetchers."""

    def __init__(self, source_name: str, source_url: str):
        self.source_name = source_name
        self.source_url = source_url

    @abstractmethod
    async def fetch(self) -> list[FetchedItem]:
        """Fetch and return a list of content items from the source."""
        ...
