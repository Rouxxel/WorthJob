"""
#############################################################################
### Investigation repositories file
###
### @file investigation_repository.py
### @author WorthJob team
### @date 2026
#############################################################################

Data access for jobs, investigations and profile snapshots.

* ``InvestigationRepository`` is user-scoped (requests from the extension).
* ``PipelineRepository`` is system-level (the background runner updates
  progress by investigation id; it never serves user requests).
"""

# Native imports
import uuid
from datetime import datetime
from typing import Any, Optional

# Third-party imports
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.models.investigation_models import TERMINAL_STATUSES
from src.resources.db.orm import (
    CandidateProfileOrm,
    InvestigationOrm,
    JobOrm,
    UserPreferencesOrm,
    UserProfileOrm,
)
from src.resources.db.repositories.scoped_repository import UserScopedRepository
from src.services.retrieval.url_normalization import NormalizedJobUrl


class JobRepository:
    """Shared job rows, unique by ``normalized_url``."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_or_create(self, url: NormalizedJobUrl) -> JobOrm:
        """
        Return the job for a normalized URL, inserting it if it doesn't exist (race-safe).

        Parameters:
            url (NormalizedJobUrl): Validated URL.

        Returns:
            JobOrm: The shared job row.
        """
        statement = (
            insert(JobOrm)
            .values(normalized_url=url.normalized_url, source_url=url.source_url, domain=url.domain)
            .on_conflict_do_nothing(index_elements=["normalized_url"])
        )
        await self.session.execute(statement)
        result = await self.session.execute(
            select(JobOrm).where(JobOrm.normalized_url == url.normalized_url)
        )
        return result.scalar_one()

    async def get(self, job_id: uuid.UUID) -> Optional[JobOrm]:
        """Fetch a job by id."""
        return await self.session.get(JobOrm, job_id)


class InvestigationRepository(UserScopedRepository[InvestigationOrm]):
    """One user's investigations (soft-deleted ones are invisible)."""

    model = InvestigationOrm

    def _scoped(self):
        return super()._scoped().where(InvestigationOrm.deleted_at.is_(None))

    async def count_created_since(self, since: datetime, source: str = "extension") -> int:
        """Investigations the user started since ``since`` from ``source`` (per-source quotas)."""
        statement = select(func.count()).where(
            InvestigationOrm.user_id == self.user_id,
            InvestigationOrm.created_at >= since,
            InvestigationOrm.source == source,
        )
        return int((await self.session.execute(statement)).scalar_one())

    async def count_running(self, source: str) -> int:
        """Investigations from ``source`` that haven't reached a terminal status (concurrency)."""
        statement = select(func.count()).where(
            InvestigationOrm.user_id == self.user_id,
            InvestigationOrm.source == source,
            InvestigationOrm.status.not_in(TERMINAL_STATUSES),
        )
        return int((await self.session.execute(statement)).scalar_one())


class SnapshotRepository:
    """Reads the profile data frozen into a new investigation (PRD §5.3)."""

    def __init__(self, session: AsyncSession, user_id: uuid.UUID):
        self.session = session
        self.user_id = user_id

    async def capture(self) -> tuple[Optional[dict[str, Any]], Optional[dict[str, Any]]]:
        """
        Copy the user's current candidate profile and preferences.

        Returns:
            tuple: ``(candidate_profile_snapshot, preferences_snapshot)``; each is None
            when the user has no such data yet.
        """
        profile = await self.session.execute(
            select(CandidateProfileOrm)
            .where(CandidateProfileOrm.user_id == self.user_id)
            .order_by(CandidateProfileOrm.created_at.desc())
            .limit(1)
        )
        preferences = await self.session.execute(
            select(UserPreferencesOrm).where(UserPreferencesOrm.user_id == self.user_id)
        )
        profile_row = profile.scalar_one_or_none()
        preferences_row = preferences.scalar_one_or_none()
        candidate_snapshot = (
            {"version": profile_row.version, "data": dict(profile_row.data)}
            if profile_row
            else None
        )
        profile_row = (
            await self.session.execute(
                select(UserProfileOrm).where(UserProfileOrm.user_id == self.user_id)
            )
        ).scalar_one_or_none()
        # Career goals travel with the preferences: the Alignment Engine compares the role
        # with the user's intent (PRD §7.2)
        preferences_snapshot = (
            {
                "version": preferences_row.version,
                "data": dict(preferences_row.data),
                "career_goals": profile_row.career_goals if profile_row else None,
            }
            if preferences_row
            else None
        )
        return candidate_snapshot, preferences_snapshot


class PipelineRepository:
    """System-level investigation updates used by the background runner."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get(self, investigation_id: uuid.UUID) -> Optional[InvestigationOrm]:
        """Fetch an investigation by id (no user scoping; runner only)."""
        return await self.session.get(InvestigationOrm, investigation_id)

    async def set_progress(
        self, investigation_id: uuid.UUID, status: str, progress_pct: int, **values: Any
    ) -> None:
        """Update status, stage (defaults to the status), progress and extra columns; commit."""
        values.setdefault("stage", status)
        await self.session.execute(
            update(InvestigationOrm)
            .where(InvestigationOrm.id == investigation_id)
            .values(status=status, progress_pct=progress_pct, **values)
        )
        await self.session.commit()

    async def mark_failed(self, investigation_id: uuid.UUID, code: str, message: str) -> None:
        """Move a non-terminal investigation to ``failed`` with a public message."""
        await self.session.execute(
            update(InvestigationOrm)
            .where(
                InvestigationOrm.id == investigation_id,
                InvestigationOrm.status.not_in(TERMINAL_STATUSES),
            )
            .values(status="failed", stage=None, error_code=code, error_message_public=message)
        )
        await self.session.commit()

    async def recover_interrupted(self, before: datetime) -> int:
        """
        Fail investigations left running by a previous process (startup recovery).

        Parameters:
            before (datetime): Only rows last updated before this time are affected.

        Returns:
            int: Number of investigations marked ``failed`` / ``INTERRUPTED``.
        """
        result = await self.session.execute(
            update(InvestigationOrm)
            .where(
                InvestigationOrm.status.not_in(TERMINAL_STATUSES),
                InvestigationOrm.updated_at < before,
            )
            .values(
                status="failed",
                stage=None,
                error_code="INTERRUPTED",
                error_message_public=(
                    "The analysis was interrupted because the server restarted. Please try again."
                ),
            )
        )
        await self.session.commit()
        return result.rowcount or 0
