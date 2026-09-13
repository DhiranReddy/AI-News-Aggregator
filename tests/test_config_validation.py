import pytest

from src.config import validate_runtime_config


def test_validate_runtime_config_requires_groq_model_when_backend_is_groq(monkeypatch):
    monkeypatch.setattr("src.config.config.llm.backend", "groq")
    monkeypatch.setattr("src.config.config.groq.api_key", "gsk-test-key")
    monkeypatch.setattr("src.config.config.groq.model", None)

    with pytest.raises(ValueError, match="GROQ_MODEL is required when LLM_BACKEND=groq"):
        validate_runtime_config()


def test_validate_runtime_config_accepts_default_local_setup(monkeypatch):
    monkeypatch.setattr("src.config.config.llm.backend", "openai")
    monkeypatch.setattr("src.config.config.llm.model", "gpt-4o-mini")
    monkeypatch.setattr("src.config.config.llm.api_key", "sk-test")

    validate_runtime_config()
