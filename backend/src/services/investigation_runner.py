"""
#############################################################################
### Investigation runner file
###
### @file investigation_runner.py
### @author WorthJob team
### @date 2026
#############################################################################

In-process background execution of investigations (ADR-003).

* ``schedule`` starts the pipeline as an asyncio task and returns immediately.
* A semaphore caps parallel runs (``MAX_CONCURRENT_INVESTIGATIONS``).
* Each run has a hard timeout (``INVESTIGATION_TIMEOUT_SECONDS``).
* Failures become ``failed`` investigations with a safe public message;
  internals are only logged.
* On startup, investigations left running by a previous process are marked
  ``failed`` / ``INTERRUPTED`` so polling never waits forever.

Limits: runs live in the API process (a restart interrupts them). The upgrade
path is an ``arq`` worker on the optional Redis.
"""

# Native imports
import asyncio
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Optional

# Other files imports
from src.core_specs.configuration.settings import get_settings
from src.resources.db.engine import get_sessionmaker
from src.resources.db.repositories.investigation_repository import PipelineRepository
from src.services import investigation_pipeline
from src.utils.custom_logger import log_handler

"""VARIABLES-----------------------------------------------------------"""
PipelineFn = Callable[[uuid.UUID], Awaitable[None]]
FAILURE_MESSAGES = {
    "TIMEOUT": "The analysis took too long. Please try again.",
    "PIPELINE_ERROR": "Something went wrong while analysing this job. Please try again.",
}


class InvestigationRunner:
    """
    Schedules investigations on the running event loop.

    Parameters:
        max_concurrent (int): Maximum investigations running at once.
        timeout_seconds (float): Hard limit per investigation.
        pipeline (PipelineFn): Coroutine function that runs one investigation.
    """

    def __init__(self, max_concurrent: int, timeout_seconds: float, pipeline: PipelineFn):
        self._semaphore = asyncio.Semaphore(max_concurrent)
        self._timeout = timeout_seconds
        self._pipeline = pipeline
        self._tasks: set[asyncio.Task] = set()

    @property
    def active(self) -> int:
        """Number of scheduled or running investigations."""
        return len(self._tasks)

    def schedule(self, investigation_id: uuid.UUID) -> asyncio.Task:
        """Start an investigation in the background and return its task."""
        task = asyncio.get_running_loop().create_task(
            self._run(investigation_id), name=f"investigation-{investigation_id}"
        )
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    async def _run(self, investigation_id: uuid.UUID) -> None:
        async with self._semaphore:
            try:
                async with asyncio.timeout(self._timeout):
                    await self._pipeline(investigation_id)
            except TimeoutError:
                log_handler.warning("Investigation %s timed out", investigation_id)
                await self._fail(investigation_id, "TIMEOUT")
            except Exception as exc:  # pylint: disable=broad-exception-caught
                log_handler.error(
                    "Investigation %s failed: %s",
                    investigation_id,
                    type(exc).__name__,
                    exc_info=exc,
                )
                await self._fail(investigation_id, "PIPELINE_ERROR")

    @staticmethod
    async def _fail(investigation_id: uuid.UUID, code: str) -> None:
        sessionmaker = get_sessionmaker()
        if sessionmaker is None:
            return
        try:
            async with sessionmaker() as session:
                await PipelineRepository(session).mark_failed(
                    investigation_id, code, FAILURE_MESSAGES[code]
                )
        except Exception as exc:  # pylint: disable=broad-exception-caught
            log_handler.error("Could not mark investigation %s failed: %s", investigation_id, exc)

    async def wait_idle(self) -> None:
        """Wait until every scheduled investigation has finished (tests, shutdown)."""
        while self._tasks:
            await asyncio.gather(*list(self._tasks), return_exceptions=True)

    async def shutdown(self) -> None:
        """Cancel running investigations; they are recovered as INTERRUPTED on next start."""
        for task in list(self._tasks):
            task.cancel()
        await asyncio.gather(*list(self._tasks), return_exceptions=True)


"""SINGLETON-----------------------------------------------------------"""
_runner: Optional[InvestigationRunner] = None


def get_runner() -> InvestigationRunner:
    """Return the process-wide runner (created on first use from settings)."""
    global _runner  # pylint: disable=global-statement
    if _runner is None:
        settings = get_settings()
        _runner = InvestigationRunner(
            max_concurrent=settings.max_concurrent_investigations,
            timeout_seconds=settings.investigation_timeout_seconds,
            pipeline=investigation_pipeline.run,
        )
    return _runner


def reset_runner() -> None:
    """Forget the runner (tests create a fresh one per event loop)."""
    global _runner  # pylint: disable=global-statement
    _runner = None


async def recover_interrupted_investigations() -> int:
    """
    Mark investigations left non-terminal by a previous process as failed.

    Returns:
        int: Number of recovered investigations (0 when the database is not configured).
    """
    sessionmaker = get_sessionmaker()
    if sessionmaker is None:
        return 0
    async with sessionmaker() as session:
        count = await PipelineRepository(session).recover_interrupted(before=datetime.now(UTC))
    if count:
        log_handler.warning("Marked %d interrupted investigation(s) as failed", count)
    return count
