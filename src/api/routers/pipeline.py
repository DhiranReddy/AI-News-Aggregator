"""Pipeline control endpoints (status, run, preview) with observability."""

import logging
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query

from src.api.routers.auth import get_current_admin
from src.api.schemas import PipelineRunResponse, PipelineStatus
from src.api.state import (
    is_pipeline_running,
    pipeline_status,
    set_pipeline_result,
    set_pipeline_running,
)
from src.db.models import PipelineRun
from src.pipeline import NewsPipeline

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/pipeline", tags=["Pipeline"])


@router.get("/status", response_model=PipelineStatus)
async def get_pipeline_status(_=Depends(get_current_admin)):
    """Get the current pipeline status.

    In-memory state only reflects what *this process* has seen, and resets
    to "idle / no scan yet" on every restart — which is wrong whenever the
    database's scan history clearly says otherwise (and always wrong for the
    scheduler, which runs in a separate process from the API and never
    touches this in-memory state at all). Prefer in-memory state only while
    a run is actually in progress right now; otherwise fall back to the most
    recent persisted PipelineRun as the source of truth.
    """
    if is_pipeline_running():
        status, last_run, message = pipeline_status()
        return PipelineStatus(status=status, last_run=last_run, message=message)

    latest = await PipelineRun.find().sort(-PipelineRun.started_at).limit(1).to_list()  # type: ignore[operator]
    if latest:
        run = latest[0]
        return PipelineStatus(
            status=run.status,
            last_run=str(run.started_at),
            message=run.message,
        )

    status, last_run, message = pipeline_status()
    return PipelineStatus(status=status, last_run=last_run, message=message)


async def _run_pipeline_in_background(run_id: str) -> None:
    """Run outside the request lifecycle so scans do not time out the client."""
    try:
        pipeline = NewsPipeline()
        result = await pipeline.run_once(run_id=run_id)
        message = (
            f"Pipeline completed: {result['fetched_articles']} articles, "
            f"{result['digests_created']} digests"
        )
        set_pipeline_result(True, message)
    except Exception as e:  # noqa: BLE001
        set_pipeline_result(False, str(e))
        # The pipeline persists failure details to this same run record.
        logger.exception("Pipeline run failed")


@router.post("/run", response_model=PipelineStatus)
async def trigger_pipeline(background_tasks: BackgroundTasks, _=Depends(get_current_admin)):
    """Queue a news scan and return immediately with its running status."""
    if is_pipeline_running():
        raise HTTPException(status_code=409, detail="Pipeline is already running")

    set_pipeline_running()
    run = PipelineRun()
    await run.insert()
    background_tasks.add_task(_run_pipeline_in_background, str(run.id))
    return PipelineStatus(
        status="running",
        last_run=str(run.started_at),
        message=f"Run {run.id} started",
    )


@router.get("/runs", response_model=list[PipelineRunResponse])
async def list_pipeline_runs(
    limit: int = Query(12, ge=1, le=50),
    status_filter: Optional[str] = Query(None, alias="status"),
    _=Depends(get_current_admin),
):
    """Return recent persistent scan records for the UI and operations review."""
    query: dict = {}
    if status_filter:
        query["status"] = status_filter
    runs = (
        await PipelineRun.find(query)
        .sort(-PipelineRun.started_at)  # type: ignore[operator]
        .limit(limit)
        .to_list()
    )
    return [
        PipelineRunResponse(
            id=str(run.id),
            status=run.status,
            message=run.message,
            fetched_articles=run.fetched_articles,
            summarized_articles=run.summarized_articles,
            summarizer_failures=run.summarizer_failures,
            fallback_summaries=run.fallback_summaries,
            digests_created=run.digests_created,
            source_results=run.source_results or [],
            skipped=run.skipped or [],
            started_at=str(run.started_at) if run.started_at else None,
            finished_at=str(run.finished_at) if run.finished_at else None,
        )
        for run in runs
    ]


@router.get("/runs/{run_id}", response_model=PipelineRunResponse)
async def get_pipeline_run_detail(run_id: str, _=Depends(get_current_admin)):
    """Return detailed telemetry for a single pipeline run."""
    run = await PipelineRun.get(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    return PipelineRunResponse(
        id=str(run.id),
        status=run.status,
        message=run.message,
        fetched_articles=run.fetched_articles,
        summarized_articles=run.summarized_articles,
        summarizer_failures=run.summarizer_failures,
        fallback_summaries=run.fallback_summaries,
        digests_created=run.digests_created,
        source_results=run.source_results or [],
        skipped=run.skipped or [],
        started_at=str(run.started_at) if run.started_at else None,
        finished_at=str(run.finished_at) if run.finished_at else None,
    )


@router.post("/preview", response_model=dict)
async def preview_pipeline(_=Depends(get_current_admin)):
    """Run the pipeline without sending notifications or marking articles digested."""
    pipeline = NewsPipeline()
    digests = await pipeline.preview()
    return {"digests": digests, "count": len(digests)}
