"""API routers package."""

from src.api.routers import (
    articles,
    auth,
    digests,
    health,
    interests,
    notifier_config,
    notifiers,
    pipeline,
    preferences,
    saved_articles,
    sources,
)

__all__ = [
    "articles",
    "auth",
    "digests",
    "health",
    "interests",
    "notifier_config",
    "notifiers",
    "pipeline",
    "preferences",
    "saved_articles",
    "sources",
]
