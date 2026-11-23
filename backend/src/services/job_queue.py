"""
#############################################################################
### Job queue file
###
### @file job_queue.py
### @author WorthJob team
### @date 2026
#############################################################################

Durable Postgres-backed investigation queue (ADR-0023, MCP plan phase M5).

* ``enqueue`` runs in the caller's transaction, so an investigation and its queue entry are
  committed together (no lost work between "created" and "scheduled").
* ``claim`` uses ``SELECT … FOR UPDATE SKIP LOCKED``: concurrent workers never take the same job.
* ``reclaim_stale`` re-queues jobs whose worker died (restart, crash, sleeping host): the
  investigation is reset and its partial results removed; after ``max_attempts`` it fails as
  ``INTERRUPTED`` so polling never waits forever.
"""

# Native imports
import uuid
from datetime import UTC, datetime, timedelta

# Third-party imports
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.resources.db.engine import get_sessionmaker
from src.resources.db.orm import (
    AlignmentAssessmentOrm,
    EvidenceOrm,
    FitAssessmentOrm,
    InvestigationJobOrm,
    InvestigationOrm,
    RiskReportOrm,
)

"""VARIABLES-----------------------------------------------------------"""
INTERRUPTED_MESSAGE = "The analysis was interrupted several times. Please try again."

"""METHODS-----------------------------------------------------------"""


async def enqueue(session: AsyncSession, investigation_id: uuid.UUID) -> None:
    """
    Queue an investigation (or re-queue it, e.g. after manual input) in the caller's transaction.

    Parameters:
        session (AsyncSession): The caller's session; the caller commits.
        investigation_id (uuid.UUID): Investigation to run.
    """
    statement = insert(InvestigationJobOrm).values(investigation_id=investigation_id)
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=[InvestigationJobOrm.investigation_id],
            set_={
                "status": "queued",
                "attempts": 0,
                "run_after": func.now(),
                "locked_by": None,
                "locked_at": None,
                "last_error_code": None,
            },
        )
    )


async def claim(worker_id: str, limit: int) -> list[uuid.UUID]:
    """
    Claim up to ``limit`` queued jobs for this worker.

    Returns:
        list[uuid.UUID]: Investigation ids now ``running`` and locked by ``worker_id``.
    """
    if limit <= 0:
        return []
    async with get_sessionmaker()() as session:
        ids = list(
            (
                await session.execute(
                    select(InvestigationJobOrm.investigation_id)
                    .where(
                        InvestigationJobOrm.status == "queued",
                        InvestigationJobOrm.run_after <= func.now(),
                    )
                    .order_by(InvestigationJobOrm.run_after)
                    .limit(limit)
                    .with_for_update(skip_locked=True)
                )
            ).scalars()
        )
        if ids:
            await session.execute(
                update(InvestigationJobOrm)
                .where(InvestigationJobOrm.investigation_id.in_(ids))
                .values(
                    status="running",
                    attempts=InvestigationJobOrm.attempts + 1,
                    locked_by=worker_id,
                    locked_at=func.now(),
                )
            )
        await session.commit()
    return ids


async def finish(investigation_id: uuid.UUID, error_code: str | None = None) -> None:
    """Mark a claimed job done (or failed with ``error_code``)."""
    async with get_sessionmaker()() as session:
        await session.execute(
            update(InvestigationJobOrm)
            .where(InvestigationJobOrm.investigation_id == investigation_id)
            .values(
                status="failed" if error_code else "done",
                last_error_code=error_code,
                locked_by=None,
                locked_at=None,
            )
        )
        await session.commit()


async def reclaim_stale(older_than_seconds: float, max_attempts: int) -> tuple[int, int]:
    """
    Recover jobs whose worker stopped: re-queue them, or fail them after ``max_attempts``.

    Returns:
        tuple[int, int]: (re-queued, failed) counts.
    """
    cutoff = datetime.now(UTC) - timedelta(seconds=older_than_seconds)
    requeued = failed = 0
    async with get_sessionmaker()() as session:
        stale = list(
            (
                await session.execute(
                    select(InvestigationJobOrm)
                    .where(
                        InvestigationJobOrm.status == "running",
                        InvestigationJobOrm.locked_at < cutoff,
                    )
                    .with_for_update(skip_locked=True)
                )
            ).scalars()
        )
        for job in stale:
            job.locked_by = None
            job.locked_at = None
            if job.attempts >= max_attempts:
                job.status = "failed"
                job.last_error_code = "INTERRUPTED"
                await session.execute(
                    update(InvestigationOrm)
                    .where(InvestigationOrm.id == job.investigation_id)
                    .values(
                        status="failed",
                        stage=None,
                        error_code="INTERRUPTED",
                        error_message_public=INTERRUPTED_MESSAGE,
                    )
                )
                failed += 1
                continue
            for model in (EvidenceOrm, RiskReportOrm, FitAssessmentOrm, AlignmentAssessmentOrm):
                await session.execute(
                    delete(model).where(model.investigation_id == job.investigation_id)
                )
            await session.execute(
                update(InvestigationOrm)
                .where(InvestigationOrm.id == job.investigation_id)
                .values(status="queued", stage=None, progress_pct=0, error_code=None)
            )
            job.status = "queued"
            job.run_after = datetime.now(UTC)
            requeued += 1
        await session.commit()
    return requeued, failed


async def pending_count() -> int:
    """Jobs queued or running (tests, health)."""
    async with get_sessionmaker()() as session:
        return int(
            await session.scalar(
                select(func.count()).where(InvestigationJobOrm.status.in_(("queued", "running")))
            )
            or 0
        )


async def queue_health(stall_after_seconds: float) -> str:
    """
    Worker health as seen from the queue: ``ok``, or ``stalled`` when a job has waited longer than
    ``stall_after_seconds`` (no worker is claiming jobs). ``unavailable`` if the check fails.
    """
    try:
        async with get_sessionmaker()() as session:
            oldest = await session.scalar(
                select(func.min(InvestigationJobOrm.run_after)).where(
                    InvestigationJobOrm.status == "queued"
                )
            )
    except Exception:  # pylint: disable=broad-exception-caught
        return "unavailable"
    if oldest is not None and (datetime.now(UTC) - oldest).total_seconds() > stall_after_seconds:
        return "stalled"
    return "ok"
