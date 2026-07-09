"""Aggregation engine that groups articles by user interests and creates digests."""

import logging
from collections import defaultdict

from src.config import config
from src.sources_loader import get_user_interests

logger = logging.getLogger(__name__)


class AggregationEngine:
    """Groups articles by user-defined interest categories based on keywords and AI categories."""

    def __init__(self):
        self.interests = get_user_interests()
        self.min_relevance_score = config.app.min_relevance_score

    def match_articles_to_interests(self, articles: list[dict]) -> dict[str, list[dict]]:
        """
        Match articles to user interest categories.

        Args:
            articles: List of article dicts with keys: title, ai_summary, ai_categories,
                     relevance_score, source_name, url, etc.

        Returns:
            dict mapping interest names to lists of matched articles (sorted by relevance)
        """
        grouped: dict[str, list[dict]] = defaultdict(list)

        for article in articles:
            # Skip articles below minimum relevance score
            relevance = article.get("relevance_score", 0) or 0
            if relevance < self.min_relevance_score:
                continue

            title_lower = (article.get("title") or "").lower()
            summary_lower = (article.get("ai_summary") or "").lower()
            content_lower = (article.get("content") or "").lower()
            ai_categories = [c.lower() for c in (article.get("ai_categories") or [])]

            for interest in self.interests:
                name = interest["name"]
                keywords = [kw.lower() for kw in interest.get("keywords", [])]
                score = self._calculate_interest_score(
                    title_lower, summary_lower, content_lower, ai_categories, keywords
                )

                if score > 0:
                    article_with_score = {**article, "interest_score": score}
                    grouped[name].append(article_with_score)

        # Sort each group by relevance score
        for interest_name in grouped:
            grouped[interest_name].sort(
                key=lambda a: (a.get("interest_score", 0), a.get("relevance_score", 0)),
                reverse=True,
            )

        return dict(grouped)

    def _calculate_interest_score(
        self,
        title: str,
        summary: str,
        content: str,
        ai_categories: list[str],
        keywords: list[str],
    ) -> float:
        """
        Calculate how well an article matches an interest category.
        Returns a score between 0.0 and 1.0.
        """
        score = 0.0
        text = f"{title} {summary} {content[:1000]}"

        for keyword in keywords:
            if keyword in text:
                # Keywords in title are weighted more heavily
                if keyword in title:
                    score += 0.4
                elif keyword in summary:
                    score += 0.3
                else:
                    score += 0.15

        # Boost score if AI categories match interest keywords
        for category in ai_categories:
            if any(keyword in category for keyword in keywords):
                score += 0.2

        return min(score, 1.0)

    def build_digest_data(
        self, grouped_articles: dict[str, list[dict]], top_n: int = 10
    ) -> list[dict]:
        """
        Build digest-ready data from grouped articles.

        Returns:
            List of digest dicts with keys: category, title, summary, articles
        """
        digests = []
        for interest_name, articles in grouped_articles.items():
            if not articles:
                continue

            top_articles = articles[:top_n]
            digests.append(
                {
                    "category": interest_name,
                    "title": f"{interest_name} News Digest",
                    "summary": "",  # Will be filled by LLM summarizer
                    "articles": [
                        {
                            "id": a.get("id"),
                            "title": a.get("title", ""),
                            "url": a.get("url", ""),
                            "ai_summary": a.get("ai_summary", ""),
                            "relevance_score": a.get("relevance_score", 0),
                            "source_name": a.get("source_name", ""),
                            "author": a.get("author", ""),
                            "published_at": str(a.get("published_at", "")),
                            "image_url": a.get("image_url", ""),
                        }
                        for a in top_articles
                    ],
                    "article_ids": [a.get("id") for a in top_articles if a.get("id")],
                }
            )

        return digests
