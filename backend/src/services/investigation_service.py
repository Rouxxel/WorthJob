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
* A daily per-user quota (the account's plan, ``config_file.json → plans``) caps expensive
  analysis on top of the per-user rate limit (PRD §17).
* Another user's investigation is indistinguishable from a missing one (404).
"""

# Native imports
import uuid
from typing import Optional

# Third-party imports
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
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
from src.services import byok_service, evidence_report_service, mcp_quota_service, plan_service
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
    await plan_service.check_can_analyze(session, user)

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
        engine_versions={
            "plan": plan_service.effective_plan_id(user),
            "features": plan_service.features_for(user),
        },
    )
    await runner.prepare(session, investigation.id)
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


async def start_evidence(  # pylint: disable=too-many-arguments
    session: AsyncSession,
    user: UserOrm,
    *,
    url: str,
    description_text: Optional[str],
    api_key_id: Optional[uuid.UUID],
    runner: InvestigationRunner,
    llm: Optional["byok_service.LLMConfig"] = None,
) -> tuple[InvestigationOrm, bool]:
    """
    Create an evidence-mode investigation for the public API / MCP (ADR-0019, ADR-0021).

    No profile snapshots (ADR-0024), separate MCP quota, and a recent completed result for the
    same job is reused at no cost when no description is supplied.

    Parameters:
        session (AsyncSession): Open session (committed here).
        user (UserOrm): The API key's owner.
        url (str): Job advertisement URL.
        description_text (str | None): The advert text, if the caller already has it.
        api_key_id (uuid.UUID | None): The key that made the request.
        runner (InvestigationRunner): Background runner.

    Returns:
        tuple[InvestigationOrm, bool]: The investigation and whether it was reused (0 units).

    Raises:
        AppError: 400 ``URL_INVALID`` / ``URL_BLOCKED`` / ``RETRIEVAL_MANUAL_ONLY``,
            403 ``MCP_PLAN_REQUIRED``, 429 ``MCP_QUOTA_EXCEEDED`` / ``MCP_CONCURRENCY_LIMIT``.
    """
    normalized = normalize_job_url(url)
    try:
        check_url_shape(normalized.normalized_url)
    except UrlBlockedError:
        raise AppError(
            400,
            "URL_BLOCKED",
            "This address can't be analysed (local or private network, or a non-standard port).",
        ) from None
    description = (description_text or "").strip() or None
    if description is None and is_manual_only(normalized.normalized_url):
        raise AppError(
            400,
            "RETRIEVAL_MANUAL_ONLY",
            "This site's terms don't allow automatic reading of its job pages. Send the job "
            "description as text instead.",
        )
    job = await JobRepository(session).get_or_create(normalized)
    if description is None and llm is None:
        reusable = await evidence_report_service.find_reusable(session, user.id, job.id)
        if reusable is not None:
            await analytics_service.track(
                "api_investigation_reused",
                user_id=user.id,
                is_test=user.is_test_account,
                properties={"source": "api"},
            )
            return reusable, True
    await mcp_quota_service.check_can_investigate(session, user)
    investigation = await InvestigationRepository(session, user.id).add(
        job_id=job.id,
        status="queued",
        progress_pct=0,
        source="api",
        analysis_mode="full" if llm else "evidence",
        api_key_id=api_key_id,
        manual_job_description=description,
        engine_versions={
            "plan": plan_service.effective_plan_id(user),
            "features": ["trust"],
            "mode": "full_byok" if llm else "evidence",
        },
    )
    await runner.prepare(session, investigation.id)
    await session.commit()
    if llm is not None:
        byok_service.hold(investigation.id, llm)  # in memory only, never stored
    runner.schedule(investigation.id)
    await analytics_service.track(
        "job_scan_started",
        user_id=user.id,
        is_test=user.is_test_account,
        properties={
            "domain": normalized.domain,
            "source": "api",
            "mode": "full_byok" if llm else "evidence",
        },
    )
    return investigation, False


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
    await runner.prepare(session, investigation.id)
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
