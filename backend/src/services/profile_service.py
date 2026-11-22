"""
#############################################################################
### Profile service file
###
### @file profile_service.py
### @author WorthJob team
### @date 2026
#############################################################################

Career profile: user profile, candidate profile and preferences (PRD §5.2, §7, §8).

* Saved preferences are **never modified automatically** (PRD §7.4); only an
  explicit ``PUT /profile/preferences`` changes them.
* Every change bumps a ``version``; investigations keep the snapshot they were
  created with (PRD §5.3).
* ``preferences_completed`` is emitted the first time every core
  questionnaire section has an answer.
"""

# Native imports
from datetime import UTC, datetime
from typing import Optional

# Third-party imports
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.models.profile_models import Completeness, Preferences, ProfileResponse, ProfileUpdate
from src.resources.db.orm import CandidateProfileOrm, UserOrm, UserPreferencesOrm, UserProfileOrm
from src.services import analytics_service, cv_service


async def _one(session: AsyncSession, model, user_id):
    result = await session.execute(
        select(model).where(model.user_id == user_id).order_by(model.created_at.desc()).limit(1)
    )
    return result.scalar_one_or_none()


async def get_profile(session: AsyncSession, user: UserOrm) -> ProfileResponse:
    """Combined profile view with completeness indicators."""
    profile: Optional[UserProfileOrm] = await _one(session, UserProfileOrm, user.id)
    candidate: Optional[CandidateProfileOrm] = await _one(session, CandidateProfileOrm, user.id)
    preferences: Optional[UserPreferencesOrm] = await _one(session, UserPreferencesOrm, user.id)
    cv = await cv_service.active_cv(session, user.id)
    has_cv = cv is not None and cv.status == "parsed"
    reviewed = bool(candidate and candidate.user_reviewed_at)
    completed = bool(preferences and preferences.completed_at)
    return ProfileResponse(
        display_name=profile.display_name if profile else None,
        career_goals=profile.career_goals if profile else None,
        candidate_profile=candidate.data if candidate else None,
        candidate_profile_version=candidate.version if candidate else None,
        candidate_profile_reviewed_at=candidate.user_reviewed_at if candidate else None,
        preferences=preferences.data if preferences else None,
        preferences_version=preferences.version if preferences else None,
        cv=cv_service.to_status(cv) if cv else None,
        completeness=Completeness(
            has_cv=has_cv,
            profile_reviewed=reviewed,
            preferences_completed=completed,
            percent=(40 if has_cv else 0) + (20 if reviewed else 0) + (40 if completed else 0),
        ),
    )


async def update_profile(
    session: AsyncSession, user: UserOrm, payload: ProfileUpdate
) -> ProfileResponse:
    """Apply the user's edits to their profile and (reviewed) candidate profile."""
    now = datetime.now(UTC)
    fields = payload.model_fields_set
    if fields & {"display_name", "career_goals"}:
        profile = await _one(session, UserProfileOrm, user.id)
        if profile is None:
            profile = UserProfileOrm(user_id=user.id)
            session.add(profile)
        if "display_name" in fields:
            profile.display_name = payload.display_name
        if "career_goals" in fields:
            profile.career_goals = payload.career_goals
        profile.profile_updated_at = now
    if payload.candidate_profile is not None:
        data = payload.candidate_profile.model_dump(mode="json")
        candidate = await _one(session, CandidateProfileOrm, user.id)
        if candidate is None:
            session.add(
                CandidateProfileOrm(user_id=user.id, data=data, version=1, user_reviewed_at=now)
            )
        else:
            candidate.data = data
            candidate.version += 1
            candidate.user_reviewed_at = now
    await session.commit()
    return await get_profile(session, user)


async def update_preferences(
    session: AsyncSession, user: UserOrm, preferences: Preferences
) -> ProfileResponse:
    """Replace the saved preferences (explicit user action only)."""
    data = preferences.model_dump(mode="json")
    row = await _one(session, UserPreferencesOrm, user.id)
    first_completion = False
    if row is None:
        row = UserPreferencesOrm(user_id=user.id, data=data, version=1)
        session.add(row)
    else:
        row.data = data
        row.version += 1
    if preferences.core_sections_completed() and row.completed_at is None:
        row.completed_at = datetime.now(UTC)
        first_completion = True
    await session.commit()
    if first_completion:
        await analytics_service.track(
            "preferences_completed", user_id=user.id, is_test=user.is_test_account
        )
    return await get_profile(session, user)
