"""Application configuration loaded from environment variables."""

import os
from dataclasses import dataclass, field
from typing import Optional

from dotenv import load_dotenv

load_dotenv()


@dataclass
class DatabaseConfig:
    url: str = field(
        default_factory=lambda: os.getenv(
            "DATABASE_URL",
            "mongodb://localhost:27017/ai_news_aggregator",
        )
    )
    db_name: str = field(
        default_factory=lambda: os.getenv("MONGO_DB_NAME", "ai_news_aggregator")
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
        default_factory=lambda: float(os.getenv("NVIDIA_TIMEOUT_SECONDS", "120"))
    )


@dataclass
class LLMConfig:
    backend: str = field(default_factory=lambda: os.getenv("LLM_BACKEND", "huggingface"))
    api_key: Optional[str] = field(default_factory=lambda: os.getenv("OPENAI_API_KEY"))
    model: str = field(default_factory=lambda: os.getenv("LLM_MODEL", "gpt-4o-mini"))
    hf_token: Optional[str] = field(default_factory=lambda: os.getenv("HF_TOKEN"))
    hf_model: str = field(
        default_factory=lambda: os.getenv("HF_MODEL", "mistralai/Mistral-7B-Instruct-v0.3")
    )
    hf_api_url: Optional[str] = field(default_factory=lambda: os.getenv("HF_API_URL"))


@dataclass
class EmailConfig:
    smtp_host: str = field(default_factory=lambda: os.getenv("SMTP_HOST", "smtp.gmail.com"))
    smtp_port: int = int(os.getenv("SMTP_PORT", "587"))
    smtp_user: Optional[str] = field(default_factory=lambda: os.getenv("SMTP_USER"))
    smtp_password: Optional[str] = field(default_factory=lambda: os.getenv("SMTP_PASSWORD"))
    from_email: Optional[str] = field(default_factory=lambda: os.getenv("FROM_EMAIL"))
    to_emails: list[str] = field(
        default_factory=lambda: [
            e.strip() for e in os.getenv("TO_EMAILS", "").split(",") if e.strip()
        ]
    )


@dataclass
class TelegramConfig:
    bot_token: Optional[str] = field(default_factory=lambda: os.getenv("TELEGRAM_BOT_TOKEN"))
    chat_ids: list[str] = field(
        default_factory=lambda: [
            c.strip() for c in os.getenv("TELEGRAM_CHAT_IDS", "").split(",") if c.strip()
        ]
    )


@dataclass
class DiscordConfig:
    webhook_urls: list[str] = field(
        default_factory=lambda: [
            u.strip() for u in os.getenv("DISCORD_WEBHOOK_URLS", "").split(",") if u.strip()
        ]
    )


@dataclass
class SlackConfig:
    webhook_url: Optional[str] = field(default_factory=lambda: os.getenv("SLACK_WEBHOOK_URL"))


@dataclass
class AppConfig:
    fetch_interval_minutes: int = int(os.getenv("FETCH_INTERVAL_MINUTES", "180"))
    top_n_articles: int = int(os.getenv("TOP_N_ARTICLES", "10"))
    dedup_window_hours: int = int(os.getenv("DEDUP_WINDOW_HOURS", "48"))
    min_relevance_score: float = float(os.getenv("MIN_RELEVANCE_SCORE", "0.3"))
    blocked_keywords_file: str = field(
        default_factory=lambda: os.getenv("BLOCKED_KEYWORDS_FILE", "blocked_keywords.txt")
    )
    log_level: str = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO"))
    sources_file: str = field(default_factory=lambda: os.getenv("SOURCES_FILE", "sources.yaml"))
    api_host: str = field(default_factory=lambda: os.getenv("API_HOST", "0.0.0.0"))
    api_port: int = int(os.getenv("API_PORT", "8000"))


@dataclass
class Config:
    db: DatabaseConfig = field(default_factory=DatabaseConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    nvidia: NVIDIAConfig = field(default_factory=NVIDIAConfig)
    email: EmailConfig = field(default_factory=EmailConfig)
    telegram: TelegramConfig = field(default_factory=TelegramConfig)
    discord: DiscordConfig = field(default_factory=DiscordConfig)
    slack: SlackConfig = field(default_factory=SlackConfig)
    app: AppConfig = field(default_factory=AppConfig)


# Singleton config instance
config = Config()
