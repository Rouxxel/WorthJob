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

With ``INVESTIGATION_QUEUE=postgres``, ``QueueRunner`` replaces the in-process scheduling with
the durable queue (``job_queue``, ADR-0023): ``prepare`` enqueues inside the caller's
transaction, a worker loop (in the API process with ``RUN_MODE=all``, or ``python worker.py``)
claims and runs jobs, and jobs of a stopped worker are re-queued instead of lost.
"""

# Native imports
import asyncio
import os
import socket
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Optional

# Other files imports
from src.core_specs.configuration.config_loader import config_loader
from src.core_specs.configuration.settings import get_settings
from src.resources.db.engine import get_sessionmaker
from src.resources.db.repositories.investigation_repository import PipelineRepository
from src.services import investigation_pipeline, job_queue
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

    async def prepare(self, session, investigation_id: uuid.UUID) -> None:
        """Hook called before the caller commits a new or re-queued investigation (no-op here)."""
        del session, investigation_id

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


class QueueRunner(InvestigationRunner):
    """
    Runs investigations from the durable Postgres queue (ADR-0023).

    Parameters:
        max_concurrent (int): Investigations this worker runs at once.
        timeout_seconds (float): Hard limit per investigation.
        pipeline (PipelineFn): Coroutine function that runs one investigation.
        worker_id (str): Identifies this worker in ``investigation_jobs.locked_by``.
    """

    def __init__(self, max_concurrent, timeout_seconds, pipeline, worker_id: str):
        super().__init__(max_concurrent, timeout_seconds, pipeline)
        self._max_concurrent = max_concurrent
        self._worker_id = worker_id
        self._wake = asyncio.Event()
        self._loop_task: Optional[asyncio.Task] = None

    async def prepare(self, session, investigation_id: uuid.UUID) -> None:
        """Enqueue in the caller's transaction (committed together with the investigation)."""
        await job_queue.enqueue(session, investigation_id)

    def schedule(self, investigation_id: uuid.UUID) -> None:  # type: ignore[override]
        """Wake the local worker loop; the job itself is already queued by ``prepare``."""
        del investigation_id
        self._wake.set()

    def start_worker(self) -> None:
        """Start claiming and running queued jobs in this process."""
        if self._loop_task is None:
            self._loop_task = asyncio.get_running_loop().create_task(
                self._work(), name=f"worker-{self._worker_id}"
            )

    async def _work(self) -> None:
        cfg = config_loader["queue"]
        stale_after = self._timeout + float(cfg["stale_grace_seconds"])
        next_reclaim = 0.0
        log_handler.info("Investigation worker %s started", self._worker_id)
        while True:
            try:
                now = asyncio.get_running_loop().time()
                if now >= next_reclaim:
                    requeued, failed = await job_queue.reclaim_stale(
                        stale_after, int(cfg["max_attempts"])
                    )
                    if requeued or failed:
                        log_handler.warning(
                            "Reclaimed jobs: %d re-queued, %d failed", requeued, failed
                        )
                    next_reclaim = now + float(cfg["reclaim_interval_seconds"])
                for investigation_id in await job_queue.claim(
                    self._worker_id, self._max_concurrent - len(self._tasks)
                ):
                    task = asyncio.get_running_loop().create_task(
                        self._run_job(investigation_id), name=f"investigation-{investigation_id}"
                    )
                    self._tasks.add(task)
                    task.add_done_callback(self._tasks.discard)
            except Exception as exc:  # pylint: disable=broad-exception-caught
                # CancelledError is not an Exception, so shutdown still stops the loop
                log_handler.error("Worker loop error: %s", type(exc).__name__)
            self._wake.clear()
            try:
                await asyncio.wait_for(self._wake.wait(), float(cfg["poll_interval_seconds"]))
            except TimeoutError:
                pass

    async def _run_job(self, investigation_id: uuid.UUID) -> None:
        await self._run(investigation_id)
        await job_queue.finish(investigation_id)
        self._wake.set()

    async def wait_idle(self, timeout: float = 120) -> None:
        """Wait until the queue is empty and local runs are done (tests)."""
        deadline = asyncio.get_running_loop().time() + timeout
        while asyncio.get_running_loop().time() < deadline:
            await super().wait_idle()
            if not await job_queue.pending_count() and not self._tasks:
                return
            self._wake.set()
            await asyncio.sleep(0.1)

    async def shutdown(self) -> None:
        """Stop the loop; jobs still running are re-queued by the next worker (stale reclaim)."""
        if self._loop_task is not None:
            self._loop_task.cancel()
            await asyncio.gather(self._loop_task, return_exceptions=True)
            self._loop_task = None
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
        kwargs = {
            "max_concurrent": settings.max_concurrent_investigations,
            "timeout_seconds": settings.investigation_timeout_seconds,
            "pipeline": investigation_pipeline.run,
        }
        _runner = (
            QueueRunner(**kwargs, worker_id=f"{socket.gethostname()}-{os.getpid()}")
            if settings.investigation_queue == "postgres"
            else InvestigationRunner(**kwargs)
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
