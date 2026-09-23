"""Vector Daily - Main entry point.

Usage:
    python main.py                          # Start the scheduler (runs periodically)
    python main.py --once                   # Run the pipeline once immediately
    python main.py --dry-run                # Fetch only, no summarization or notifications
    python main.py --preview                # Preview digests without sending
    python main.py --init-db                # Initialize the database tables
    python main.py --api                    # Start the REST API server
    python main.py --list-sources           # List configured sources and exit
    python main.py --version                # Show version and exit
"""

import argparse
import asyncio
import logging
import sys

from src.config import config, validate_runtime_config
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

# Version
__version__ = "0.1.0"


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


def _print_digest_preview(digests: list[dict]) -> None:
    """Print a compact preview of generated digests."""
    if not digests:
        print("\nNo fresh digest candidates found.")
        return

    print(f"\nPreview Digests ({len(digests)})")
    print("=" * 72)
    for digest in digests:
        print(f"\n{digest.get('title', 'Untitled Digest')}")
        summary = digest.get("summary")
        if summary:
            print(summary)
        print("-" * 72)
        for article in digest.get("articles", []):
            print(f"- {article.get('title', 'No title')}")
            print(f"  Source: {article.get('source_name', 'Unknown')}")
            print(f"  URL: {article.get('url', '')}")
            article_summary = article.get("ai_summary")
            if article_summary:
                print(f"  Summary: {article_summary[:500]}")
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
        description="Vector Daily - Fetch, summarize, and deliver news digests."
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run the pipeline once immediately and exit.",
    )
    parser.add_argument(
        "--preview",
        action="store_true",
        help="Run the pipeline and preview digests without sending notifications.",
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
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Fetch articles only without summarization or notifications.",
    )
    parser.add_argument(
        "--send-mail",
        action="store_true",
        help="Send any email the API queued because its host blocks SMTP, then exit.",
    )
    parser.add_argument(
        "--version",
        action="store_true",
        help="Show version and exit.",
    )

    args = parser.parse_args()

    validate_runtime_config()

    if args.version:
        print(f"Vector Daily v{__version__}")
        return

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

    if args.dry_run:
        from src.pipeline import NewsPipeline

        logger.info("Running pipeline dry run (fetch only)...")
        await mongo_init_db()
        try:
            pipeline = NewsPipeline()
            articles = await pipeline.dry_run()
            print(f"\n📰 Fetched {len(articles)} articles (dry run, no summarization)")
            for a in articles:
                print(f"  - [{a.get('source_name', '?')}] {a.get('title', 'No title')}")
            print()
        finally:
            await close_db()
        return

    if args.preview:
        from src.pipeline import NewsPipeline

        logger.info("Running pipeline preview...")
        await mongo_init_db()
        try:
            pipeline = NewsPipeline()
            digests = await pipeline.preview()
            _print_digest_preview(digests)
        finally:
            await close_db()
        return

    if args.send_mail:
        from src.notifiers.mailer import flush_outbox

        await mongo_init_db()
        try:
            await flush_outbox()
        finally:
            await close_db()
        return

    if args.once:
        # Unlike the scheduler loop, a one-shot run (GitHub Actions) must exit
        # non-zero on failure so the workflow goes red and GitHub emails you.
        from src.pipeline import NewsPipeline

        logger.info("Running pipeline once...")
        await mongo_init_db()
        try:
            # This runner can reach an SMTP port, so clear anything the API
            # queued and couldn't hand off at the time. Never at the expense
            # of the digests themselves.
            from src.notifiers.mailer import flush_outbox

            try:
                await flush_outbox()
            except Exception as e:  # noqa: BLE001
                logger.warning("Could not flush queued mail: %s", e)
            result = await NewsPipeline().run_once()
        finally:
            await close_db()
        problems = []
        if result.get("ai_summaries_failed"):
            problems.append("no article got an AI summary")
        if result.get("delivery_failures"):
            problems.append(f"{result['delivery_failures']} deliveries failed")
        if problems:
            sys.exit(f"Pipeline ran, but {' and '.join(problems)} (see errors above).")
        logger.info("Pipeline run completed.")
        return

    # Default: start the scheduler
    logger.info("Starting Vector Daily scheduler...")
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
