"""
#############################################################################
### History, feedback, analytics and deletion service file
###
### @file history_service.py
### @author WorthJob team
### @date 2026
#############################################################################

Phase 9 (PRD §4.1 step 6, §16, §17, §18):

* Report history: paginated list and soft delete (purged later).
* Feedback: one answer per user and report (upsert), ``feedback_submitted``.
* Retention purge: soft-deleted reports after ``deleted_report_days`` (7) and
  failed investigations after ``failed_investigation_days`` (30). Hard-deleting
  an investigation cascades to its assessments, evidence, feedback and snapshots.
* Client analytics events (allowlisted, anonymous install id, PII scrubbed).
* Admin metrics (test accounts excluded by default).
* Account deletion: CV files in storage first, then the user row (everything
  else cascades).
"""

# Native imports
import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Optional

# Third-party imports
from sqlalchemy import and_, delete, distinct, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.core_specs.configuration.config_loader import config_loader
from src.resources.db.engine import get_sessionmaker
from src.resources.db.orm import (
    ApiKeyOrm,
    AlignmentAssessmentOrm,
    AnalyticsEventOrm,
    CvDocumentOrm,
    FitAssessmentOrm,
    InvestigationFeedbackOrm,
    InvestigationOrm,
    JobOrm,
    RiskReportOrm,
    UserOrm,
    UserPreferencesOrm,
)
from src.services import analytics_service
from src.services.storage.storage_provider import StorageError, get_storage
from src.utils.custom_logger import log_handler
from src.utils.errors import AppError


def _not_found() -> AppError:
    return AppError(404, "INVESTIGATION_NOT_FOUND", "This investigation doesn't exist.")


async def _owned(
    session: AsyncSession, user: UserOrm, investigation_id: uuid.UUID
) -> InvestigationOrm:
    result = await session.execute(
        select(InvestigationOrm).where(
            InvestigationOrm.id == investigation_id,
            InvestigationOrm.user_id == user.id,
            InvestigationOrm.deleted_at.is_(None),
        )
    )
    investigation = result.scalar_one_or_none()
    if investigation is None:
        raise _not_found()
    return investigation


# --- History -------------------------------------------------------------------------------------


