"""FastAPI REST API for Vector Daily.

This module is intentionally thin: all route handlers live in
``src/api/routers`` and shared types/state in ``src/api/schemas`` and
``src/api/state``. This keeps the server entrypoint readable and lets
each resource area evolve independently.

All routers are mounted under the ``/api/v1`` prefix to match the
frontend's API base path.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.routers import (
    articles,
    auth,
    digests,
    evaluate,
    health,
    interests,
    notifier_config,
    notifiers,
    pipeline,
    preferences,
    saved_articles,
    sources,
)
from src.config import config, validate_runtime_config
from src.db.session import close_db, init_db

logger = logging.getLogger(__name__)

API_PREFIX = "/api/v1"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize the database on startup and clean up on shutdown."""
    logger.info("Starting API server...")
    validate_runtime_config()
    await init_db()
    try:
        yield
    finally:
        logger.info("Shutting down API server...")
        await close_db()


app = FastAPI(
    title="Vector Daily API",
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

app.include_router(auth.router, prefix=API_PREFIX)
app.include_router(health.router, prefix=API_PREFIX)
app.include_router(sources.router, prefix=API_PREFIX)
app.include_router(articles.router, prefix=API_PREFIX)
app.include_router(digests.router, prefix=API_PREFIX)
app.include_router(interests.router, prefix=API_PREFIX)
app.include_router(pipeline.router, prefix=API_PREFIX)
app.include_router(preferences.router, prefix=API_PREFIX)
app.include_router(saved_articles.router, prefix=API_PREFIX)
app.include_router(notifiers.router, prefix=API_PREFIX)
app.include_router(notifier_config.router, prefix=API_PREFIX)
app.include_router(evaluate.router, prefix=API_PREFIX)
