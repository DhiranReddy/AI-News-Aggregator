"""Interest management endpoints (CRUD for digest topics), scoped to authenticated user."""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException

from src.api.routers.auth import get_current_user
from src.api.schemas import InterestCreate, InterestResponse
from src.db.models import Interest, User
from src.pipeline.aggregate import build_starter_digest

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/interests", tags=["Interests"])


@router.get("", response_model=list[InterestResponse])
async def list_interests(
    enabled: Optional[bool] = None,
    user: User = Depends(get_current_user),
):
    """List interests for the current user."""
    query: dict = {"user_id": str(user.id)}
    if enabled is not None:
        query["enabled"] = enabled
    interests = await Interest.find(query).sort("name").to_list()
    return [
        InterestResponse(
            name=i.name,
            keywords=i.keywords,
            enabled=i.enabled,
            user_id=i.user_id,
            id=str(i.id),
            created_at=str(i.created_at) if i.created_at else None,
            updated_at=str(i.updated_at) if i.updated_at else None,
        )
        for i in interests
    ]


@router.get("/{interest_id}", response_model=InterestResponse)
async def get_interest(
    interest_id: str,
    user: User = Depends(get_current_user),
):
    """Get an interest by ID."""
    interest = await Interest.get(interest_id)
    if not interest:
        raise HTTPException(status_code=404, detail="Interest not found")
    # Ensure the interest belongs to the current user
    if interest.user_id and interest.user_id != str(user.id):
        raise HTTPException(status_code=403, detail="Access denied")
    return InterestResponse(
        name=interest.name,
        keywords=interest.keywords,
        enabled=interest.enabled,
        user_id=interest.user_id,
        id=str(interest.id),
        created_at=str(interest.created_at) if interest.created_at else None,
        updated_at=str(interest.updated_at) if interest.updated_at else None,
    )


@router.post("", response_model=InterestResponse, status_code=201)
async def create_interest(
    interest: InterestCreate,
    user: User = Depends(get_current_user),
):
    """Create a new interest for the current user."""
    existing = await Interest.find_one({"name": interest.name, "user_id": str(user.id)})
    if existing:
        raise HTTPException(status_code=409, detail="Interest with this name already exists")
    doc = Interest(
        name=interest.name,
        keywords=interest.keywords,
        enabled=interest.enabled,
        user_id=str(user.id),
    )
    await doc.insert()
    try:
        # Show them something now instead of after the next scheduled run.
        await build_starter_digest(str(user.id), doc.name)
    except Exception as e:  # noqa: BLE001 - a bonus digest must not fail the save
        logger.warning("Could not build a starter digest for %r: %s", doc.name, e)
    return InterestResponse(
        name=doc.name,
        keywords=doc.keywords,
        enabled=doc.enabled,
        user_id=doc.user_id,
        id=str(doc.id),
        created_at=str(doc.created_at) if doc.created_at else None,
        updated_at=str(doc.updated_at) if doc.updated_at else None,
    )


@router.put("/{interest_id}", response_model=InterestResponse)
async def update_interest(
    interest_id: str,
    interest: InterestCreate,
    user: User = Depends(get_current_user),
):
    """Update an existing interest."""
    doc = await Interest.get(interest_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Interest not found")
    if doc.user_id and doc.user_id != str(user.id):
        raise HTTPException(status_code=403, detail="Access denied")
    doc.name = interest.name
    doc.keywords = interest.keywords
    doc.enabled = interest.enabled
    await doc.save()
    return InterestResponse(
        name=doc.name,
        keywords=doc.keywords,
        enabled=doc.enabled,
        user_id=doc.user_id,
        id=str(doc.id),
        created_at=str(doc.created_at) if doc.created_at else None,
        updated_at=str(doc.updated_at) if doc.updated_at else None,
    )


@router.delete("/{interest_id}", status_code=204)
async def delete_interest(
    interest_id: str,
    user: User = Depends(get_current_user),
):
    """Delete an interest."""
    doc = await Interest.get(interest_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Interest not found")
    if doc.user_id and doc.user_id != str(user.id):
        raise HTTPException(status_code=403, detail="Access denied")
    await doc.delete()
