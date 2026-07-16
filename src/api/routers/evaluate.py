"""Quality evaluation endpoints for the AI News Aggregator."""

import logging

from fastapi import APIRouter, Depends, Query

from src.api.routers.auth import get_current_user
from src.db.models import User
from src.evaluation import QualityEvaluator

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/evaluate", tags=["Evaluation"])


@router.get("/report")
async def get_quality_report(user: User = Depends(get_current_user)):
    """Generate a comprehensive quality evaluation report."""
    evaluator = QualityEvaluator()
    report = await evaluator.full_report()
    return report


@router.get("/articles")
async def get_sample_articles(
    limit: int = Query(20, ge=1, le=100),
    category: str = Query(None),
    user: User = Depends(get_current_user),
):
    """Sample recent articles with AI metadata for manual inspection."""
    evaluator = QualityEvaluator()
    return await evaluator.sample_articles(limit=limit, category=category)


@router.get("/duplicates")
async def get_near_duplicates(
    limit: int = Query(50, ge=1, le=200),
    user: User = Depends(get_current_user),
):
    """Find near-duplicate articles in the database."""
    evaluator = QualityEvaluator()
    return await evaluator.find_near_duplicates(limit=limit)


@router.get("/topics")
async def check_topic_coverage(
    keywords: str = Query("ai, machine learning, tech"),
    sample_size: int = Query(50, ge=1, le=200),
    user: User = Depends(get_current_user),
):
    """Check how many recent articles match expected topic keywords."""
    evaluator = QualityEvaluator()
    kw_list = [k.strip() for k in keywords.split(",") if k.strip()]
    return await evaluator.check_expected_topics(
        expected_keywords=kw_list, sample_size=sample_size
    )


@router.get("/coverage")
async def get_interest_coverage(user: User = Depends(get_current_user)):
    """Measure how many recent articles match user interests."""
    evaluator = QualityEvaluator()
    return await evaluator.user_interest_coverage(user_id=str(user.id))