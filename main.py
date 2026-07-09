"""AI News Aggregator - Main entry point.

Usage:
    python main.py                          # Start the scheduler (runs periodically)
    python main.py --once                   # Run the pipeline once immediately
    python main.py --init-db                # Initialize the database tables
    python main.py --api                    # Start the REST API server
    python main.py --list-sources           # List configured sources and exit
"""

import argparse
import asyncio
import logging
import sys

from src.config import config
from src.db.session import close_db
from src.db.session import init_db as mongo_init_db
from src.scheduler import NewsScheduler

# Configure logging
logging.basicConfig(
    level=getattr(logging, config.app.log_level.upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

logger = logging.getLogger(__name__)


def _print_sources() -> None:
    """Print configured sources and interests."""
    from src.sources_loader import get_enabled_sources, get_user_interests

    sources = get_enabled_sources()
    interests = get_user_interests()
    print(f"\n📡 Configured Sources ({len(sources)}):")
    print("-" * 60)
    for s in sources:
        status = "✅" if s.get("enabled", True) else "❌"
        print(f"  {status} [{s['type'].upper():>7}] {s['name']}")
        print(f"         {s['url']}")
        print(f"         Categories: {', '.join(s.get('categories', []))}")
        print()
    print(f"\n🎯 User Interests ({len(interests)}):")
    print("-" * 60)
    for i in interests:
        status = "✅" if i.get("enabled", True) else "❌"
        print(f"  {status} {i['name']}")
        print(f"     Keywords: {', '.join(i.get('keywords', []))}")
        print()


async def _run_api_server() -> None:
    """Start the FastAPI REST API server."""
    from uvicorn import Config, Server

    api_host = config.app.api_host
    api_port = config.app.api_port

    logger.info("Starting API server at %s:%s...", api_host, api_port)
    config_obj = Config(
        "src.api.server:app",
        host=api_host,
        port=api_port,
        reload=False,
        log_level=config.app.log_level.lower(),
    )
    server = Server(config_obj)
    await server.serve()


async def main() -> None:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="AI News Aggregator - Fetch, summarize, and deliver news digests."
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run the pipeline once immediately and exit.",
    )
    parser.add_argument(
        "--init-db",
        action="store_true",
        help="Initialize database tables and exit.",
    )
    parser.add_argument(
        "--api",
        action="store_true",
        help="Start the REST API server.",
    )
    parser.add_argument(
        "--list-sources",
        action="store_true",
        help="List configured sources and exit.",
    )

    args = parser.parse_args()

    if args.list_sources:
        _print_sources()
        return

    if args.init_db:
        logger.info("Initializing database...")
        await mongo_init_db()
        logger.info("Database initialized successfully!")
        return

    if args.api:
        await _run_api_server()
        return

    if args.once:
        logger.info("Running pipeline once...")
        await mongo_init_db()
        scheduler = NewsScheduler()
        await scheduler.run_once_now()
        logger.info("Pipeline run completed.")
        return

    # Default: start the scheduler
    logger.info("Starting AI News Aggregator scheduler...")
    await mongo_init_db()
    scheduler = NewsScheduler()
    scheduler.start()

    try:
        while True:
            await asyncio.sleep(60)
    except KeyboardInterrupt:
        logger.info("Shutting down...")
        scheduler.stop()
    finally:
        await close_db()
        logger.info("Database connection closed.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(0)
