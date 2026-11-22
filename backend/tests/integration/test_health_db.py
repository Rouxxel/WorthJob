"""Integration tests against the throwaway PostgreSQL test container (TEST_DATABASE_URL)."""

import pytest
import httpx
from sqlalchemy import text

from src.resources.db import engine as db_engine

pytestmark = pytest.mark.integration


async def test_database_check_ok(db_app):  # pylint: disable=unused-argument
    assert await db_engine.check_database(5) == "ok"


async def test_connections_use_worthjob_search_path(db_app):  # pylint: disable=unused-argument
    async with db_engine.get_engine().connect() as connection:
        search_path = (await connection.execute(text("SHOW search_path"))).scalar_one()
    assert search_path.startswith('"worthjob"') or search_path.startswith("worthjob")


async def test_health_endpoint_reports_db_ok(db_app):
    transport = httpx.ASGITransport(app=db_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        body = (await client.get("/health")).json()
    assert body["db"] == "ok"
    assert body["status"] == "ok"
