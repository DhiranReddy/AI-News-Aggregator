"""Sync source configuration from YAML into the database."""

import logging

from src.db.repository import SourceRepository
from src.sources_loader import get_enabled_sources

logger = logging.getLogger(__name__)


async def sync_sources() -> int:
    """Upsert all enabled sources from the config file into the database.

    Returns the number of sources synced.
    """
    repo = SourceRepository()
    sources = get_enabled_sources()

    for src in sources:
        await repo.upsert_source(
            name=src["name"],
            source_type=src["type"],
            url=src["url"],
            categories=src.get("categories", []),
            enabled=src.get("enabled", True),
            freshness_hours=src.get("freshness_hours"),
            trust_weight=float(src.get("trust_weight", 1.0)),
            require_published_date=src.get("require_published_date"),
        )

    logger.info("Synced %d sources to database", len(sources))
    return len(sources)
