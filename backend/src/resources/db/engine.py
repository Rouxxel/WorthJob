"""
#############################################################################
### Database engine file
###
### @file engine.py
### @author WorthJob team
### @date 2026
#############################################################################

Lazily created async SQLAlchemy engine for the Supabase PostgreSQL database.

* The URL comes from ``DATABASE_URL`` (normalized to ``postgresql+psycopg``
  with ``sslmode=require`` for remote hosts, see ``settings.py``).
* Every new connection sets ``search_path`` to the WorthJob schema, which also
  works through Supabase's session pooler.
* The pool is small on purpose: Supabase limits connections per plan.
"""

# Native imports
import asyncio
from typing import Optional

# Third-party imports
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

# Other files imports
from src.core_specs.configuration.settings import get_settings
from src.utils.custom_logger import log_handler

"""VARIABLES-----------------------------------------------------------"""
_engine: Optional[AsyncEngine] = None
_sessionmaker: Optional[async_sessionmaker[AsyncSession]] = None


"""METHODS-----------------------------------------------------------"""


def get_engine() -> Optional[AsyncEngine]:
    """
    Return the shared async engine, creating it on first use.

    Returns:
        AsyncEngine | None: The engine, or None when ``DATABASE_URL`` is not set.
    """
    global _engine, _sessionmaker  # pylint: disable=global-statement
    if _engine is not None:
        return _engine
    settings = get_settings()
    url = settings.sqlalchemy_database_url
    if url is None:
        return None
    _engine = create_async_engine(
        url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_pre_ping=True,
        pool_recycle=1800,
    )
    schema = settings.db_schema

    @event.listens_for(_engine.sync_engine, "connect")
    def _set_search_path(dbapi_connection, _record):  # pragma: no cover - runs on real connections
        cursor = dbapi_connection.cursor()
        cursor.execute(f'SET search_path TO "{schema}", public')
        cursor.close()
        dbapi_connection.commit()

    _sessionmaker = async_sessionmaker(_engine, expire_on_commit=False)
    return _engine


def get_sessionmaker() -> Optional[async_sessionmaker[AsyncSession]]:
    """
    Return the session factory bound to the shared engine.

    Returns:
        async_sessionmaker | None: Factory, or None when the database is not configured.
    """
    get_engine()
    return _sessionmaker


async def check_database(timeout_seconds: float) -> str:
    """
    Run a lightweight connectivity check for the health endpoint.

    Parameters:
        timeout_seconds (float): Maximum time to wait for the database.

    Returns:
        str: "ok", "unavailable", or "not_configured".
    """
    engine = get_engine()
    if engine is None:
        return "not_configured"
    try:
        async with asyncio.timeout(timeout_seconds):
            async with engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
        return "ok"
    except Exception as exc:  # pylint: disable=broad-exception-caught
        log_handler.warning("Database health check failed: %s", type(exc).__name__)
        return "unavailable"


async def dispose_engine() -> None:
    """Close all pooled connections (application shutdown)."""
    global _engine, _sessionmaker  # pylint: disable=global-statement
    if _engine is not None:
        await _engine.dispose()
    _engine = None
    _sessionmaker = None
