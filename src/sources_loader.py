"""Load source configurations from YAML file."""

from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import yaml  # type: ignore[import-untyped]

from src.config import config

SUPPORTED_SOURCE_TYPES: set[str] = {"rss", "youtube", "web"}

# Type aliases for source and interest configs
SourceConfig = dict[str, Any]
InterestConfig = dict[str, Any]


def load_sources() -> dict[str, Any]:
    """Load sources and user interests from the YAML config file."""
    sources_path = Path(config.app.sources_file)
    if not sources_path.exists():
        raise FileNotFoundError(f"Sources file not found: {sources_path}")

    with open(sources_path) as f:
        data = yaml.safe_load(f)

    if not isinstance(data, dict):
        raise ValueError(f"Sources file must contain a YAML mapping: {sources_path}")

    _validate_sources(data.get("sources", []))
    _validate_interests(data.get("user_interests", []))
    return data


def _validate_sources(sources: object) -> None:
    if not isinstance(sources, list):
        raise ValueError("sources must be a list")

    for index, source in enumerate(sources, start=1):
        if not isinstance(source, dict):
            raise ValueError(f"sources[{index}] must be a mapping")

        name: object = source.get("name")
        source_type: object = source.get("type")
        url: object = source.get("url")
        categories: object = source.get("categories", [])
        freshness_hours: object = source.get("freshness_hours")
        trust_weight: object = source.get("trust_weight", 1.0)
        require_published_date: object = source.get("require_published_date")

        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"sources[{index}].name must be a non-empty string")
        if source_type not in SUPPORTED_SOURCE_TYPES:
            supported = ", ".join(sorted(SUPPORTED_SOURCE_TYPES))
            raise ValueError(f"sources[{index}].type must be one of: {supported}")
        if not isinstance(url, str) or not _is_http_url(url):
            raise ValueError(f"sources[{index}].url must be an http(s) URL")
        if not isinstance(categories, list) or not all(isinstance(c, str) for c in categories):
            raise ValueError(f"sources[{index}].categories must be a list of strings")
        if freshness_hours is not None and not isinstance(freshness_hours, int | float):
            raise ValueError(f"sources[{index}].freshness_hours must be a number")
        if freshness_hours is not None and freshness_hours <= 0:
            raise ValueError(f"sources[{index}].freshness_hours must be greater than zero")
        if not isinstance(trust_weight, int | float):
            raise ValueError(f"sources[{index}].trust_weight must be a number")
        if trust_weight <= 0:
            raise ValueError(f"sources[{index}].trust_weight must be greater than zero")
        if require_published_date is not None and not isinstance(require_published_date, bool):
            raise ValueError(f"sources[{index}].require_published_date must be a boolean")


def _validate_interests(interests: object) -> None:
    if not isinstance(interests, list):
        raise ValueError("user_interests must be a list")

    for index, interest in enumerate(interests, start=1):
        if not isinstance(interest, dict):
            raise ValueError(f"user_interests[{index}] must be a mapping")

        name: object = interest.get("name")
        keywords: object = interest.get("keywords", [])

        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"user_interests[{index}].name must be a non-empty string")
        if not isinstance(keywords, list) or not all(isinstance(k, str) for k in keywords):
            raise ValueError(f"user_interests[{index}].keywords must be a list of strings")


def _is_http_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def get_enabled_sources() -> list[SourceConfig]:
    """Get list of enabled source configurations."""
    data = load_sources()
    return [s for s in data.get("sources", []) if s.get("enabled", True)]


def get_user_interests() -> list[InterestConfig]:
    """Get list of enabled user interests."""
    data = load_sources()
    return [i for i in data.get("user_interests", []) if i.get("enabled", True)]
