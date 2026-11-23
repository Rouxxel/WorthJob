"""
#############################################################################
### Investigation worker file
###
### @file worker.py
### @author WorthJob team
### @date 2026
#############################################################################

Runs investigations from the durable Postgres queue (ADR-0023, MCP plan phase M5).

Start with ``python worker.py`` (same image and environment as the API) when the API runs with
``INVESTIGATION_QUEUE=postgres`` and ``RUN_MODE=api``. Several workers may run at once; each
claims jobs with ``SKIP LOCKED``. Stop with Ctrl+C / SIGTERM: jobs it was running are re-queued
by the next worker.
"""

# Native imports
import asyncio
import signal
import sys

# Other files imports
from src.core_specs.configuration.settings import get_settings
from src.resources.db.engine import dispose_engine, get_sessionmaker
from src.services.investigation_runner import QueueRunner, get_runner
from src.utils.custom_logger import log_handler

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


"""METHODS-----------------------------------------------------------"""


async def main() -> int:
    """Run the worker until a stop signal arrives."""
    settings = get_settings()
    if settings.investigation_queue != "postgres" or get_sessionmaker() is None:
        log_handler.error("worker.py needs INVESTIGATION_QUEUE=postgres and DATABASE_URL")
        return 2
    runner = get_runner()
    if not isinstance(runner, QueueRunner):
        return 2
    stop = asyncio.Event()
    for name in ("SIGINT", "SIGTERM"):
        try:
            asyncio.get_running_loop().add_signal_handler(getattr(signal, name), stop.set)
        except (NotImplementedError, AttributeError):
            pass  # Windows: Ctrl+C raises KeyboardInterrupt instead
    runner.start_worker()
    try:
        await stop.wait()
    finally:
        await runner.shutdown()
        await dispose_engine()
        log_handler.info("Investigation worker stopped")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()))
    except KeyboardInterrupt:
        sys.exit(0)
