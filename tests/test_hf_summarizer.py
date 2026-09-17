"""Tests for HF summarizer retry precision: transient vs permanent failures."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from src.retry import is_transient_error
from src.summarizer.hf_summarizer import HFSummarizer


def _fake_http_error(status_code: int) -> Exception:
    exc = Exception(f"HTTP {status_code}")
    exc.response = SimpleNamespace(status_code=status_code)
    return exc


@pytest.mark.parametrize(
    "status_code,expected",
    [(400, False), (402, False), (404, False), (429, True), (500, True), (503, True)],
)
def test_is_transient_hf_error_by_status_code(status_code, expected):
    assert is_transient_error(_fake_http_error(status_code)) is expected


def test_is_transient_hf_error_falls_back_to_type_without_response():
    assert is_transient_error(ConnectionError("network blip")) is True
    assert is_transient_error(ValueError("not retryable")) is False


@pytest.mark.asyncio
async def test_summarize_does_not_retry_permanent_error():
    """A 400 (e.g. misconfigured model) should fail fast, not burn 3 attempts."""
    summarizer = HFSummarizer()
    summarizer.client = MagicMock()
    summarizer.client.chat_completion = MagicMock(side_effect=_fake_http_error(400))

    content = (
        "Some content that is long enough to clear the minimum-material floor "
        "so the summarizer actually calls the model instead of skipping it."
    )
    result = await summarizer.summarize(title="Test", content=content)

    assert summarizer.client.chat_completion.call_count == 1
    assert result["ai_summary"]  # fell back gracefully


@pytest.mark.asyncio
async def test_summarize_retries_transient_error():
    """A 500 should be retried up to the configured attempt count."""
    summarizer = HFSummarizer()
    summarizer.client = MagicMock()
    summarizer.client.chat_completion = MagicMock(side_effect=_fake_http_error(500))

    content = (
        "Some content that is long enough to clear the minimum-material floor "
        "so the summarizer actually calls the model instead of skipping it."
    )
    result = await summarizer.summarize(title="Test", content=content)

    assert summarizer.client.chat_completion.call_count == 3
    assert result["ai_summary"]  # fell back gracefully after exhausting retries
