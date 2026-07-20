"""AI quality evaluation for news digests.

Provides tools for:
- Sampling articles and checking expected topics
- Validating digest grouping quality
- Detecting duplicate or near-duplicate articles
- Measuring coverage of user interests
"""

import logging
from collections import Counter
from typing import Any, Optional

from src.db.models import Article, Interest
from src.db.repository import ArticleRepository, DigestRepository

logger = logging.getLogger(__name__)


class QualityEvaluator:
    """Evaluates the quality of AI-generated digests and article processing."""

    MIN_RELEVANCE_THRESHOLD = 0.3
    MAX_DUPLICATE_TITLE_OVERLAP = 0.35  # Above this = likely duplicate

    async def sample_articles(self, limit: int = 20, category: Optional[str] = None) -> list[dict]:
        """Sample recent articles with their AI metadata for evaluation."""
        repo = ArticleRepository()
        articles = await repo.get_undigested_articles(top_n=limit)
        results: list[dict[str, Any]] = []
        for a in articles:
            if category and category not in (a.ai_categories or []):
                continue
            results.append(
                {
                    "id": str(a.id),
                    "title": a.title,
                    "url": a.url,
                    "published_at": str(a.published_at) if a.published_at else None,
                    "ai_summary": a.ai_summary,
                    "ai_categories": a.ai_categories,
                    "relevance_score": a.relevance_score,
                    "has_content": bool(a.content and len(a.content.strip()) > 100),
                }
            )
        return results

    async def check_expected_topics(
        self, expected_keywords: list[str], sample_size: int = 50
    ) -> dict:
        """Check how many recent articles match expected interest keywords."""
        repo = ArticleRepository()
        articles = await repo.get_undigested_articles(top_n=sample_size)
        matched = 0
        unmatched_titles: list[str] = []
        for a in articles:
            text = f"{a.title} {a.ai_summary or ''} {', '.join(a.ai_categories or [])}".lower()
            if any(kw.lower() in text for kw in expected_keywords):
                matched += 1
            else:
                unmatched_titles.append(a.title[:80])

        return {
            "total_articles": len(articles),
            "matched_expected_topics": matched,
            "coverage_ratio": round(matched / max(len(articles), 1), 3),
            "unmatched_samples": unmatched_titles[:10],
        }

    async def check_digest_grouping_quality(self, max_digests: int = 20) -> dict:
        """Evaluate digest grouping: are articles in the same digest topically coherent?"""
        repo = DigestRepository()
        digests = await repo.get_recent_digests(limit=max_digests)
        results = []
        for d in digests:
            articles = await d.get_articles()
            categories_per_article = [set(a.ai_categories or []) for a in articles]
            # Compute category overlap between articles in the same digest
            all_categories: Counter[str] = Counter()
            for cats in categories_per_article:
                for c in cats:
                    all_categories[c] += 1

            dominant_category = all_categories.most_common(1)[0][0] if all_categories else None
            dominant_share = (
                round(all_categories.most_common(1)[0][1] / max(len(articles), 1), 2)
                if all_categories
                else 0
            )

            results.append(
                {
                    "digest_id": str(d.id),
                    "title": d.title,
                    "category": d.category,
                    "article_count": len(articles),
                    "dominant_ai_category": dominant_category,
                    "dominant_category_share": dominant_share,
                    "categories_found": dict(all_categories.most_common(5)),
                }
            )

        coherence_total = 0.0
        for result in results:
            share = result.get("dominant_category_share", 0.0)
            if isinstance(share, (int, float)):
                coherence_total += float(share)
        avg_coherence = round(coherence_total / len(results), 3) if results else 0.0

        return {
            "digests_evaluated": len(results),
            "average_coherence": avg_coherence,
            "digests": results,
        }

    async def find_near_duplicates(self, limit: int = 100) -> list[dict]:
        """Find near-duplicate articles in the ingested pool."""
        articles = await Article.find({"ai_summary": {"$ne": None}}).to_list()

        from src.aggregator.engine import AggregationEngine

        duplicates: list[dict] = []
        titles_seen: list[str] = []

        for a in articles:
            title = (a.title or "").lower()
            for seen_title in titles_seen:
                similarity = AggregationEngine._title_similarity(title, seen_title)
                if similarity >= self.MAX_DUPLICATE_TITLE_OVERLAP:
                    duplicates.append(
                        {
                            "article_a": a.title[:100],
                            "article_b": seen_title[:100],
                            "similarity": round(similarity, 2),
                            "url_a": a.url,
                        }
                    )
            titles_seen.append(title)

        return duplicates[:50]

    async def user_interest_coverage(self, user_id: Optional[str] = None) -> dict:
        """Measure how many recent articles match each user interest."""
        interests = await Interest.find({"enabled": True}).to_list()
        if user_id:
            interests = [i for i in interests if i.user_id == user_id]

        repo = ArticleRepository()
        articles = await repo.get_undigested_articles(top_n=100)
        from src.aggregator.engine import AggregationEngine

        engine = AggregationEngine()
        await engine.load_interests(user_id)

        interest_counts: dict[str, int] = {}
        for interest in interests:
            count = 0
            for a in articles:
                text = f"{a.title} {a.ai_summary or ''} {', '.join(a.ai_categories or [])}".lower()
                keywords = [kw.lower() for kw in (interest.keywords or [])]
                if any(kw in text for kw in keywords):
                    count += 1
            interest_counts[interest.name] = count

        return {
            "total_articles_sampled": len(articles),
            "interest_count": len(interest_counts),
            "articles_per_interest": interest_counts,
            "total_matches": sum(interest_counts.values()),
        }

    async def full_report(self) -> dict:
        """Generate a comprehensive quality report."""
        logger.info("Generating quality evaluation report...")
        results: dict[str, Any] = {}

        # Interest coverage
        results["interest_coverage"] = await self.user_interest_coverage()

        # Digest grouping quality
        results["digest_quality"] = await self.check_digest_grouping_quality()

        # Near duplicates
        results["near_duplicates"] = await self.find_near_duplicates()

        # Sample articles
        results["sample_articles"] = await self.sample_articles(limit=10)

        # Summary stats
        results["summary"] = {
            "total_interests": results["interest_coverage"]["interest_count"],
            "total_article_matches": results["interest_coverage"]["total_matches"],
            "digest_coherence": results["digest_quality"]["average_coherence"],
            "duplicate_count": len(results["near_duplicates"]),
            "sampled_articles": len(results["sample_articles"]),
        }

        logger.info(
            "Quality report: %d interests, %.2f coherence, %d duplicates",
            results["summary"]["total_interests"],
            results["summary"]["digest_coherence"],
            results["summary"]["duplicate_count"],
        )

        return results