async def list_reports(
    session: AsyncSession, user: UserOrm, limit: int, offset: int
) -> dict[str, Any]:
    """Newest first: label, scores, job title/company/domain, dates and status."""
    base = select(InvestigationOrm).where(
        InvestigationOrm.user_id == user.id, InvestigationOrm.deleted_at.is_(None)
    )
    total = (await session.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    rows = (
        await session.execute(
            select(
                InvestigationOrm,
                JobOrm,
                RiskReportOrm.trust_score,
                FitAssessmentOrm.fit_score,
                AlignmentAssessmentOrm.alignment_score,
            )
            .join(JobOrm, JobOrm.id == InvestigationOrm.job_id)
            .outerjoin(RiskReportOrm, RiskReportOrm.investigation_id == InvestigationOrm.id)
            .outerjoin(FitAssessmentOrm, FitAssessmentOrm.investigation_id == InvestigationOrm.id)
            .outerjoin(
                AlignmentAssessmentOrm,
                AlignmentAssessmentOrm.investigation_id == InvestigationOrm.id,
            )
            .where(InvestigationOrm.user_id == user.id, InvestigationOrm.deleted_at.is_(None))
            .order_by(InvestigationOrm.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
    ).all()
    items = []
    for investigation, job, trust, fit, alignment in rows:
        extracted = investigation.extracted_job or {}
        normalized = (investigation.analysis or {}).get("normalized_job") or {}
        items.append(
            {
                "investigation_id": investigation.id,
                "status": investigation.status,
                "label": investigation.recommendation_label,
                "overall_score": float(investigation.overall_score)
                if investigation.overall_score is not None
                else None,
                "confidence": investigation.confidence,
                "trust_score": trust,
                "fit_score": fit,
                "alignment_score": alignment,
                "title": normalized.get("title") or extracted.get("title") or job.title,
                "company": normalized.get("company") or extracted.get("company") or job.company,
                "domain": job.domain,
                "created_at": investigation.created_at,
                "completed_at": investigation.completed_at,
            }
        )
    return {"items": items, "total": total, "limit": limit, "offset": offset}


async def delete_report(session: AsyncSession, user: UserOrm, investigation_id: uuid.UUID) -> None:
    """Soft delete: hidden immediately, purged by the retention job."""
    investigation = await _owned(session, user, investigation_id)
    investigation.deleted_at = datetime.now(UTC)
    await session.commit()


# --- Feedback ------------------------------------------------------------------------------------


async def submit_feedback(
    session: AsyncSession, user: UserOrm, investigation_id: uuid.UUID, payload
) -> dict[str, Any]:
    """Create or replace the user's feedback on a completed report."""
    investigation = await _owned(session, user, investigation_id)
    if investigation.status != "completed":
        raise AppError(409, "REPORT_NOT_READY", "This report isn't ready yet.")
    existing = (
        await session.execute(
            select(InvestigationFeedbackOrm).where(
                InvestigationFeedbackOrm.investigation_id == investigation.id,
                InvestigationFeedbackOrm.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    row = existing or InvestigationFeedbackOrm(
        investigation_id=investigation.id, user_id=user.id, useful=payload.useful
    )
    row.useful = payload.useful
    row.changed_decision = payload.changed_decision
    row.inaccurate_finding = payload.inaccurate_finding
    row.finding_id = payload.finding_id
    row.comment = payload.comment
    if existing is None:
        session.add(row)
    await session.commit()
    await analytics_service.track(
        "feedback_submitted",
        user_id=user.id,
        is_test=user.is_test_account,
        properties={
            "useful": payload.useful,
            "changed_decision": payload.changed_decision,
            "inaccurate_finding": payload.inaccurate_finding,
            "updated": existing is not None,
        },
    )
    return {"investigation_id": investigation.id, "saved": True, "updated": existing is not None}


# --- Retention -----------------------------------------------------------------------------------


async def purge_expired(now: Optional[datetime] = None) -> int:
    """
    Hard-delete soft-deleted reports, old failed investigations and expired public API / MCP
    investigations (``api.retention_days``, ADR-0024).

    Returns:
        int: Number of investigations purged (0 without a database).
    """
    sessionmaker = get_sessionmaker()
    if sessionmaker is None:
        return 0
    cfg = config_loader["retention"]
    now = now or datetime.now(UTC)
    deleted_before = now - timedelta(days=cfg["deleted_report_days"])
    failed_before = now - timedelta(days=cfg["failed_investigation_days"])
    api_before = now - timedelta(days=int(config_loader["api"]["retention_days"]))
    async with sessionmaker() as session:
        result = await session.execute(
            delete(InvestigationOrm).where(
                or_(
                    InvestigationOrm.deleted_at < deleted_before,
                    and_(
                        InvestigationOrm.status == "failed",
                        InvestigationOrm.created_at < failed_before,
                    ),
                    and_(
                        InvestigationOrm.source == "api",
                        InvestigationOrm.created_at < api_before,
                    ),
                )
            )
        )
        await session.commit()
    count = result.rowcount or 0
    if count:
        log_handler.info("Retention purge removed %d investigation(s)", count)
    return count


# --- Client analytics ---------------------------------------------------------------------


async def track_client_event(user: Optional[UserOrm], payload) -> bool:
    """Record an allowlisted client event (anonymous when not signed in)."""
    if payload.event_name not in analytics_service.CLIENT_EVENT_NAMES:
        raise AppError(400, "UNKNOWN_EVENT", "This event name isn't accepted.")
    return await analytics_service.track(
        payload.event_name,
        user_id=user.id if user else None,
        is_test=bool(user and user.is_test_account),
        anonymous_install_id=payload.anonymous_install_id,
        properties=payload.properties,
    )


async def admin_metrics(  # pylint: disable=too-many-locals
    session: AsyncSession, include_test: bool, window_days: int
) -> dict[str, Any]:
    """Product metrics (PRD §18); test accounts and test events excluded unless requested."""
    since = datetime.now(UTC) - timedelta(days=window_days)
    users = select(UserOrm.id).where(UserOrm.deleted_at.is_(None))
    if not include_test:
        users = users.where(UserOrm.is_test_account.is_(False))
    user_ids = users.subquery()

    async def scalar(statement) -> int:
        return int((await session.execute(statement)).scalar_one() or 0)

    def events(name: str):
        statement = (
            select(func.count())
            .select_from(AnalyticsEventOrm)
            .where(AnalyticsEventOrm.event_name == name)
        )
        return statement if include_test else statement.where(AnalyticsEventOrm.is_test.is_(False))

    registered = await scalar(select(func.count()).select_from(user_ids))
    active = await scalar(
        select(func.count(distinct(AnalyticsEventOrm.user_id))).where(
            AnalyticsEventOrm.user_id.in_(select(user_ids.c.id)),
            AnalyticsEventOrm.occurred_at >= since,
        )
    )
    started = await scalar(
        select(func.count())
        .select_from(InvestigationOrm)
        .where(InvestigationOrm.user_id.in_(select(user_ids.c.id)))
    )
    completed = await scalar(
        select(func.count())
        .select_from(InvestigationOrm)
        .where(
            InvestigationOrm.user_id.in_(select(user_ids.c.id)),
            InvestigationOrm.status == "completed",
        )
    )
    cv_users = await scalar(
        select(func.count(distinct(CvDocumentOrm.user_id))).where(
            CvDocumentOrm.user_id.in_(select(user_ids.c.id))
        )
    )
    onboarded = await scalar(
        select(func.count())
        .select_from(UserPreferencesOrm)
        .where(
            UserPreferencesOrm.user_id.in_(select(user_ids.c.id)),
            UserPreferencesOrm.completed_at.is_not(None),
        )
    )
    scan_days = (
        select(
            InvestigationOrm.user_id,
            func.count(distinct(func.date(InvestigationOrm.created_at))).label("days"),
        )
        .where(InvestigationOrm.user_id.in_(select(user_ids.c.id)))
        .group_by(InvestigationOrm.user_id)
        .subquery()
    )
    returning = await scalar(
        select(func.count()).select_from(scan_days).where(scan_days.c.days >= 2)
    )
    feedback_total = await scalar(
        select(func.count())
        .select_from(InvestigationFeedbackOrm)
        .where(InvestigationFeedbackOrm.user_id.in_(select(user_ids.c.id)))
    )
    feedback_useful = await scalar(
        select(func.count())
        .select_from(InvestigationFeedbackOrm)
        .where(
            InvestigationFeedbackOrm.user_id.in_(select(user_ids.c.id)),
            InvestigationFeedbackOrm.useful.is_(True),
        )
    )
    api_in_window = (
        InvestigationOrm.source == "api",
        InvestigationOrm.created_at >= since,
        InvestigationOrm.user_id.in_(select(user_ids.c.id)),
    )
    api_created = await scalar(
        select(func.count()).select_from(InvestigationOrm).where(*api_in_window)
    )
    day = func.date(InvestigationOrm.created_at)
    units_per_day = [
        {"date": str(row.day), "units": int(row.units)}
        for row in await session.execute(
            select(day.label("day"), func.count().label("units"))
            .where(*api_in_window)
            .group_by(day)
            .order_by(day)
        )
    ]
    top_keys = [
        # Anonymised: a short hash of the key id, never the key, its prefix or its owner
        {
            "key": hashlib.sha256(str(row.api_key_id).encode()).hexdigest()[:10],
            "units": int(row.units),
        }
        for row in await session.execute(
            select(InvestigationOrm.api_key_id, func.count().label("units"))
            .where(*api_in_window, InvestigationOrm.api_key_id.is_not(None))
            .group_by(InvestigationOrm.api_key_id)
            .order_by(func.count().desc())
            .limit(5)
        )
    ]
    reused = await scalar(
        events("api_investigation_reused").where(AnalyticsEventOrm.occurred_at >= since)
    )
    return {
        "window_days": window_days,
        "include_test_accounts": include_test,
        "registered_users": registered,
        "active_users": active,
        "scans_started": started,
        "scans_completed": completed,
        "completion_rate": round(completed / started, 3) if started else None,
        "cv_uploads_users": cv_users,
        "onboarding_completion_rate": round(onboarded / registered, 3) if registered else None,
        "returning_users": returning,
        "shared_reports": await scalar(events("report_shared")),
        "reports_viewed": await scalar(events("report_viewed")),
        "extension_installs": await scalar(events("extension_installed")),
        "feedback_count": feedback_total,
        "usefulness_rate": round(feedback_useful / feedback_total, 3) if feedback_total else None,
        "mcp": {
            "mcp_plan_users": await scalar(
                select(func.count()).select_from(UserOrm).where(UserOrm.plan == "mcp")
            ),
            "active_api_keys": await scalar(
                select(func.count()).select_from(ApiKeyOrm).where(ApiKeyOrm.revoked_at.is_(None))
            ),
            "api_investigations": api_created,
            "units_per_day": units_per_day,
            "top_keys": top_keys,
            "reused_results": reused,
            "cache_hit_rate": round(reused / (reused + api_created), 3)
            if reused + api_created
            else None,
        },
    }


# --- Account deletion ---------------------------------------------------------------------


async def delete_account(session: AsyncSession, user: UserOrm) -> None:
    """
    Delete the account and all its data (GDPR art. 17).

    CV files are removed from storage first; if storage is unreachable nothing is
    deleted (503) so no orphaned files remain. The user row then cascades to
    profiles, CVs, preferences, investigations, assessments, evidence, feedback
    and analytics events.
    """
    keys = (
        (
            await session.execute(
                select(CvDocumentOrm.storage_key).where(CvDocumentOrm.user_id == user.id)
            )
        )
        .scalars()
        .all()
    )
    if keys:
        try:
            storage = get_storage()
            for key in keys:
                await storage.delete(key)
        except StorageError as exc:
            log_handler.error("Account deletion storage failure: %s", exc)
            raise AppError(
                503,
                "STORAGE_UNAVAILABLE",
                "Your data couldn't be deleted right now. Please try again later.",
            ) from None
    await session.execute(delete(UserOrm).where(UserOrm.id == user.id))
    await session.commit()
    log_handler.info("Account %s deleted (%d CV file(s))", user.id, len(keys))


async def purge_loop() -> None:
    """Run the retention purge now, then every ``purge_interval_hours`` (until cancelled)."""
    import asyncio  # pylint: disable=import-outside-toplevel

    while True:
        try:
            await purge_expired()
        except Exception as exc:  # pylint: disable=broad-exception-caught
            log_handler.warning("Retention purge failed: %s", type(exc).__name__)
        await asyncio.sleep(config_loader["retention"]["purge_interval_hours"] * 3600)
