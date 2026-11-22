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


FIXTURES = BACKEND_DIR / "tests" / "fixtures" / "jobs"


class FakeFetch:
    """Stands in for the network: returns a fixture page (or a chosen outcome) and counts calls."""

    def __init__(self):
        self.calls = []
        self.result = None

    def respond(self, outcome="ok", fixture="plain_page.html", reason=""):
        from src.services.retrieval.fetcher import FetchResult  # pylint: disable=import-outside-toplevel

        text = (FIXTURES / fixture).read_text(encoding="utf-8") if outcome == "ok" else ""
        self.result = FetchResult(
            outcome, "https://jobs.example.com/final", 200, "text/html", text, "h" * 64, reason
        )

    async def __call__(self, url, transport=None):  # pylint: disable=unused-argument
        self.calls.append(url)
        if self.result is None:
            self.respond()
        return self.result


@pytest.fixture(autouse=True)
def fake_fetch(monkeypatch):
    """Integration tests never touch the network: page retrieval is faked."""
    from src.services import investigation_pipeline  # pylint: disable=import-outside-toplevel

    fake = FakeFetch()
    monkeypatch.setattr(investigation_pipeline, "fetch_job_page", fake)
    return fake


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


@pytest.fixture(autouse=True)
def all_engines_for_test_accounts(monkeypatch):
    """Engine tests run with every engine; plan gating is tested explicitly (test_plans.py)."""
    from src.core_specs.configuration.config_loader import config_loader  # pylint: disable=import-outside-toplevel

    monkeypatch.setitem(config_loader["plans"]["free"], "features", ["trust", "fit", "alignment"])
