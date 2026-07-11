"""Main orchestrator: fetch, summarize, aggregate, and notify."""

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from src.aggregator.engine import AggregationEngine
from src.config import config
from src.db.repository import ArticleRepository, DigestRepository, SourceRepository
from src.fetchers.factory import create_fetcher
from src.notifiers.factory import get_configured_notifiers
from src.sources_loader import get_enabled_sources
from src.summarizer.factory import create_summarizer

logger = logging.getLogger(__name__)


class NewsPipeline:
    """End-to-end pipeline: Fetch → Summarize → Aggregate → Notify."""

    def __init__(self):
        self.summarizer = create_summarizer()
        self.aggregator = AggregationEngine()
        self.notifiers = get_configured_notifiers()
        self.fetch_semaphore = asyncio.Semaphore(max(1, config.app.max_fetch_concurrency))
        self.summary_semaphore = asyncio.Semaphore(max(1, config.app.max_summary_concurrency))
        # Load blocklisted keywords
        self.blocked_keywords = self._load_blocked_keywords()

    def _load_blocked_keywords(self) -> list[str]:
        """Load blocked/low-quality keywords from file."""
        keywords = []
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
        except Exception as e:
            logger.warning("Failed to load blocked keywords: %s", e)
        return keywords

    def _is_blocked(self, title: str, content: str) -> bool:
        """Check if an article matches any blocked keywords."""
        if not self.blocked_keywords:
            return False
        text = (title + " " + content).lower()
        for keyword in self.blocked_keywords:
            if keyword in text:
                return True
        return False

    async def run_once(self) -> None:
        """Execute one complete pipeline cycle."""
        logger.info("Starting news pipeline cycle...")

        try:
            await self._sync_sources()
            articles = await self._fetch_all()
            await self._summarize_all(articles)
            await self._aggregate_and_notify()
            logger.info("Pipeline cycle completed successfully")
        except Exception as e:
            logger.exception("Pipeline cycle failed: %s", e)
            raise

    async def _sync_sources(self) -> None:
        """Sync source configurations from YAML to database."""
        repo = SourceRepository()
        sources = get_enabled_sources()

        for src in sources:
            await repo.upsert_source(
                name=src["name"],
                source_type=src["type"],
                url=src["url"],
                categories=src.get("categories", []),
                enabled=src.get("enabled", True),
            )

        logger.info("Synced %d sources to database", len(sources))

    async def _fetch_all(self) -> list[dict]:
        """Fetch articles from all enabled sources."""
        repo = SourceRepository()
        article_repo = ArticleRepository()
        sources = await repo.get_enabled_sources()

        all_articles: list[dict] = []
        fetch_tasks = []

        for source in sources:
            try:
                fetcher = create_fetcher(source.source_type, source.name, source.url)
                fetch_tasks.append(self._fetch_source_limited(fetcher, source, article_repo))
            except ValueError as e:
                logger.warning("Skipping source '%s': %s", source.name, e)
                continue

        results = await asyncio.gather(*fetch_tasks, return_exceptions=True)
        for result in results:
            if isinstance(result, Exception):
                logger.error("Fetch error: %s", result)
            elif result:
                all_articles.extend(result)

        logger.info("Total new/updated articles fetched: %d", len(all_articles))
        return all_articles

    async def _fetch_source_limited(
        self, fetcher, source, article_repo: ArticleRepository
    ) -> list[dict]:
        """Fetch from a source while respecting the configured concurrency limit."""
        async with self.fetch_semaphore:
            return await self._fetch_source(fetcher, source, article_repo)

    async def _fetch_source(self, fetcher, source, article_repo: ArticleRepository) -> list[dict]:
        """Fetch from a single source and store articles in DB."""
        try:
            items = await fetcher.fetch()
        except Exception as e:
            logger.error("Failed to fetch from '%s': %s", source.name, e)
            return []

        # Only keep articles published within the fetch interval window
        interval_hours = config.app.fetch_interval_minutes / 60.0
        cutoff = datetime.now(timezone.utc) - timedelta(hours=interval_hours)

        stored_articles = []
        for item in items:
            try:
                # Keep digests fresh: skip old articles, and optionally skip undated items.
                if item.published_at is None:
                    if config.app.require_published_date:
                        logger.debug("Skipped undated article: %s", item.title)
                        continue
                elif item.published_at < cutoff:
                    continue

                # Skip articles matching blocked keywords
                if self._is_blocked(item.title, item.content or ""):
                    logger.debug("Skipped blocked article: %s", item.title)
                    continue

                # Dedup check
                dup = await article_repo.get_duplicate(
                    item.title,
                    item.url,
                    window_hours=config.app.dedup_window_hours,
                )
                if dup:
                    continue

                article = await article_repo.upsert_article(
                    source_id=str(source.id),
                    title=item.title,
                    url=item.url,
                    content=item.content,
                    summary=item.summary,
                    author=item.author,
                    published_at=item.published_at,
                    image_url=item.image_url,
                    extra_data=item.metadata,
                )
                stored_articles.append(
                    {
                        "id": str(article.id),
                        "title": article.title,
                        "url": article.url,
                        "content": article.content,
                        "summary": article.summary,
                        "source_name": source.name,
                        "published_at": article.published_at,
                    }
                )
            except Exception as e:
                logger.warning("Failed to store article '%s': %s", item.title, e)
                continue

        return stored_articles

    async def _summarize_all(self, articles: list[dict]) -> None:
        """Run AI summarization on all fetched articles."""
        if not articles:
            logger.info("No articles to summarize")
            return

        repo = ArticleRepository()
        tasks = []

        for article in articles:
            tasks.append(self._summarize_article_limited(repo, article))

        results = await asyncio.gather(*tasks, return_exceptions=True)
        success_count = sum(1 for r in results if r is True)
        logger.info("AI summaries generated for %d/%d articles", success_count, len(articles))

    async def _summarize_article_limited(self, repo: ArticleRepository, article: dict) -> bool:
        """Summarize one article while respecting the configured concurrency limit."""
        async with self.summary_semaphore:
            return await self._summarize_article(repo, article)

    async def _summarize_article(self, repo: ArticleRepository, article: dict) -> bool:
        """Summarize a single article using LLM."""
        try:
            result = await self.summarizer.summarize(
                title=article["title"],
                content=article.get("content"),
                summary=article.get("summary"),
            )

            await repo.update_ai_fields(
                article_id=article["id"],
                ai_summary=result["ai_summary"],
                ai_categories=result["ai_categories"],
                relevance_score=result["relevance_score"],
            )
            return True
        except Exception as e:
            logger.warning("Failed to summarize '%s': %s", article.get("title", ""), e)
            return False

    async def _aggregate_and_notify(self) -> None:
        """Group articles by interests, create digests, and send notifications."""
        if not self.notifiers:
            logger.info("No notifiers configured, skipping notification step")
            return

        article_repo = ArticleRepository()
        digest_repo = DigestRepository()

        # Get undigested articles with AI summaries (from the fetch interval window)
        interval_hours = config.app.fetch_interval_minutes / 60.0
        articles = await article_repo.get_undigested_articles(
            hours=int(interval_hours) + 1,  # Add 1h buffer
            top_n=config.app.top_n_articles * 5,  # Fetch more for better grouping
        )

        if not articles:
            logger.info("No undigested articles to aggregate")
            return

        # Convert to dict format for the aggregation engine
        article_dicts = []
        for a in articles:
            # Fetch the source link to get the name
            source_name = "Unknown"
            if a.source:
                try:
                    source = await a.source.fetch()
                    source_name = source.name if source else "Unknown"
                except Exception:
                    source_name = "Unknown"
            article_dicts.append(
                {
                    "id": str(a.id),
                    "title": a.title,
                    "url": a.url,
                    "content": a.content,
                    "ai_summary": a.ai_summary,
                    "ai_categories": a.ai_categories,
                    "relevance_score": a.relevance_score,
                    "source_name": source_name,
                    "author": a.author,
                    "published_at": a.published_at,
                    "image_url": a.image_url,
                }
            )

        # Group by interests
        grouped = self.aggregator.match_articles_to_interests(article_dicts)

        if not grouped:
            logger.info("No articles matched any user interests")
            return

        # Build digest data
        digest_data_list = self.aggregator.build_digest_data(
            grouped, top_n=config.app.top_n_articles
        )

        # Generate digest summaries and send notifications
        all_article_ids = set()
        for digest_data in digest_data_list:
            # Generate AI summary for the digest
            if self.summarizer.client:
                digest_summary = await self.summarizer.generate_digest_summary(
                    articles=digest_data["articles"],
                    category=digest_data["category"],
                )
                digest_data["summary"] = digest_summary

            # Create digest in database
            digest = await digest_repo.create_digest(
                title=digest_data["title"],
                summary=digest_data["summary"],
                category=digest_data["category"],
                article_ids=digest_data["article_ids"],
            )

            # Send via each configured notifier
            for notifier in self.notifiers:
                success = await notifier.send_digest(digest_data)
                if success:
                    channel = type(notifier).__name__.replace("Notifier", "").lower()
                    await digest_repo.mark_sent(str(digest.id), channel)

            all_article_ids.update(digest_data["article_ids"])

        # Mark articles as digested
        if all_article_ids:
            await article_repo.mark_as_digested(list(all_article_ids))

        logger.info(
            "Created %d digests with %d articles and sent via %d channels",
            len(digest_data_list),
            len(all_article_ids),
            len(self.notifiers),
        )
