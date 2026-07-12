"""Blocked-keyword filtering for low-quality or unwanted articles."""

import logging

from src.config import config

logger = logging.getLogger(__name__)


def load_blocked_keywords() -> list[str]:
    """Load blocked/low-quality keywords from the configured file."""
    keywords: list[str] = []
    try:
        with open(config.app.blocked_keywords_file, "r") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    keywords.append(line.lower())
        if keywords:
            logger.info("Loaded %d blocked keywords", len(keywords))
    except FileNotFoundError:
        logger.debug("No blocked keywords file found at %s", config.app.blocked_keywords_file)
    except Exception as e:  # noqa: BLE001
        logger.warning("Failed to load blocked keywords: %s", e)
    return keywords


class Blocklist:
    """Checks articles against a list of blocked keywords."""

    def __init__(self, keywords: list[str] | None = None):
        self.keywords = keywords if keywords is not None else load_blocked_keywords()

    def is_blocked(self, title: str, content: str) -> bool:
        """Return True if the article matches any blocked keyword."""
        if not self.keywords:
            return False
        text = (title + " " + content).lower()
        return any(keyword in text for keyword in self.keywords)
