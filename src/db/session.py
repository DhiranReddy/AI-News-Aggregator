"""Database session management with Beanie ODM (MongoDB)."""

from beanie import init_beanie
from motor.motor_asyncio import AsyncIOMotorClient

from src.config import config
from src.db.models import (
    Article,
    Digest,
    DigestArticle,
    Interest,
    NotificationAttempt,
    OutboundEmail,
    PipelineRun,
    SavedArticle,
    Source,
    User,
    UserNotifierConfig,
    UserPreference,
)

# Every Document the app persists. Tests initialize Beanie from this same
# list, so a new model can't be registered in one place and missed in the other.
DOCUMENT_MODELS = [
    Source,
    Article,
    SavedArticle,
    Interest,
    Digest,
    DigestArticle,
    NotificationAttempt,
    PipelineRun,
    User,
    UserNotifierConfig,
    UserPreference,
    OutboundEmail,
]

client: AsyncIOMotorClient | None = None


async def init_db() -> None:
    """Initialize Beanie with the MongoDB connection and create indexes."""
    global client
    client = AsyncIOMotorClient(config.db.url)
    database = client[config.db.db_name]

    await init_beanie(
        database=database,  # type: ignore[arg-type]
        document_models=DOCUMENT_MODELS,
    )


async def close_db() -> None:
    """Close the MongoDB connection."""
    global client
    if client:
        client.close()
        client = None
