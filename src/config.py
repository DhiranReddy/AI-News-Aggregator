"""Application configuration loaded from environment variables."""

import os
from dataclasses import dataclass, field
from typing import Optional

from dotenv import load_dotenv

load_dotenv()


def _get_env(name: str, default: str | None = None) -> str | None:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    return value


def _get_int(name: str, default: int) -> int:
    value = _get_env(name)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer, got {value!r}") from exc


def _get_float(name: str, default: float) -> float:
    value = os.getenv(name)
    if value is None or value == "":
        return default
    try:
        return float(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc


def _get_csv(name: str) -> list[str]:
    return [item.strip() for item in os.getenv(name, "").split(",") if item.strip()]


def validate_runtime_config() -> None:
    """Validate the most important runtime configuration before startup."""
    backend = (config.llm.backend or "openai").strip().lower()

    if config.db.url is None or not config.db.url.strip():
        raise ValueError("DATABASE_URL is required and cannot be blank")
    if config.db.db_name is None or not config.db.db_name.strip():
        raise ValueError("MONGO_DB_NAME is required and cannot be blank")

    if backend == "groq":
        if not config.groq.api_key:
            raise ValueError("GROQ_API_KEY is required when LLM_BACKEND=groq")
        if not config.groq.model:
            raise ValueError("GROQ_MODEL is required when LLM_BACKEND=groq")
    elif backend == "nvidia" and not config.nvidia.api_key:
        raise ValueError("NVIDIA_API_KEY is required when LLM_BACKEND=nvidia")
    elif backend in {"openai", "llm"} and not config.llm.api_key:
        # This is intentionally permissive: some deployments intentionally rely on
        # alternate backends or self-hosted OpenAI-compatible services that set
        # environment variables like GROQ_API_KEY or HF_TOKEN instead.
        return

    supported = {"huggingface", "hf", "openai", "llm", "nvidia", "nim", "groq"}
    if backend not in supported:
        supported_list = ", ".join(sorted(supported))
        raise ValueError(f"Unsupported LLM_BACKEND {backend!r}; expected one of: {supported_list}")


def _get_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None or value == "":
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "y", "on"}:
        return True
    if normalized in {"0", "false", "no", "n", "off"}:
        return False
    raise ValueError(f"{name} must be a boolean, got {value!r}")


@dataclass
class DatabaseConfig:
    url: str = field(
        default_factory=lambda: (
            _get_env(
                "DATABASE_URL",
                "mongodb://localhost:27017/ai_news_aggregator",
            )
            or "mongodb://localhost:27017/ai_news_aggregator"
        )
    )
    db_name: str = field(
        default_factory=lambda: (
            _get_env("MONGO_DB_NAME", "ai_news_aggregator") or "ai_news_aggregator"
        )
    )


@dataclass
class NVIDIAConfig:
    api_key: Optional[str] = field(default_factory=lambda: os.getenv("NVIDIA_API_KEY"))
    model: str = field(
        default_factory=lambda: os.getenv("NVIDIA_MODEL", "meta/llama-3.3-70b-instruct")
    )
    base_url: str = field(
        default_factory=lambda: os.getenv(
            "NVIDIA_BASE_URL",
            "https://integrate.api.nvidia.com/v1",
        )
    )
    timeout_seconds: float = field(
        default_factory=lambda: _get_float("NVIDIA_TIMEOUT_SECONDS", 120.0)
    )


@dataclass
class LLMConfig:
    backend: str = field(
        default_factory=lambda: os.getenv("LLM_BACKEND", "huggingface").strip().lower()
    )
    api_key: Optional[str] = field(default_factory=lambda: os.getenv("OPENAI_API_KEY"))
    model: str = field(default_factory=lambda: os.getenv("LLM_MODEL", "gpt-4o-mini"))
    hf_token: Optional[str] = field(default_factory=lambda: os.getenv("HF_TOKEN"))
    hf_model: str = field(
        # mistralai/Mistral-7B-Instruct-v0.3 is no longer served as a chat
        # model on HF's Inference Providers router (verified: every call
        # fails with "not a chat model" as of this writing). google/gemma-3-4b-it
        # is small enough to be sustainable on a free-tier HF account and is
        # confirmed reachable via chat_completion.
        default_factory=lambda: os.getenv("HF_MODEL", "google/gemma-3-4b-it")
    )


@dataclass
class GroqConfig:
    """Groq's chat completions API is OpenAI-compatible, so it reuses LLMSummarizer."""

    api_key: Optional[str] = field(default_factory=lambda: os.getenv("GROQ_API_KEY"))
    model: Optional[str] = field(default_factory=lambda: os.getenv("GROQ_MODEL"))
    base_url: str = field(
        default_factory=lambda: os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1")
    )


