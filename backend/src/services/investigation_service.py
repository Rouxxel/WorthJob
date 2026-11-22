"""
#############################################################################
### Investigation service file
###
### @file investigation_service.py
### @author WorthJob team
### @date 2026
#############################################################################

Starting investigations, reporting their status and returning reports.

* URLs are normalized so the same advertisement maps to one shared job.
* Candidate-profile and preference **snapshots** are frozen into the
  investigation when it is created (PRD §5.3).
* A daily per-user quota (``ANALYZE_DAILY_QUOTA_PER_USER``) caps expensive
  analysis on top of the per-user rate limit (PRD §17).
* Another user's investigation is indistinguishable from a missing one (404).
"""

# Native imports
import uuid
from datetime import UTC, datetime

# Third-party imports
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.core_specs.configuration.settings import get_settings
from src.models.investigation_models import (
    InvestigationCreate,
    InvestigationCreated,
    InvestigationStatusResponse,
    ManualInputRequest,
)
from src.models.report_models import ReportResponse
from src.resources.db.orm import (
    AlignmentAssessmentOrm,
    EvidenceOrm,
    FitAssessmentOrm,
    InvestigationOrm,
    RiskReportOrm,
    UserOrm,
)
from src.resources.db.repositories.investigation_repository import (
    InvestigationRepository,
    JobRepository,
    SnapshotRepository,
)
from src.services.investigation_pipeline import is_manual_only
from src.services import analytics_service, report_service
from src.services.investigation_pipeline import STAGE_LABELS
from src.services.investigation_runner import InvestigationRunner
from src.services.retrieval.url_guard import UrlBlockedError, check_url_shape
from src.services.retrieval.url_normalization import normalize_job_url
from src.utils.errors import AppError


def _not_found() -> AppError:
    return AppError(404, "INVESTIGATION_NOT_FOUND", "This investigation doesn't exist.")


async def _owned(
    session: AsyncSession, user: UserOrm, investigation_id: uuid.UUID
) -> InvestigationOrm:
    investigation = await InvestigationRepository(session, user.id).get(investigation_id)
    if investigation is None:
        raise _not_found()
    return investigation


async def start(
    session: AsyncSession,
    user: UserOrm,
    payload: InvestigationCreate,
    runner: InvestigationRunner,
) -> InvestigationCreated:
    """
    Create an investigation and schedule it.

    Parameters:
        session (AsyncSession): Open session (committed here).
        user (UserOrm): The requesting user.
        payload (InvestigationCreate): URL and optional pasted description.
        runner (InvestigationRunner): Background runner.

    Returns:
        InvestigationCreated: The new investigation id and its ``queued`` status.

    Raises:
        AppError: 400 ``URL_INVALID`` / ``URL_BLOCKED``, 429 ``ANALYZE_QUOTA_EXCEEDED``.
    """
    url = normalize_job_url(payload.url)
    try:
        check_url_shape(url.normalized_url)
    except UrlBlockedError:
        raise AppError(
            400,
            "URL_BLOCKED",
            "This address can't be analysed (local or private network, or a non-standard port).",
        ) from None
    investigations = InvestigationRepository(session, user.id)
    start_of_day = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    if (
        await investigations.count_created_since(start_of_day)
        >= get_settings().analyze_daily_quota_per_user
    ):
        raise AppError(
            429,
            "ANALYZE_QUOTA_EXCEEDED",
            "You've reached today's analysis limit. Please try again tomorrow.",
        )

    if payload.description_source == "page" and is_manual_only(url.normalized_url):
        raise AppError(
            400,
            "PAGE_CAPTURE_NOT_ALLOWED",
            "This site's terms don't allow reading its pages with extensions. "
            "Copy the job description and paste it instead.",
        )
    job = await JobRepository(session).get_or_create(url)
    candidate_snapshot, preferences_snapshot = await SnapshotRepository(session, user.id).capture()
    description = (payload.job_description or "").strip() or None
    investigation = await investigations.add(
        job_id=job.id,
        status="queued",
        progress_pct=0,
        candidate_profile_snapshot=candidate_snapshot,
        preferences_snapshot=preferences_snapshot,
        manual_job_description=description,
        extracted_job={"capture": "page"}
        if description and payload.description_source == "page"
        else None,
    )
    await session.commit()

    runner.schedule(investigation.id)
    await analytics_service.track(
        "job_scan_started",
        user_id=user.id,
        is_test=user.is_test_account,
        properties={
            "domain": url.domain,
            "has_manual_description": description is not None,
            "capture": payload.description_source if description else "url",
        },
    )
    return InvestigationCreated(investigation_id=investigation.id, status="queued")


async def submit_manual_input(
    session: AsyncSession,
    user: UserOrm,
    investigation_id: uuid.UUID,
    payload: ManualInputRequest,
    runner: InvestigationRunner,
) -> InvestigationCreated:
    """
    Resume an investigation that needs the pasted job description.

    Raises:
        AppError: 404 ``INVESTIGATION_NOT_FOUND``; 409 ``MANUAL_INPUT_NOT_EXPECTED``
            when the investigation isn't waiting for input.
    """
    investigation = await _owned(session, user, investigation_id)
    if investigation.status != "needs_manual_input":
        raise AppError(
            409, "MANUAL_INPUT_NOT_EXPECTED", "This investigation isn't waiting for a description."
        )
    description = payload.job_description.strip()
    if not description:
        raise AppError(400, "BAD_REQUEST", "Please paste the job description.")
    investigation.manual_job_description = description
    investigation.status = "queued"
    investigation.stage = None
    investigation.progress_pct = 0
    investigation.error_code = None
    investigation.error_message_public = None
    await session.commit()
    runner.schedule(investigation.id)
    return InvestigationCreated(investigation_id=investigation.id, status="queued")


async def get_status(
    session: AsyncSession, user: UserOrm, investigation_id: uuid.UUID
) -> InvestigationStatusResponse:
    """
    Current status of one of the user's investigations.

    Raises:
        AppError: 404 ``INVESTIGATION_NOT_FOUND``.
    """
    investigation = await _owned(session, user, investigation_id)
    return InvestigationStatusResponse(
        investigation_id=investigation.id,
        status=investigation.status,
        stage=investigation.stage,
        stage_label=STAGE_LABELS.get(investigation.status, investigation.status),
        progress_pct=investigation.progress_pct,
        report_id=investigation.id if investigation.status == "completed" else None,
        error_code=investigation.error_code,
        error_message_public=investigation.error_message_public,
        created_at=investigation.created_at,
        updated_at=investigation.updated_at,
    )


async def get_report(
    session: AsyncSession, user: UserOrm, investigation_id: uuid.UUID
) -> ReportResponse:
    """
    The report of a completed investigation.

    Raises:
        AppError: 404 ``INVESTIGATION_NOT_FOUND``; 409 ``REPORT_NOT_READY``.
    """
    investigation = await _owned(session, user, investigation_id)
    if investigation.status != "completed":
        raise AppError(409, "REPORT_NOT_READY", "This report isn't ready yet.")
    job = await JobRepository(session).get(investigation.job_id)
    evidence = (
        await session.execute(
            select(EvidenceOrm)
            .where(EvidenceOrm.investigation_id == investigation.id)
            .order_by(EvidenceOrm.position)
        )
    ).scalars()

    async def one(model):
        result = await session.execute(
            select(model).where(model.investigation_id == investigation.id)
        )
        return result.scalar_one_or_none()

    return report_service.build_report(
        investigation,
        job,
        list(evidence),
        await one(RiskReportOrm),
        await one(FitAssessmentOrm),
        await one(AlignmentAssessmentOrm),
    )
