"""Mock tests for summarizer backends (no external API calls)."""

import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.summarizer.llm_summarizer import LLMSummarizer


@pytest.fixture
def mock_openai_client():
    """Create a mock OpenAI client that returns structured JSON."""
    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_choice = MagicMock()
    mock_message = MagicMock()

    mock_message.content = json.dumps(
        {
            "summary": "Line 1\nLine 2\nLine 3\nLine 4\nLine 5",
            "categories": ["ai", "tech"],
            "relevance_score": 0.85,
        }
    )
    mock_choice.message = mock_message
    mock_response.choices = [mock_choice]
    mock_client.chat.completions.create = AsyncMock(return_value=mock_response)
    return mock_client


@pytest.fixture
def mock_openai_client_empty():
    """Create a mock OpenAI client that returns empty content."""
    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_choice = MagicMock()
    mock_message = MagicMock()

    mock_message.content = None
    mock_choice.message = mock_message
    mock_response.choices = [mock_choice]
    mock_client.chat.completions.create = AsyncMock(return_value=mock_response)
    return mock_client


@pytest.mark.asyncio
async def test_llm_summarizer_no_client():
    """Summarizer should return fallback when no API key is configured."""
    summarizer = LLMSummarizer()
    summarizer.client = None
    result = await summarizer.summarize(
        title="Test Article",
        content="Some content here",
        summary="Existing summary",
    )
    assert result["ai_summary"] == "Existing summary"
    assert result["ai_categories"] == []
    assert result["relevance_score"] == 0.5


@pytest.mark.asyncio
async def test_llm_summarizer_success(mock_openai_client):
    """Summarizer should parse and return structured data."""
    summarizer = LLMSummarizer()
    summarizer.client = mock_openai_client
    summarizer.model = "gpt-4o-mini"

    result = await summarizer.summarize(
        title="AI Breakthrough",
        content=(
            "A new AI model developed by researchers achieved breakthrough results on "
            "several industry benchmarks this week, according to a paper published "
            "alongside the announcement. The team said the model outperforms prior "
            "systems on reasoning tasks while using less compute."
        ),
    )
    assert result["ai_summary"] == "Line 1\nLine 2\nLine 3\nLine 4\nLine 5"
    assert result["ai_categories"] == ["ai", "tech"]
    assert result["relevance_score"] == 0.85


@pytest.mark.asyncio
async def test_llm_summarizer_empty_response(mock_openai_client_empty):
    """Summarizer should handle empty LLM response gracefully."""
    summarizer = LLMSummarizer()
    summarizer.client = mock_openai_client_empty
    summarizer.model = "gpt-4o-mini"

    content = (
        "Some content that is long enough to clear the minimum-material floor "
        "so the summarizer actually calls the LLM instead of skipping it."
    )
    result = await summarizer.summarize(
        title="Test Article",
        content=content,
    )
    # Should fall back to content
    assert result["ai_summary"] == content
    assert result["ai_categories"] == []
    assert result["relevance_score"] == 0.5


@pytest.mark.asyncio
async def test_llm_summarizer_api_error():
    """Summarizer should handle API errors gracefully."""
    summarizer = LLMSummarizer()
    summarizer.client = MagicMock()
    summarizer.client.chat.completions.create = AsyncMock(side_effect=Exception("API Error"))
    summarizer.model = "gpt-4o-mini"

    content = (
        "Some content that is long enough to clear the minimum-material floor "
        "so the summarizer actually calls the LLM instead of skipping it."
    )
    result = await summarizer.summarize(
        title="Test Article",
        content=content,
    )
    assert result["ai_summary"] == content
    assert result["ai_categories"] == []
    assert result["relevance_score"] == 0.5


@pytest.mark.asyncio
async def test_llm_summarizer_with_summary():
    """Summarizer should use existing summary as fallback."""
    summarizer = LLMSummarizer()
    summarizer.client = None
    result = await summarizer.summarize(
        title="Test Article",
        content="Some content",
        summary="Existing summary",
    )
    assert result["ai_summary"] == "Existing summary"


@pytest.mark.asyncio
async def test_llm_summarizer_title_only():
    """Summarizer should fall back to title when no content or summary."""
    summarizer = LLMSummarizer()
    summarizer.client = None
    result = await summarizer.summarize(
        title="Test Article Title",
        content=None,
        summary=None,
    )
    assert result["ai_summary"] == "Test Article Title"


@pytest.mark.asyncio
async def test_llm_summarizer_skips_llm_when_material_too_thin(mock_openai_client):
    """Summarizer must not call the LLM on title-only input, even when configured.

    This is the core anti-hallucination guarantee: with no real article text
    to summarize, the model would otherwise be forced to invent detail to
    satisfy the prompt's requested line count.
    """
    summarizer = LLMSummarizer()
    summarizer.client = mock_openai_client
    summarizer.model = "gpt-4o-mini"

    result = await summarizer.summarize(
        title="Test Article Title",
        content=None,
        summary=None,
    )

    mock_openai_client.chat.completions.create.assert_not_called()
    assert result["ai_summary"] == "Test Article Title"
    assert result["ai_categories"] == []
    assert result["relevance_score"] == 0.5


@pytest.mark.asyncio
async def test_llm_summarizer_skips_llm_when_only_short_teaser(mock_openai_client):
    """A short RSS-teaser-length summary alone should also skip the LLM call."""
    summarizer = LLMSummarizer()
    summarizer.client = mock_openai_client
    summarizer.model = "gpt-4o-mini"

    result = await summarizer.summarize(
        title="Test Article Title",
        content=None,
        summary="Short teaser.",
    )

    mock_openai_client.chat.completions.create.assert_not_called()
    assert result["ai_summary"] == "Short teaser."


@pytest.mark.asyncio
async def test_generate_digest_summary_no_client():
    """Digest summary should return fallback when no API key."""
    summarizer = LLMSummarizer()
    summarizer.client = None
    result = await summarizer.generate_digest_summary(
        articles=[{"title": "Test", "source_name": "Source"}],
        category="AI",
    )
    assert "Top 1 articles in AI" in result


@pytest.mark.asyncio
async def test_generate_digest_summary_success(mock_openai_client):
    """Digest summary should return LLM-generated text."""
    summarizer = LLMSummarizer()
    summarizer.client = mock_openai_client
    summarizer.model = "gpt-4o-mini"

    # Override the mock to return plain text for digest summary
    mock_openai_client.chat.completions.create = AsyncMock()
    mock_response = MagicMock()
    mock_choice = MagicMock()
    mock_message = MagicMock()
    mock_message.content = "Key themes in AI this week include breakthroughs in machine learning."
    mock_choice.message = mock_message
    mock_response.choices = [mock_choice]
    mock_openai_client.chat.completions.create.return_value = mock_response

    result = await summarizer.generate_digest_summary(
        articles=[
            {"title": "AI Breakthrough", "source_name": "TechCrunch"},
            {"title": "New ML Model", "source_name": "Ars Technica"},
        ],
        category="AI & Machine Learning",
    )
    assert "Key themes" in result
