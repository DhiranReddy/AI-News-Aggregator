"""Pipeline control endpoints (status, run, preview)."""

import logging

from fastapi import APIRouter, HTTPException

from src.api.schemas import PipelineStatus
from src.api.state import (
    is_pipeline_running,
    pipeline_status,
    set_pipeline_result,
    set_pipeline_running,
)
from src.pipeline import NewsPipeline

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/pipeline", tags=["Pipeline"])


@router.get("/status", response_model=PipelineStatus)
async def get_pipeline_status():
    """Get the current pipeline status."""
    status, last_run, message = pipeline_status()
    return PipelineStatus(status=status, last_run=last_run, message=message)


@router.post("/run", response_model=PipelineStatus)
async def trigger_pipeline():
    """Trigger the news aggregation pipeline manually."""
    if is_pipeline_running():
        raise HTTPException(status_code=409, detail="Pipeline is already running")

    set_pipeline_running()
    try:
        pipeline = NewsPipeline()
        await pipeline.run_once()
        set_pipeline_result(True, "Pipeline completed successfully")
    except Exception as e:  # noqa: BLE001
        set_pipeline_result(False, str(e))
        logger.exception("Pipeline run failed")

    status, last_run, message = pipeline_status()
    return PipelineStatus(status=status, last_run=last_run, message=message)


@router.post("/preview", response_model=list[dict])
async def preview_pipeline():
    """Run the pipeline without sending notifications or marking articles digested."""
    pipeline = NewsPipeline()
    return await pipeline.preview()
