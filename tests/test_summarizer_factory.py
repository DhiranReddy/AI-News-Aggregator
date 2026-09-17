"""Tests for summarizer backend selection, including the Groq backend.

Groq has no dedicated class — it reuses LLMSummarizer (an OpenAI-compatible
client) with a different api_key/model/base_url, since Groq's chat
completions API is OpenAI-compatible. These tests cover that wiring.
"""

import pytest

from src.summarizer.factory import create_summarizer
from src.summarizer.hf_summarizer import HFSummarizer
from src.summarizer.llm_summarizer import LLMSummarizer
from src.summarizer.nvidia_summarizer import NVIDIASummarizer


def test_llm_summarizer_defaults_to_openai_config():
    summarizer = LLMSummarizer()
    assert summarizer.model  # config.llm.model default, e.g. "gpt-4o-mini"


def test_llm_summarizer_accepts_overrides_for_groq():
    summarizer = LLMSummarizer(
        api_key="gsk-test-key",
        model="llama-3.3-70b-versatile",
        base_url="https://api.groq.com/openai/v1",
    )
    assert summarizer.model == "llama-3.3-70b-versatile"
    assert summarizer.client is not None
    assert str(summarizer.client.base_url) == "https://api.groq.com/openai/v1/"


def test_llm_summarizer_no_client_without_key():
    summarizer = LLMSummarizer(api_key=None, model="whatever")
    assert summarizer.client is None


def test_factory_requires_groq_model_when_backend_is_groq(monkeypatch):
    monkeypatch.setattr("src.summarizer.factory.config.llm.backend", "groq")
    monkeypatch.setattr("src.summarizer.factory.config.groq.api_key", "gsk-test-key")
    monkeypatch.setattr("src.summarizer.factory.config.groq.model", None)
    with pytest.raises(ValueError, match="GROQ_MODEL is required when LLM_BACKEND=groq"):
        create_summarizer()


def test_factory_selects_groq_backend(monkeypatch):
    monkeypatch.setattr("src.summarizer.factory.config.llm.backend", "groq")
    monkeypatch.setattr("src.summarizer.factory.config.groq.api_key", "gsk-test-key")
    monkeypatch.setattr("src.summarizer.factory.config.groq.model", "llama-3.1-8b-instant")
    monkeypatch.setattr(
        "src.summarizer.factory.config.groq.base_url", "https://api.groq.com/openai/v1"
    )
    summarizer = create_summarizer()
    assert isinstance(summarizer, LLMSummarizer)
    assert summarizer.model == "llama-3.1-8b-instant"
    assert str(summarizer.client.base_url) == "https://api.groq.com/openai/v1/"


def test_factory_selects_huggingface_backend(monkeypatch):
    monkeypatch.setattr("src.summarizer.factory.config.llm.backend", "huggingface")
    assert isinstance(create_summarizer(), HFSummarizer)


def test_factory_selects_nvidia_backend(monkeypatch):
    monkeypatch.setattr("src.summarizer.factory.config.llm.backend", "nvidia")
    assert isinstance(create_summarizer(), NVIDIASummarizer)


def test_factory_rejects_unsupported_backend(monkeypatch):
    monkeypatch.setattr("src.summarizer.factory.config.llm.backend", "not-a-real-backend")
    with pytest.raises(ValueError, match="Unsupported LLM_BACKEND"):
        create_summarizer()


def test_factory_uses_low_reasoning_effort_for_groq_gpt_oss(monkeypatch):
    monkeypatch.setattr("src.summarizer.factory.config.llm.backend", "groq")
    monkeypatch.setattr("src.summarizer.factory.config.groq.api_key", "gsk-test-key")
    monkeypatch.setattr("src.summarizer.factory.config.groq.model", "openai/gpt-oss-120b")
    assert create_summarizer().extra_body == {"reasoning_effort": "low"}

    monkeypatch.setattr("src.summarizer.factory.config.groq.model", "llama-3.1-8b-instant")
    assert create_summarizer().extra_body is None
