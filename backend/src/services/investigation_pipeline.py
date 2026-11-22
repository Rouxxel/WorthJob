"""
#############################################################################
### Investigation pipeline file
###
### @file investigation_pipeline.py
### @author WorthJob team
### @date 2026
#############################################################################

Orchestrates one investigation through the PRD §14 stages (plan §4.2):

    queued -> fetching -> extracting -> researching -> analyzing -> scoring -> completed

Each stage records its status and progress in its own database session, so
polling always sees the latest state. Phase 2 is a **walking skeleton**: the
stage functions are stubs, and the result is a clearly labelled placeholder
report (``engine_versions.pipeline = "stub-..."``). Phases 3–8 replace the
stubs with retrieval, research and the three engines.
"""

# Native imports
import asyncio
import uuid
from datetime import UTC, datetime

# Other files imports
from src.core_specs.configuration.config_loader import config_loader
from src.resources.db.engine import get_sessionmaker
from src.resources.db.orm import UserOrm
from src.resources.db.repositories.investigation_repository import PipelineRepository
from src.services import analytics_service
from src.utils.custom_logger import log_handler

"""VARIABLES-----------------------------------------------------------"""
PIPELINE_VERSION = "stub-0.1"
# (status, progress when the stage starts)
STAGES: tuple[tuple[str, int], ...] = (
    ("fetching", 10),
    ("extracting", 30),
    ("researching", 50),
    ("analyzing", 70),
    ("scoring", 90),
)
STAGE_LABELS = {
    "queued": "Queued",
    "fetching": "Retrieving advertisement",
    "extracting": "Reading job details",
    "researching": "Researching employer and vacancy",
    "analyzing": "Evaluating trust, fit and alignment",
    "scoring": "Building your report",
    "completed": "Report ready",
    "needs_manual_input": "We couldn't read this page. Paste the job description.",
    "failed": "Analysis failed",
}


"""METHODS-----------------------------------------------------------"""


async def _stub_stage(_investigation_id: uuid.UUID, _stage: str) -> None:
    """Placeholder for real stage work (Phases 3–8); only paces the progress display."""
    delay = float(config_loader["investigations"]["stub_stage_delay_seconds"])
    if delay > 0:
        await asyncio.sleep(delay)


async def run(investigation_id: uuid.UUID) -> None:
    """
    Run one investigation to completion.

    Only investigations in ``queued`` are started, so a duplicate schedule is a no-op.
    Errors propagate to the runner, which marks the investigation as failed.

    Parameters:
        investigation_id (uuid.UUID): Investigation to run.
    """
    sessionmaker = get_sessionmaker()
    async with sessionmaker() as session:
        repo = PipelineRepository(session)
        investigation = await repo.get(investigation_id)
        if investigation is None or investigation.status != "queued":
            return
        user = await session.get(UserOrm, investigation.user_id)
        is_test = bool(user and user.is_test_account)
        user_id = investigation.user_id
        await repo.set_progress(investigation_id, "fetching", 10, started_at=datetime.now(UTC))

    for index, (status, progress) in enumerate(STAGES):
        if index > 0:
            async with sessionmaker() as session:
                await PipelineRepository(session).set_progress(investigation_id, status, progress)
        await _stub_stage(investigation_id, status)

    async with sessionmaker() as session:
        await PipelineRepository(session).set_progress(
            investigation_id,
            "completed",
            100,
            stage=None,
            completed_at=datetime.now(UTC),
            engine_versions={"pipeline": PIPELINE_VERSION},
        )
    log_handler.info("Investigation %s completed (placeholder pipeline)", investigation_id)
    await analytics_service.track(
        "job_scan_completed",
        user_id=user_id,
        is_test=is_test,
        properties={"pipeline": PIPELINE_VERSION},
    )
