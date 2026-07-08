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

    # Create indexes defined in the document models
    for model in [Source, Article, Digest, DigestArticle]:
        await model.get_settings().create_indexes()

    # Additional compound indexes for common queries
    await Article.get_motor_collection().create_index(
        [("is_digested", 1), ("ai_summary", 1), ("relevance_score", -1)],
        name="undigested_articles_idx",
    )
    await Article.get_motor_collection().create_index(
        [("ai_categories", 1), ("relevance_score", -1)],
        name="category_relevance_idx",
    )


async def close_db() -> None:
    """Close the MongoDB connection."""
    global client
    if client:
        client.close()
        client = None