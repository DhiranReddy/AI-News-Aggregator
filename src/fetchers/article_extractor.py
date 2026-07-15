"""Full article content extraction using trafilatura for better summaries."""

import logging
from typing import Optional

import httpx
import trafilatura

from src.retry import async_retry

logger = logging.getLogger(__name__)


class ArticleExtractor:
    """Extract full article content from a URL using trafilatura."""

    def __init__(self, timeout: float = 15.0):
        self.timeout = timeout

    @async_retry(max_attempts=2, min_wait=1.0, max_wait=10.0)
    async def extract(self, url: str) -> Optional[str]:
        """
        Download and extract the main article content from a URL.

        Returns:
            Extracted text content, or None if extraction fails.
        """
        try:
            async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True) as client:
                response = await client.get(
                    url,
                    headers={
                        "User-Agent": (
                            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                            "AppleWebKit/537.36 (KHTML, like Gecko) "
                            "Chrome/120.0.0.0 Safari/537.36"
                        )
                    },
                )
                response.raise_for_status()
                html = response.text
        except httpx.TimeoutException:
            logger.debug("Timeout downloading %s for extraction", url)
            return None
        except httpx.HTTPStatusError as e:
            logger.debug("HTTP error downloading %s for extraction: %s", url, e)
            return None
        except Exception as e:
            logger.debug("Failed to download %s for extraction: %s", url, e)
            return None

        try:
            # Run trafilatura in a thread since it's CPU-bound
            import asyncio

            text = await asyncio.to_thread(
                trafilatura.extract,
                html,
                include_comments=False,
                include_tables=False,
                include_images=False,
                include_links=False,
                output_format="txt",
                favor_precision=True,
            )
            if text and len(text.strip()) > 50:
                return text.strip()
            return None
        except Exception as e:
            logger.debug("Trafilatura extraction failed for %s: %s", url, e)
            return None

    async def extract_with_metadata(self, url: str) -> dict:
        """
        Extract article content and metadata from a URL.

        Returns:
            dict with keys: content, title, author, date, description
        """
        result = {"content": None, "title": None, "author": None, "date": None, "description": None}

        try:
            async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True) as client:
                response = await client.get(
                    url,
                    headers={
                        "User-Agent": (
                            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                            "AppleWebKit/537.36 (KHTML, like Gecko) "
                            "Chrome/120.0.0.0 Safari/537.36"
                        )
                    },
                )
                response.raise_for_status()
                html = response.text
        except Exception as e:
            logger.debug("Failed to download %s for extraction: %s", url, e)
            return result

        try:
            import asyncio

            extracted = await asyncio.to_thread(
                trafilatura.extract,
                html,
                include_comments=False,
                include_tables=False,
                include_images=False,
                include_links=False,
                output_format="txt",
                favor_precision=True,
                with_metadata=True,
            )
            if extracted:
                result["content"] = (
                    extracted.text.strip()
                    if hasattr(extracted, "text") and extracted.text
                    else None
                )
                if hasattr(extracted, "metadata") and extracted.metadata:
                    meta = extracted.metadata
                    result["title"] = getattr(meta, "title", None)
                    result["author"] = getattr(meta, "author", None)
                    result["date"] = getattr(meta, "date", None)
                    result["description"] = getattr(meta, "description", None)
                if (
                    not result["content"]
                    and isinstance(extracted, str)
                    and len(extracted.strip()) > 50
                ):
                    result["content"] = extracted.strip()
            return result
        except Exception as e:
            logger.debug("Trafilatura extraction with metadata failed for %s: %s", url, e)
            return result
