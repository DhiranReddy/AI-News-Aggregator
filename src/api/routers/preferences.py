"""User-scoped briefing preferences for digest mode, schedule and alert keywords."""

from fastapi import APIRouter, Depends, HTTPException

from src.api.routers.auth import get_current_user
from src.api.schemas import UserPreferenceResponse, UserPreferenceUpdate
from src.db.models import User, UserPreference

router = APIRouter(prefix="", tags=["Preferences"])


async def _get_or_create_preferences(user: User) -> UserPreference:
    prefs = await UserPreference.find_one({"user_id": str(user.id)})
    if prefs is None:
        prefs = UserPreference(user_id=str(user.id))
        await prefs.insert()
    return prefs


@router.get("/preferences", response_model=UserPreferenceResponse)
async def get_preferences(user: User = Depends(get_current_user)):
    """Return the current user's briefing preferences."""
    prefs = await _get_or_create_preferences(user)
    return UserPreferenceResponse(
        user_id=prefs.user_id,
        digest_mode=prefs.digest_mode,
        digest_schedule=prefs.digest_schedule,
        digest_timezone=prefs.digest_timezone,
        alert_keywords=prefs.alert_keywords,
        personalization_enabled=prefs.personalization_enabled,
        created_at=str(prefs.created_at) if prefs.created_at else None,
        updated_at=str(prefs.updated_at) if prefs.updated_at else None,
    )


@router.put("/preferences", response_model=UserPreferenceResponse)
async def upsert_preferences(
    payload: UserPreferenceUpdate,
    user: User = Depends(get_current_user),
):
    """Create or update the current user's briefing preferences."""
    prefs = await _get_or_create_preferences(user)

    if payload.digest_mode is not None:
        prefs.digest_mode = payload.digest_mode
    if payload.digest_schedule is not None:
        prefs.digest_schedule = payload.digest_schedule
    if payload.digest_timezone is not None:
        prefs.digest_timezone = payload.digest_timezone
    if payload.alert_keywords is not None:
        prefs.alert_keywords = payload.alert_keywords
    if payload.personalization_enabled is not None:
        prefs.personalization_enabled = payload.personalization_enabled

    await prefs.save()
    return UserPreferenceResponse(
        user_id=prefs.user_id,
        digest_mode=prefs.digest_mode,
        digest_schedule=prefs.digest_schedule,
        digest_timezone=prefs.digest_timezone,
        alert_keywords=prefs.alert_keywords,
        personalization_enabled=prefs.personalization_enabled,
        created_at=str(prefs.created_at) if prefs.created_at else None,
        updated_at=str(prefs.updated_at) if prefs.updated_at else None,
    )


@router.delete("/preferences", status_code=204)
async def delete_preferences(user: User = Depends(get_current_user)):
    """Delete the current user's briefing preferences, restoring defaults."""
    prefs = await UserPreference.find_one({"user_id": str(user.id)})
    if not prefs:
        raise HTTPException(status_code=404, detail="Preferences not found")
    await prefs.delete()
