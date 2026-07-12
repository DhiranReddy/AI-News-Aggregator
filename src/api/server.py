"""FastAPI REST API for the AI News Aggregator.

This module is intentionally thin: all route handlers live in
``src/api/routers`` and shared types/state in ``src/api/schemas`` and
``src/api/state``. This keeps the server entrypoint readable and lets
each resource area evolve independently.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.routers import articles, digests, health, notifiers, pipeline, sources
from src.config import config
from src.db.session import close_db, init_db

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize the database on startup and clean up on shutdown."""
    logger.info("Starting API server...")
    await init_db()
    try:
        yield
    finally:
        logger.info("Shutting down API server...")
        await close_db()


app = FastAPI(
    title="AI News Aggregator API",
    description=(
        "REST API for managing news sources, articles, "
        "digests, and triggering the aggregation pipeline."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.app.cors_origins,
    allow_credentials=config.app.cors_origins != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(sources.router)
app.include_router(articles.router)
app.include_router(digests.router)
app.include_router(pipeline.router)
app.include_router(notifiers.router)
