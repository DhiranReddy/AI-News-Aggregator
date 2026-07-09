"""Database session management with Beanie ODM (MongoDB)."""

from collections.abc import AsyncGenerator

from beanie import init_beanie
from motor.motor_asyncio import AsyncIOMotorClient

from src.config import config
from src.db.models import Article, Digest, DigestArticle, Source

client: AsyncIOMotorClient | None = None


async def get_session() -> AsyncGenerator[None, None]:
    """Yield a dummy session for compatibility with existing code patterns.
    Beanie uses document-level operations, so no session object is needed.
    """
    yield None


async def init_db() -> None:
    """Initialize Beanie with the MongoDB connection and create indexes."""
    global client
    client = AsyncIOMotorClient(config.db.url)
    database = client[config.db.db_name]

    await init_beanie(
        database=database,
        document_models=[
            Source,
            Article,
            Digest,
            DigestArticle,
        ],
    )



async def close_db() -> None:
    """Close the MongoDB connection."""
    global client
    if client:
        client.close()
        client = None
