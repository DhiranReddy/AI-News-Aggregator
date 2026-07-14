"""Beanie ODM model for user interests (DB-backed, UI manageable)."""

from datetime import datetime, timezone
from typing import Optional

from beanie import Document, Insert, before_event
from pydantic import Field


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Interest(Document):
    """A topic of interest used to group articles into digests."""

    name: str = Field(max_length=255)
    keywords: list[str] = []
    enabled: bool = True
    # Reserved for future per-user scoping (auth added later).
    user_id: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "interests"
        use_state_management = True
        indexes = ["user_id", "enabled"]

    @before_event(Insert)
    def set_created_at(self):
        self.created_at = utcnow()
        self.updated_at = utcnow()
