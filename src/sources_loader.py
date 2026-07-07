"""Load source configurations from YAML file."""

from pathlib import Path

import yaml

from src.config import config


def load_sources() -> dict:
    """Load sources and user interests from the YAML config file."""
    sources_path = Path(config.app.sources_file)
    if not sources_path.exists():
        raise FileNotFoundError(f"Sources file not found: {sources_path}")

    with open(sources_path) as f:
        data = yaml.safe_load(f)

    return data


def get_enabled_sources() -> list[dict]:
    """Get list of enabled source configurations."""
    data = load_sources()
    return [s for s in data.get("sources", []) if s.get("enabled", True)]


def get_user_interests() -> list[dict]:
    """Get list of enabled user interests."""
    data = load_sources()
    return [i for i in data.get("user_interests", []) if i.get("enabled", True)]
