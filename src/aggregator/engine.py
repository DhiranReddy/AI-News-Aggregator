"""Aggregation engine that groups articles by user interests and creates digests."""

import logging
import re
from collections import defaultdict
from datetime import datetime, timezone

from src.config import config
from src.sources_loader import get_user_interests

logger = logging.getLogger(__name__)


class AggregationEngine:
    """Groups articles by user-defined interest categories based on keywords and AI categories."""

    # Topic cluster similarity threshold – articles sharing this fraction of
    # words in their titles are considered to be about the same topic.
    TOPIC_SIMILARITY_THRESHOLD = 0.35

    # Small, transparent vocabulary bridge for common AI-news terminology.
    # It supplements (but never replaces) a user's exact interest keywords.
    RELATED_TERMS = {
        "ai": ("artificial intelligence", "machine intelligence"),
        "artificial intelligence": ("ai", "machine intelligence"),
        "machine learning": ("ml", "deep learning", "neural network"),
        "large language model": ("llm", "language model", "foundation model"),
        "llm": ("large language model", "language model", "foundation model"),
        "ai agent": ("agentic ai", "autonomous agent", "ai assistant"),
        "ai agents": ("agentic ai", "autonomous agents", "ai assistant"),
        "robotics": ("robot", "humanoid", "autonomous vehicle"),
    }

    def __init__(self):
        self.interests = get_user_interests()
        self.alert_keywords: list[str] = []
        self.personalization_enabled = True
        self.digest_mode = "balanced"
        self.min_relevance_score = config.app.min_relevance_score

    def stories_per_topic(self) -> int:
        """Stories each topic gets, from the brief mode picked on the Dashboard."""
        default = config.app.top_n_articles
        return {"high-signal": 3, "deep-dive": default * 2}.get(self.digest_mode, default)

    def _effective_keywords(self, interest_keywords: list[str]) -> list[str]:
        """Combine an interest's keywords with the user's alert/watchlist terms."""
        if not self.personalization_enabled or not self.alert_keywords:
            return interest_keywords
        combined = [*interest_keywords, *self.alert_keywords]
        return list(
            dict.fromkeys(
                keyword.strip().lower() for keyword in combined if keyword and keyword.strip()
            )
        )

    async def load_interests(self, user_id: str | None = None) -> list[dict]:
        """Load interests from the database, falling back to YAML config.

        DB-backed interests (managed via the API/UI) take precedence when present;
        otherwise the static YAML ``user_interests`` are used so behavior is unchanged
        when no DB interests exist yet. ``user_id=None`` means the global target:
        only interests without an owner, never other users' topics.
        """
        self.alert_keywords = []
        self.personalization_enabled = True
        self.digest_mode = "balanced"

        if user_id is not None:
            try:
                from src.db.models import UserPreference

                prefs = await UserPreference.find_one({"user_id": str(user_id)})
                if prefs is not None:
                    self.personalization_enabled = bool(prefs.personalization_enabled)
                    self.digest_mode = prefs.digest_mode or "balanced"
                    self.alert_keywords = [
                        keyword.strip()
                        for keyword in (prefs.alert_keywords or [])
                        if keyword and keyword.strip()
                    ]
            except Exception as e:  # noqa: BLE001
                logger.warning("Could not load user personalization settings: %s", e)

        try:
            from src.db.models import Interest

            # {"user_id": None} matches unowned interests (null or missing field).
            query = {"enabled": True, "user_id": user_id}
            db_interests = await Interest.find(query).to_list()
            if db_interests:
                self.interests = [
                    {
                        "name": i.name,
                        "keywords": i.keywords,
                        "enabled": i.enabled,
                    }
                    for i in db_interests
                ]
                return self.interests
        except Exception as e:  # noqa: BLE001
            logger.warning("Falling back to YAML interests: %s", e)

        self.interests = get_user_interests()
        return self.interests

    # ── public API ────────────────────────────────────────────────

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
            source_categories = [c.lower() for c in (article.get("source_categories") or [])]

            best_match: tuple[str, float] | None = None
            for interest in self.interests:
                name = interest["name"]
                keywords = self._effective_keywords(
                    [kw.lower() for kw in interest.get("keywords", [])]
                )
                score = self._calculate_interest_score(
                    title_lower,
                    summary_lower,
                    content_lower,
                    ai_categories,
                    source_categories,
                    keywords,
                )

                if score > 0 and (best_match is None or score > best_match[1]):
                    best_match = (name, score)

            if best_match:
                name, score = best_match
                final_score = self._calculate_rank_score(article, score)
                article_with_score = {
                    **article,
                    "interest_score": score,
                    "rank_score": final_score,
                }
                grouped[name].append(article_with_score)

        # Sort each group by rank_score descending, then suppress duplicate topics
        for interest_name in grouped:
            grouped[interest_name].sort(
                key=lambda a: a.get("rank_score", 0),
                reverse=True,
            )
            # Suppress near-duplicate articles so the digest stays diverse
            grouped[interest_name] = self._suppress_duplicate_topics(grouped[interest_name])

        # A single article only ever lands in one interest group (its best
        # match), but two *different* articles from different outlets
        # covering the same story can each score best into a *different*
        # interest if they're worded differently. The per-group suppression
        # above can't catch that, so run one more pass across all groups:
        # once a story's been kept for one interest, drop near-duplicates of
        # it from every interest processed after.
        seen_articles: list[dict] = []
        for interest_name in grouped:
            kept: list[dict] = []
            for article in grouped[interest_name]:
                title = (article.get("title") or "").lower()
                if any(
                    self._title_similarity(title, (seen.get("title") or "").lower())
                    >= self.TOPIC_SIMILARITY_THRESHOLD
                    for seen in seen_articles
                ):
                    continue
                kept.append(article)
                seen_articles.append(article)
            grouped[interest_name] = kept

        return dict(grouped)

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
                            "is_fallback": a.get("is_fallback", False),
                            "rank_score": a.get("rank_score", 0),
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

    # ── scoring internals ─────────────────────────────────────────

    def _calculate_interest_score(
        self,
        title: str,
        summary: str,
        content: str,
        ai_categories: list[str],
        source_categories: list[str],
        keywords: list[str],
    ) -> float:
        """
        Calculate how well an article matches an interest category.
        Returns a score between 0.0 and 1.0.
        """
        score = 0.0
        text = f"{title} {summary} {content[:1000]}"

        for keyword in keywords:
            title_match = self._keyword_match_strength(keyword, title)
            summary_match = self._keyword_match_strength(keyword, summary)
            content_match = self._keyword_match_strength(keyword, text)
            if content_match:
                # Keywords in title are weighted more heavily
                if title_match:
                    score += 0.4 * title_match
                elif summary_match:
                    score += 0.3 * summary_match
                else:
                    score += 0.15 * content_match

        # Boost score if AI categories match interest keywords
        for category in ai_categories:
            if any(self._keyword_match_strength(keyword, category) for keyword in keywords):
                score += 0.2

        for category in source_categories:
            if any(self._keyword_match_strength(keyword, category) for keyword in keywords):
                score += 0.15

        return min(score, 1.0)

    @classmethod
    def _keyword_match_strength(cls, keyword: str, text: str) -> float:
        """Return an explainable exact/related-term match score (0.0–1.0).

        Exact phrases score 1.0. Related phrases and singular/plural phrase
        variants score 0.75, which makes the feed more forgiving without
        allowing a loose keyword match to dominate ranking.
        """
        normalized_keyword = " ".join(re.findall(r"[a-z0-9]+", keyword.lower()))
        normalized_text = " ".join(re.findall(r"[a-z0-9]+", text.lower()))
        if not normalized_keyword or not normalized_text:
            return 0.0
        if re.search(rf"\b{re.escape(normalized_keyword)}\b", normalized_text):
            return 1.0

        keyword_tokens = [cls._stem(token) for token in normalized_keyword.split()]
        text_tokens = {cls._stem(token) for token in normalized_text.split()}
        if len(keyword_tokens) > 1 and all(token in text_tokens for token in keyword_tokens):
            return 0.75

        for related in cls.RELATED_TERMS.get(normalized_keyword, ()):
            normalized_related = " ".join(re.findall(r"[a-z0-9]+", related.lower()))
            if re.search(rf"\b{re.escape(normalized_related)}\b", normalized_text):
                return 0.75
        return 0.0

    @staticmethod
    def _stem(token: str) -> str:
        """Apply a deliberately small plural normalisation for phrase matching."""
        if token.endswith("ies") and len(token) > 4:
            return token[:-3] + "y"
        if token.endswith("s") and not token.endswith("ss") and len(token) > 3:
            return token[:-1]
        return token

    def _calculate_rank_score(self, article: dict, interest_score: float) -> float:
        """
        Combine match quality, model relevance, recency, source trust,
        and content length (bonus for substantive articles).
        """
        relevance = article.get("relevance_score", 0) or 0
        feedback = article.get("feedback_score", 0) or 0
        trust_weight = article.get("source_trust_weight", 1.0) or 1.0
        recency_boost = self._recency_boost(article.get("published_at"))
        length_bonus = self._length_bonus(article.get("content"))

        base_score = (
            (interest_score * 0.40)
            + (relevance * 0.25)
            + (recency_boost * 0.20)
            + (length_bonus * 0.15)
        )
        # Development feedback provides a small bounded nudge, not a replacement
        # for relevance and source-quality signals.
        feedback_nudge = max(-0.08, min(0.08, float(feedback) * 0.01))
        return (base_score + feedback_nudge) * float(trust_weight)

    @staticmethod
    def _length_bonus(content: str | None) -> float:
        """
        Return a small bonus (0.0 – 0.2) for articles that have
        substantive content (better summary material).
        """
        if not content:
            return 0.0
        length = len(content.strip())
        if length > 2000:
            return 0.20
        if length > 1000:
            return 0.15
        if length > 500:
            return 0.10
        if length > 200:
            return 0.05
        return 0.0

    def _recency_boost(self, published_at) -> float:
        if not published_at:
            return 0.0
        if isinstance(published_at, str):
            try:
                published_at = datetime.fromisoformat(published_at)
            except ValueError:
                return 0.0
        if published_at.tzinfo is None:
            published_at = published_at.replace(tzinfo=timezone.utc)

        age_hours = max(
            0.0,
            (datetime.now(timezone.utc) - published_at.astimezone(timezone.utc)).total_seconds()
            / 3600,
        )
        window_hours = max(1.0, config.app.fetch_interval_minutes / 60.0)
        return max(0.0, 1.0 - (age_hours / window_hours))

    # ── duplicate-topic suppression ───────────────────────────────

    @classmethod
    def _suppress_duplicate_topics(cls, articles: list[dict]) -> list[dict]:
        """
        Remove near-duplicate articles from a sorted list by comparing
        title word overlap.  Keeps the higher-ranked article.
        """
        if not articles:
            return []

        kept: list[dict] = [articles[0]]
        for article in articles[1:]:
            title_a = (article.get("title") or "").lower()
            is_dup = False
            for kept_article in kept:
                title_b = (kept_article.get("title") or "").lower()
                if cls._title_similarity(title_a, title_b) >= cls.TOPIC_SIMILARITY_THRESHOLD:
                    is_dup = True
                    break
            if not is_dup:
                kept.append(article)
        return kept

    @staticmethod
    def _title_similarity(title_a: str, title_b: str) -> float:
        """
        Jaccard-like similarity based on word overlap.
        Handles short titles sensibly.
        """
        words_a = {w for w in title_a.split() if len(w) > 2}
        words_b = {w for w in title_b.split() if len(w) > 2}
        if not words_a or not words_b:
            return 0.0
        intersection = words_a & words_b
        # use the smaller set as denominator so short titles can still match
        denominator = min(len(words_a), len(words_b))
        return len(intersection) / denominator if denominator else 0.0
