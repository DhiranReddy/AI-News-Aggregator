"""Factory for creating the appropriate fetcher based on source type."""

import logging

from src.fetchers.base import BaseFetcher
from src.fetchers.rss_fetcher import RSSFetcher
from src.fetchers.web_fetcher import WebFetcher

logger = logging.getLogger(__name__)


def create_fetcher(source_type: str, source_name: str, source_url: str) -> BaseFetcher:
    """Create the appropriate fetcher for the given source type."""
    fetchers = {
        "rss": RSSFetcher,
        "youtube": RSSFetcher,  # YouTube channels use RSS under the hood
        "web": WebFetcher,
    }

    fetcher_class = fetchers.get(source_type)
    if not fetcher_class:
        raise ValueError(f"Unsupported source type: {source_type}")

    logger.debug("Created %s for '%s'", fetcher_class.__name__, source_name)
    return fetcher_class(source_name, source_url)