@dataclass
class EmailConfig:
    smtp_host: str = field(default_factory=lambda: os.getenv("SMTP_HOST", "smtp.gmail.com"))
    smtp_port: int = field(default_factory=lambda: _get_int("SMTP_PORT", 587))
    smtp_user: Optional[str] = field(default_factory=lambda: os.getenv("SMTP_USER"))
    smtp_password: Optional[str] = field(default_factory=lambda: os.getenv("SMTP_PASSWORD"))
    from_email: Optional[str] = field(default_factory=lambda: os.getenv("FROM_EMAIL"))
    # A sender name and a real reply address keep mail out of spam folders.
    from_name: str = field(default_factory=lambda: os.getenv("FROM_NAME", "Vector Daily"))
    reply_to: Optional[str] = field(default_factory=lambda: os.getenv("REPLY_TO"))
    # Hosts that block outbound SMTP (Render's free tier) can hand delivery to
    # the GitHub Actions workflow that already sends the daily digests.
    github_repository: Optional[str] = field(
        default_factory=lambda: os.getenv("MAIL_RELAY_REPOSITORY")
    )
    github_dispatch_token: Optional[str] = field(
        default_factory=lambda: os.getenv("MAIL_RELAY_TOKEN")
    )
    to_emails: list[str] = field(default_factory=lambda: _get_csv("TO_EMAILS"))


@dataclass
class TelegramConfig:
    bot_token: Optional[str] = field(default_factory=lambda: os.getenv("TELEGRAM_BOT_TOKEN"))
    chat_ids: list[str] = field(default_factory=lambda: _get_csv("TELEGRAM_CHAT_IDS"))


@dataclass
class DiscordConfig:
    webhook_urls: list[str] = field(default_factory=lambda: _get_csv("DISCORD_WEBHOOK_URLS"))


@dataclass
class SlackConfig:
    webhook_url: Optional[str] = field(default_factory=lambda: os.getenv("SLACK_WEBHOOK_URL"))


@dataclass
class AppConfig:
    fetch_interval_minutes: int = field(
        default_factory=lambda: _get_int("FETCH_INTERVAL_MINUTES", 360)
    )
    top_n_articles: int = field(default_factory=lambda: _get_int("TOP_N_ARTICLES", 10))
    dedup_window_hours: int = field(default_factory=lambda: _get_int("DEDUP_WINDOW_HOURS", 48))
    min_relevance_score: float = field(
        default_factory=lambda: _get_float("MIN_RELEVANCE_SCORE", 0.3)
    )
    require_published_date: bool = field(
        default_factory=lambda: _get_bool("REQUIRE_PUBLISHED_DATE", True)
    )
    max_fetch_concurrency: int = field(default_factory=lambda: _get_int("MAX_FETCH_CONCURRENCY", 5))
    # 1 by default: free LLM tiers cap tokens per minute, so parallel calls
    # just collide on 429s (Groq, 40 articles: 3 workers -> 6 fallbacks,
    # 1 worker -> none, same wall time). Raise it on paid tiers.
    max_summary_concurrency: int = field(
        default_factory=lambda: _get_int("MAX_SUMMARY_CONCURRENCY", 1)
    )
    blocked_keywords_file: str = field(
        default_factory=lambda: os.getenv("BLOCKED_KEYWORDS_FILE", "blocked_keywords.txt")
    )
    log_level: str = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO"))
    sources_file: str = field(default_factory=lambda: os.getenv("SOURCES_FILE", "sources.yaml"))
    # All interfaces is required inside containers; nginx/the platform front it.
    api_host: str = field(default_factory=lambda: os.getenv("API_HOST", "0.0.0.0"))  # nosec B104
    api_port: int = field(default_factory=lambda: _get_int("API_PORT", 8000))
    # Where password-reset and verification links should point (the frontend).
    app_base_url: str = field(
        default_factory=lambda: os.getenv("APP_BASE_URL", "http://localhost:5174").rstrip("/")
    )
    cors_origins: list[str] = field(
        default_factory=lambda: (
            _get_csv("CORS_ORIGINS") or ["http://localhost:5174", "http://127.0.0.1:5174"]
        )
    )


@dataclass
class Config:
    db: DatabaseConfig = field(default_factory=DatabaseConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    nvidia: NVIDIAConfig = field(default_factory=NVIDIAConfig)
    groq: GroqConfig = field(default_factory=GroqConfig)
    email: EmailConfig = field(default_factory=EmailConfig)
    telegram: TelegramConfig = field(default_factory=TelegramConfig)
    discord: DiscordConfig = field(default_factory=DiscordConfig)
    slack: SlackConfig = field(default_factory=SlackConfig)
    app: AppConfig = field(default_factory=AppConfig)


# Singleton config instance
config = Config()

# Validate a few critical settings immediately so bad deployments fail fast and
# clearly instead of crashing later in a background run.
validate_runtime_config()
