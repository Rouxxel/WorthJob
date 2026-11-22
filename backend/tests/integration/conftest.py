"""
Integration fixtures: the throwaway test database (TEST_DATABASE_URL) is
migrated once per test session with the real Alembic revisions from the root
migrations/ folder, and every table is truncated after each test.
"""

import os
from pathlib import Path

import httpx
import psycopg
import pytest
from alembic import command
from alembic.config import Config

from src.core_specs.configuration.settings import get_settings

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent


def _plain(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


def alembic_config() -> Config:
    """Alembic config pointing at the root migrations/ folder."""
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "migrations" / "alembic"))
    return cfg


@pytest.fixture(scope="session")
def migrated_database_url():
    """Upgrade the test database to head once per session."""
    url = os.environ.get("TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set (start backend/docker-compose.test.yml)")
    previous = os.environ.get("MIGRATIONS_DATABASE_URL")
    os.environ["MIGRATIONS_DATABASE_URL"] = url
    get_settings.cache_clear()
    with psycopg.connect(_plain(url), autocommit=True) as connection:
        connection.execute("DROP SCHEMA IF EXISTS worthjob CASCADE")
    command.upgrade(alembic_config(), "head")
    yield url
    if previous is None:
        os.environ.pop("MIGRATIONS_DATABASE_URL", None)
    else:
        os.environ["MIGRATIONS_DATABASE_URL"] = previous
    get_settings.cache_clear()


def run_sql(url: str, sql: str, params=None):
    """Execute SQL on the test database and return all rows (if any)."""
    with psycopg.connect(_plain(url), autocommit=True) as connection:
        cursor = connection.execute(sql, params)
        return cursor.fetchall() if cursor.description else []


@pytest.fixture
def clean_db(migrated_database_url):
    """Yield the migrated database URL and truncate every WorthJob table afterwards."""
    yield migrated_database_url
    tables = run_sql(
        migrated_database_url,
        "SELECT tablename FROM pg_tables WHERE schemaname = 'worthjob' "
        "AND tablename <> 'alembic_version'",
    )
    if tables:
        names = ", ".join(f'worthjob."{row[0]}"' for row in tables)
        run_sql(migrated_database_url, f"TRUNCATE {names} CASCADE")


@pytest.fixture
async def api(clean_db, settings_env):
    """Async HTTP client for an app wired to the migrated test database."""
    from main import create_app  # pylint: disable=import-outside-toplevel
    from src.resources.db import engine as db_engine  # pylint: disable=import-outside-toplevel

    await db_engine.dispose_engine()
    settings_env(
        DATABASE_URL=clean_db,
        ADMIN_EMAILS="boss@company.co.uk",
        TEST_ACCOUNT_DOMAINS="example.com",
    )
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    await db_engine.dispose_engine()
