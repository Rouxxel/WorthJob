"""
#############################################################################
### Public API service file
###
### @file public_api_service.py
### @author WorthJob team
### @date 2026
#############################################################################

Business logic of the public REST API v1 (MCP plan phase M3). The MCP tools (M4) call these
same functions (ADR-0017). Only investigations created through the API (``source = 'api'``) are
visible here; extension reports, with their profile snapshots, never are (ADR-0024).
"""

# Native imports
import asyncio
import time
import uuid
from typing import Optional

# Third-party imports
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.api_endpoints.api_key_auth import ApiCaller
from src.models.investigation_models import TERMINAL_STATUSES
from src.models.public_models import (
    CheckUrlResultV1,
    EvidenceListV1,
    EvidenceReportV1,
    InvestigationAcceptedV1,
    InvestigationRequestV1,
)
from src.resources.db.orm import InvestigationOrm, JobOrm
from src.services import byok_service, evidence_report_service, investigation_service
from src.services.investigation_pipeline import is_manual_only
from src.services.investigation_runner import InvestigationRunner
from src.services.retrieval.url_guard import UrlBlockedError, check_url_shape
from src.services.retrieval.url_normalization import normalize_job_url
from src.utils.errors import AppError

"""VARIABLES-----------------------------------------------------------"""
POLL_AFTER_MS = 5000
MAX_WAIT_SECONDS = 25
POLL_INTERVAL_SECONDS = 1.0

"""METHODS-----------------------------------------------------------"""


def _not_found() -> AppError:
    return AppError(404, "INVESTIGATION_NOT_FOUND", "This investigation doesn't exist.")


async def _owned(
    session: AsyncSession, caller: ApiCaller, investigation_id: uuid.UUID
) -> InvestigationOrm:
    investigation = await session.scalar(
        select(InvestigationOrm).where(
            InvestigationOrm.id == investigation_id,
            InvestigationOrm.user_id == caller.user.id,
            InvestigationOrm.source == "api",
            InvestigationOrm.deleted_at.is_(None),
        )
    )
    if investigation is None:
        raise _not_found()
    return investigation


async def create(
    session: AsyncSession,
    caller: ApiCaller,
    body: InvestigationRequestV1,
    runner: InvestigationRunner,
    llm_api_key: Optional[str] = None,
) -> tuple[InvestigationAcceptedV1, int]:
    """
    Start (or reuse) an evidence-mode investigation, or a full-mode one on the caller's own LLM
    key (``mode="full"``, key from the ``X-LLM-Api-Key`` header; M8).

    Returns:
        tuple[InvestigationAcceptedV1, int]: The response and its HTTP status (202 new, 200 reused).
    """
    llm = None
    if body.mode == "full":
        settings = body.llm
        if settings is None:
            raise AppError(400, "LLM_SETTINGS_INVALID", "mode=full needs llm.provider.")
        llm = byok_service.validate(
            settings.provider, llm_api_key, settings.model, settings.base_url
        )
    elif body.llm is not None:
        raise AppError(400, "LLM_SETTINGS_INVALID", "llm settings are only used with mode=full.")
    investigation, reused = await investigation_service.start_evidence(
        session,
        caller.user,
        url=body.url,
        description_text=body.description_text,
        api_key_id=caller.key.id if caller.key else None,
        runner=runner,
        llm=llm,
    )
    if reused:
        report = await evidence_report_service.load_evidence_report(session, investigation)
        return (
            InvestigationAcceptedV1(
                investigation_id=investigation.id,
                status=report.status,
                reused=True,
                units_charged=0,
                poll_after_ms=0,
                report=report,
            ),
            200,
        )
    return (
        InvestigationAcceptedV1(
            investigation_id=investigation.id,
            status="queued",
            reused=False,
            units_charged=1,
            poll_after_ms=POLL_AFTER_MS,
        ),
        202,
    )


async def get(
    session: AsyncSession,
    caller: ApiCaller,
    investigation_id: uuid.UUID,
    wait_seconds: int = 0,
    max_wait: int = MAX_WAIT_SECONDS,
) -> EvidenceReportV1:
    """
    The investigation's result; with ``wait_seconds`` > 0, waits (long-poll) until it finishes.

    Parameters:
        wait_seconds (int): Seconds to wait for a terminal status (capped at ``max_wait``).
        max_wait (int): 25 s for REST, 50 s for MCP tools.
    """
    investigation = await _owned(session, caller, investigation_id)
    deadline = time.monotonic() + max(0, min(wait_seconds, max_wait))
    while investigation.status not in TERMINAL_STATUSES and time.monotonic() < deadline:
        await asyncio.sleep(POLL_INTERVAL_SECONDS)
        await session.refresh(investigation)
    return await evidence_report_service.load_evidence_report(session, investigation)


async def evidence(
    session: AsyncSession, caller: ApiCaller, investigation_id: uuid.UUID
) -> EvidenceListV1:
    """Only the sources of an investigation (a smaller payload)."""
    report = await evidence_report_service.load_evidence_report(
        session, await _owned(session, caller, investigation_id)
    )
    return EvidenceListV1(
        investigation_id=report.investigation_id, status=report.status, evidence=report.evidence
    )


async def check_url(session: AsyncSession, caller: ApiCaller, url: str) -> CheckUrlResultV1:
    """A fast pre-check: valid, allowed, readable automatically, and already investigated?"""
    try:
        normalized = normalize_job_url(url)
    except AppError as error:
        return CheckUrlResultV1(
            url=url, allowed=False, code=error.error_code, message=error.message
        )
    base = {"url": url, "normalized_url": normalized.normalized_url, "domain": normalized.domain}
    try:
        check_url_shape(normalized.normalized_url)
    except UrlBlockedError:
        return CheckUrlResultV1(
            **base,
            allowed=False,
            code="URL_BLOCKED",
            message="This address can't be analysed: it points to a private or local network.",
        )
    if is_manual_only(normalized.normalized_url):
        return CheckUrlResultV1(
            **base,
            allowed=False,
            code="RETRIEVAL_MANUAL_ONLY",
            message="This site's terms don't allow automatic reading. Send the job text as "
            "description_text instead.",
        )
    job = await session.scalar(
        select(JobOrm).where(JobOrm.normalized_url == normalized.normalized_url)
    )
    cached = (
        await evidence_report_service.find_reusable(session, caller.user.id, job.id)
        if job
        else None
    )
    return CheckUrlResultV1(
        **base,
        allowed=True,
        message="This URL can be investigated."
        + (" A recent result is available at no cost." if cached else ""),
        cached_investigation_id=cached.id if cached else None,
    )
