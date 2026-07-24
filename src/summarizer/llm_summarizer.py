"""AI-powered summarization and categorization using an OpenAI-compatible API.

Used for the OpenAI backend directly, and reused (via constructor overrides)
for any other backend that speaks the OpenAI chat-completions protocol —
currently Groq. See src/summarizer/factory.py for backend wiring.
"""

import json
import logging
from typing import Optional

import openai
from openai import AsyncOpenAI

from src.config import config
from src.retry import async_retry
from src.summarizer import CATEGORIES_PROMPT_LIST, MIN_MATERIAL_LENGTH, build_fallback_result

logger = logging.getLogger(__name__)

# OpenAI's SDK raises its own exception hierarchy instead of raw httpx
# exceptions, so the default `async_retry` exception tuple never matches it.
# These are transient (rate limit, connection drop, 5xx) and safe to retry;
# sibling classes like AuthenticationError/BadRequestError are deliberately
# excluded so a bad key or bad request fails fast instead of retrying.
OPENAI_RETRYABLE_EXCEPTIONS = (
    openai.APIConnectionError,
    openai.APITimeoutError,
    openai.RateLimitError,
    openai.InternalServerError,
)


class LLMSummarizer:
    """Summarize and categorize articles using an LLM."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        base_url: Optional[str] = None,
    ):
        """Defaults to the OpenAI backend's config; pass overrides to point
        this same client at any other OpenAI-compatible API (e.g. Groq)."""
        resolved_key = api_key if api_key is not None else config.llm.api_key
        self.model = model if model is not None else config.llm.model
        self.client = AsyncOpenAI(api_key=resolved_key, base_url=base_url) if resolved_key else None

    async def summarize(
        self,
        title: str,
        content: Optional[str],
        summary: Optional[str] = None,
    ) -> dict:
        """
        Generate AI summary, categories, and relevance score for an article.

        Returns:
            dict with keys: ai_summary, ai_categories, relevance_score
        """
        if not self.client:
            logger.warning("No LLM API key configured; skipping AI summarization")
            return build_fallback_result(title, content, summary)

        if len(content or "") + len(summary or "") < MIN_MATERIAL_LENGTH:
            logger.debug("Not enough material to summarize '%s'; using fallback", title)
            return build_fallback_result(title, content, summary)

        # Build the text to analyze
        text_to_analyze = f"Title: {title}\n"
        if summary:
            text_to_analyze += f"Summary: {summary}\n"
        if content:
            # Truncate content to avoid token limits
            text_to_analyze += f"Content: {content[:3000]}\n"

        prompt = (
            "Analyze the following news article and provide:\n"
            "1. A factual summary that makes the article worth opening, using ONLY facts "
            "explicitly present in the article text below. Write as many lines as the "
            "material supports, up to 6 short, concrete lines — do not pad, speculate, "
            "hype, or invent details, numbers, quotes, or dates that are not stated in the "
            "text. If the provided text is too thin to summarize meaningfully, say so in "
            "one short line instead of fabricating content.\n"
            f"2. Relevant categories from this list: {CATEGORIES_PROMPT_LIST}\n"
            "3. A relevance score from 0.0 to 1.0 "
            "(how important/newsworthy is this?)\n\n"
            f"Article:\n{text_to_analyze}\n\n"
            "Respond ONLY with a JSON object in this exact format:\n"
            '{"summary": "line 1\\nline 2\\nline 3\\nline 4\\nline 5", '
            '"categories": ["category1", "category2"], '
            '"relevance_score": 0.0}'
        )

        try:
            result_text = await self._call_llm(prompt)
            result = json.loads(result_text)
            return {
                "ai_summary": result.get("summary", summary or title),
                "ai_categories": result.get("categories", []),
                "relevance_score": float(result.get("relevance_score", 0.5)),
                "is_fallback": False,
            }

        except Exception as e:
            logger.error("LLM summarization failed for '%s': %s", title, e)
            return build_fallback_result(title, content, summary)

    @async_retry(
        max_attempts=3,
        min_wait=2.0,
        max_wait=15.0,
        retryable_exceptions=OPENAI_RETRYABLE_EXCEPTIONS,
    )
    async def _call_llm(self, prompt: str, max_tokens: int = 500) -> str:
        """Make an LLM API call with retry logic.

        Only called from summarize(), which already checked self.client.
        """
        assert self.client is not None
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a news analysis AI. "
                        "Analyze articles and return structured JSON. "
                        "Summaries must be factual and based only on the provided article text."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.3,
            max_tokens=max_tokens,
            response_format={"type": "json_object"},
        )
        result_text = response.choices[0].message.content
        if not result_text:
            raise ValueError("Empty response from LLM")
        return result_text

    @async_retry(
        max_attempts=3,
        min_wait=2.0,
        max_wait=15.0,
        retryable_exceptions=OPENAI_RETRYABLE_EXCEPTIONS,
    )
    async def _call_llm_text(self, prompt: str, max_tokens: int = 300) -> str:
        """Make an LLM API call returning plain text.

        Only called from generate_digest_summary(), which already checked self.client.
        """
        assert self.client is not None
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "system",
                    "content": "You summarize news trends concisely.",
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.3,
            max_tokens=max_tokens,
        )
        return response.choices[0].message.content or ""

    async def generate_digest_summary(self, articles: list[dict], category: str) -> str:
        """
        Generate an overall summary for a digest of articles in a category.

        Args:
            articles: List of dicts with 'title', 'summary', 'source_name' keys
            category: The interest category name
        Returns:
            A paragraph summarizing the key themes
        """
        if not self.client:
            return f"Top {len(articles)} articles in {category}."

        articles_text = "\n".join(
            f"- {a['title']} (Source: {a.get('source_name', 'Unknown')})" for a in articles[:10]
        )

        prompt = (
            f"Summarize the key themes and trends from these news "
            f'articles in the category "{category}":\n\n'
            f"{articles_text}\n\n"
            "Provide a brief factual overview of what is happening in this area right now. "
            "Only use facts visible in the article titles and sources."
        )

        try:
            return await self._call_llm_text(prompt)
        except Exception as e:
            logger.error("Digest summary generation failed: %s", e)
            return f"Top {len(articles)} articles in {category}."
