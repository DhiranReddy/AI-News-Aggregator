"""Factory for configured summarization backends."""

import logging
from typing import Protocol

from src.config import config
from src.summarizer.hf_summarizer import HFSummarizer
from src.summarizer.llm_summarizer import LLMSummarizer
from src.summarizer.nvidia_summarizer import NVIDIASummarizer

logger = logging.getLogger(__name__)


class Summarizer(Protocol):
    """Protocol shared by supported summarization backends."""

    @property
    def client(self): ...

    async def summarize(self, title: str, content: str | None, summary: str | None = None) -> dict:
        """Summarize and classify an article."""
        ...

    async def generate_digest_summary(self, articles: list[dict], category: str) -> str:
        """Generate a digest-level summary."""
        ...


def create_summarizer() -> Summarizer:
    """Create the configured summarizer backend."""
    backend = config.llm.backend
    if backend in {"huggingface", "hf"}:
        summarizer: Summarizer = HFSummarizer()
        model = config.llm.hf_model
    elif backend in {"openai", "llm"}:
        summarizer = LLMSummarizer()
        model = config.llm.model
    elif backend in {"nvidia", "nim"}:
        summarizer = NVIDIASummarizer()
        model = config.nvidia.model
    elif backend == "groq":
        if not config.groq.api_key:
            raise ValueError("GROQ_API_KEY is required when LLM_BACKEND=groq")
        if not config.groq.model:
            raise ValueError("GROQ_MODEL is required when LLM_BACKEND=groq")
        summarizer = LLMSummarizer(
            api_key=config.groq.api_key,
            model=config.groq.model,
            base_url=config.groq.base_url,
            # At the default effort gpt-oss spends the whole token budget
            # thinking and Groq returns empty JSON (json_validate_failed).
            reasoning_effort="low" if config.groq.model.startswith("openai/gpt-oss") else None,
        )
        model = config.groq.model
    else:
        supported = "huggingface, openai, nvidia, groq"
        raise ValueError(f"Unsupported LLM_BACKEND {backend!r}; expected one of: {supported}")

    logger.info("Using %s summarizer (model: %s)", backend, model)
    return summarizer
