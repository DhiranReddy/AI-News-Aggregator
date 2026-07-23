"""AI-powered summarization and categorization using NVIDIA NIM API."""

import json
import logging
from typing import Optional

import httpx

from src.config import config
from src.retry import async_retry
from src.summarizer import CATEGORIES_PROMPT_LIST, MIN_MATERIAL_LENGTH

logger = logging.getLogger(__name__)


class NVIDIASummarizer:
    """Summarize and categorize articles using NVIDIA NIM API (OpenAI-compatible)."""

    def __init__(self):
        self.api_key = config.nvidia.api_key
        self.model = config.nvidia.model
        self.base_url = config.nvidia.base_url
        self.timeout_seconds = config.nvidia.timeout_seconds
        # Flag to indicate if the API is available for digest summaries
        self._has_client = bool(self.api_key)

    @property
    def client(self):
        """Return self if API key is set (truthy check compatibility)."""
        return self if self._has_client else None

    @async_retry()
    async def _create_chat_completion(
        self,
        messages: list[dict[str, str]],
        max_tokens: int,
        temperature: float = 0.3,
    ) -> str:
        """Call NVIDIA's OpenAI-compatible chat completions endpoint.

        Lets `httpx.HTTPStatusError` propagate as-is (after logging the body
        for diagnostics) instead of wrapping it in a generic `RuntimeError` —
        wrapping would hide it from `@async_retry`'s exception matching, since
        `httpx.HTTPStatusError` is already in the default retryable set.
        """
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.model,
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                },
            )

            try:
                response.raise_for_status()
            except httpx.HTTPStatusError:
                body = response.text[:500].replace("\n", " ")
                logger.debug("NVIDIA API returned HTTP %s: %s", response.status_code, body)
                raise

            result_data = response.json()
            result_text = result_data["choices"][0]["message"]["content"]
            if not result_text:
                raise ValueError("Empty response from NVIDIA API")
            return result_text

    def _log_api_error(self, context: str, error: Exception) -> None:
        """Log NVIDIA failures with the useful exception type."""
        logger.error("%s failed via NVIDIA: %s: %s", context, type(error).__name__, error)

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
        if not self.api_key:
            logger.warning("No NVIDIA API key configured; skipping AI summarization")
            return {
                "ai_summary": summary or content or title,
                "ai_categories": [],
                "relevance_score": 0.5,
            }

        if len(content or "") + len(summary or "") < MIN_MATERIAL_LENGTH:
            logger.debug("Not enough material to summarize '%s'; using fallback", title)
            return {
                "ai_summary": summary or content or title,
                "ai_categories": [],
                "relevance_score": 0.5,
            }

        # Build the text to analyze
        text_to_analyze = f"Title: {title}\n"
        if summary:
            text_to_analyze += f"Summary: {summary}\n"
        if content:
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
            result_text = await self._create_chat_completion(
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
                max_tokens=500,
            )

            # Try to extract JSON from response (NVIDIA models may wrap in markdown)
            result_text = result_text.strip()
            if result_text.startswith("```"):
                # Remove markdown code blocks
                lines = result_text.split("\n")
                result_text = "\n".join(line for line in lines if not line.startswith("```"))

            result = json.loads(result_text)
            return {
                "ai_summary": result.get("summary", summary or title),
                "ai_categories": result.get("categories", []),
                "relevance_score": float(result.get("relevance_score", 0.5)),
            }

        except Exception as e:
            self._log_api_error(f"Summarization for '{title}'", e)
            return {
                "ai_summary": summary or content or title,
                "ai_categories": [],
                "relevance_score": 0.5,
            }

    async def generate_digest_summary(self, articles: list[dict], category: str) -> str:
        """
        Generate an overall summary for a digest of articles in a category.

        Args:
            articles: List of dicts with 'title', 'summary', 'source_name' keys
            category: The interest category name
        Returns:
            A paragraph summarizing the key themes
        """
        if not self.api_key:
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
            return await self._create_chat_completion(
                messages=[
                    {
                        "role": "system",
                        "content": "You summarize news trends concisely.",
                    },
                    {"role": "user", "content": prompt},
                ],
                max_tokens=300,
            )

        except Exception as e:
            self._log_api_error("Digest summary generation", e)
            return f"Top {len(articles)} articles in {category}."
