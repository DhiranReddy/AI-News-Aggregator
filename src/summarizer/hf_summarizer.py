"""AI-powered summarization and categorization using HuggingFace models."""

import asyncio
import json
import logging
from typing import Optional

from huggingface_hub import InferenceClient

from src.config import config
from src.retry import RETRYABLE_EXCEPTIONS, async_retry
from src.summarizer import CATEGORIES_PROMPT_LIST, MIN_MATERIAL_LENGTH, build_fallback_result

logger = logging.getLogger(__name__)


def _is_transient_hf_error(exc: BaseException) -> bool:
    """Retry network failures and 5xx/429 responses; skip permanent 4xx errors.

    `HfHubHTTPError` (and its subclasses, e.g. `BadRequestError`) is used for
    every HTTP failure regardless of status code, so exception *type* alone
    can't tell a misconfigured model (400) or exhausted quota (402) — which
    won't succeed no matter how many times we retry — apart from a genuinely
    transient 429/5xx.
    """
    response = getattr(exc, "response", None)
    status = getattr(response, "status_code", None)
    if status is not None:
        return status >= 500 or status == 429
    return isinstance(exc, RETRYABLE_EXCEPTIONS)


class HFSummarizer:
    """Summarize and categorize articles using a HuggingFace model via Inference API."""

    def __init__(self):
        token = config.llm.hf_token
        self.model = config.llm.hf_model

        if token:
            self.client = InferenceClient(
                model=self.model,
                token=token,
            )
        else:
            self.client = None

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
            logger.warning("No HuggingFace token configured; skipping AI summarization")
            return build_fallback_result(title, content, summary)

        if len(content or "") + len(summary or "") < MIN_MATERIAL_LENGTH:
            logger.debug("Not enough material to summarize '%s'; using fallback", title)
            return build_fallback_result(title, content, summary)

        # Build the text to analyze
        text_to_analyze = f"Title: {title}\n"
        if summary:
            text_to_analyze += f"Summary: {summary}\n"
        if content:
            text_to_analyze += f"Content: {content[:2000]}\n"

        prompt = (
            "<s>[INST] Analyze the following news article and provide:\n"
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
            '"relevance_score": 0.0}[/INST]'
        )

        try:
            response = await self._call_hf(prompt, max_tokens=500)

            result_text = response.choices[0].message.content
            if not result_text:
                raise ValueError("Empty response from HuggingFace model")

            # Try to extract JSON from the response (may have extra text)
            result_text = result_text.strip()
            # Find JSON boundaries if wrapped in markdown or extra text
            if "{" in result_text:
                json_start = result_text.index("{")
                json_end = result_text.rindex("}") + 1
                result_text = result_text[json_start:json_end]

            result = json.loads(result_text)
            return {
                "ai_summary": result.get("summary", summary or title),
                "ai_categories": result.get("categories", []),
                "relevance_score": float(result.get("relevance_score", 0.5)),
                "is_fallback": False,
            }

        except Exception as e:
            logger.error("HF summarization failed for '%s': %s", title, e)
            return build_fallback_result(title, content, summary)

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
            "<s>[INST] "
            f"Summarize the key themes and trends from these news "
            f'articles in the category "{category}":\n\n'
            f"{articles_text}\n\n"
            "Provide a brief factual overview of what is happening in this area right now. "
            "Only use facts visible in the article titles and sources.[/INST]"
        )

        try:
            response = await self._call_hf(prompt, max_tokens=300)
            return response.choices[0].message.content or ""

        except Exception as e:
            logger.error("HF digest summary generation failed: %s", e)
            return f"Top {len(articles)} articles in {category}."

    @async_retry(should_retry=_is_transient_hf_error)
    async def _call_hf(self, prompt: str, max_tokens: int):
        """Call the HuggingFace Inference API, retrying only transient failures.

        The client is synchronous, so this runs off the event loop.
        """
        return await asyncio.to_thread(
            self.client.chat_completion,
            messages=[{"role": "user", "content": prompt}],
            model=self.model,
            max_tokens=max_tokens,
            temperature=0.3,
        )
