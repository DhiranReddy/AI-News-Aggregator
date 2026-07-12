"""Shared API state (pipeline run status) and document helpers."""

import logging
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)


# --- Pipeline run state ---
_pipeline_running = False
_pipeline_last_run: Optional[str] = None
_pipeline_last_status = "idle"
_pipeline_last_message: Optional[str] = None


def set_pipeline_running() -> None:
    global _pipeline_running, _pipeline_last_status
    _pipeline_running = True
    _pipeline_last_status = "running"


def set_pipeline_result(success: bool, message: str) -> None:
    global _pipeline_running, _pipeline_last_run, _pipeline_last_status, _pipeline_last_message
    _pipeline_running = False
    _pipeline_last_status = "success" if success else "failed"
    _pipeline_last_message = message
    _pipeline_last_run = datetime.now().isoformat()


def is_pipeline_running() -> bool:
    return _pipeline_running


def pipeline_status() -> tuple[str, Optional[str], Optional[str]]:
    return _pipeline_last_status, _pipeline_last_run, _pipeline_last_message


async def _fetch_linked_document(link):
    """Resolve a Beanie Link if needed, otherwise return the document."""
    if not link:
        return None
    if hasattr(link, "fetch"):
        return await link.fetch()
    return link
