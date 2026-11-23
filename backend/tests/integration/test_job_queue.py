"""Durable Postgres job queue and worker (MCP plan phase M5, ADR-0023)."""

import asyncio
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from src.services import job_queue
from src.services.investigation_runner import QueueRunner, get_runner
from tests.integration.conftest import run_sql

pytestmark = pytest.mark.integration

PASSWORD = "Str0ng!Passw0rd"


@pytest.fixture
async def api(clean_db, settings_env):
    """API with the durable queue; no worker runs unless a test starts one."""
    from main import create_app  # pylint: disable=import-outside-toplevel
    from src.resources.db import engine as db_engine  # pylint: disable=import-outside-toplevel

    await db_engine.dispose_engine()
    settings_env(
        DATABASE_URL=clean_db,
        INVESTIGATION_QUEUE="postgres",
        RUN_MODE="api",
        TEST_ACCOUNT_DOMAINS="example.com",
    )
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    await get_runner().shutdown()
    await db_engine.dispose_engine()


async def analyses(api, count):
    token = (
        await api.post(
            "/auth/register", json={"email": "queue@company.co.uk", "password": PASSWORD}
        )
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    ids = []
    for n in range(count):
        response = await api.post(
            "/jobs/analyze", json={"url": f"https://jobs.example.com/qq/{n}"}, headers=headers
        )
        assert response.status_code == 202, response.text
        ids.append(response.json()["investigation_id"])
    return ids, headers


async def test_enqueued_with_the_investigation_and_nothing_runs_without_a_worker(
    api, clean_db, fake_fetch
):
    assert isinstance(get_runner(), QueueRunner)
    ids, _ = await analyses(api, 2)
    await asyncio.sleep(0.3)
    rows = run_sql(clean_db, "SELECT status FROM worthjob.investigation_jobs ORDER BY created_at")
    assert rows == [("queued",), ("queued",)]
    assert run_sql(clean_db, "SELECT DISTINCT status FROM worthjob.investigations") == [("queued",)]
    assert len(ids) == 2


async def test_concurrent_claims_never_overlap(api, clean_db, fake_fetch):
    ids, _ = await analyses(api, 4)
    first, second = await asyncio.gather(
        job_queue.claim("worker-a", 3), job_queue.claim("worker-b", 3)
    )
    assert not set(first) & set(second)
    assert {str(i) for i in first + second} == set(ids)
    owners = dict(
        run_sql(
            clean_db,
            "SELECT locked_by, count(*) FROM worthjob.investigation_jobs GROUP BY locked_by",
        )
    )
    assert owners == {"worker-a": len(first), "worker-b": len(second)}


async def test_worker_runs_queued_jobs_including_ones_created_before_it_started(
    api, clean_db, fake_fetch
):
    ids, headers = await analyses(api, 3)
    runner = get_runner()
    runner.start_worker()
    await runner.wait_idle()
    statuses = {row[0] for row in run_sql(clean_db, "SELECT status FROM worthjob.investigations")}
    assert statuses == {"completed"}
    assert {
        row[0] for row in run_sql(clean_db, "SELECT status FROM worthjob.investigation_jobs")
    } == {"done"}
    report = await api.get(f"/reports/{ids[0]}", headers=headers)
    assert report.status_code == 200


async def test_stale_jobs_are_requeued_then_failed_after_max_attempts(api, clean_db, fake_fetch):
    ids, headers = await analyses(api, 2)
    old = datetime.now(UTC) - timedelta(hours=1)
    # A worker died mid-run: the job is locked, the investigation half-done
    run_sql(
        clean_db,
        "UPDATE worthjob.investigation_jobs SET status='running', locked_by='dead', locked_at=%s, "
        "attempts = CASE WHEN investigation_id = %s THEN 1 ELSE 3 END",
        (old, ids[0]),
    )
    run_sql(clean_db, "UPDATE worthjob.investigations SET status='researching', progress_pct=60")
    requeued, failed = await job_queue.reclaim_stale(older_than_seconds=60, max_attempts=3)
    assert (requeued, failed) == (1, 1)
    jobs = dict(
        run_sql(clean_db, "SELECT investigation_id::text, status FROM worthjob.investigation_jobs")
    )
    assert jobs == {ids[0]: "queued", ids[1]: "failed"}
    statuses = dict(run_sql(clean_db, "SELECT id::text, status FROM worthjob.investigations"))
    assert statuses == {ids[0]: "queued", ids[1]: "failed"}
    failed_status = (await api.get(f"/jobs/{ids[1]}/status", headers=headers)).json()
    assert failed_status["error_code"] == "INTERRUPTED"
    # The re-queued one completes once a worker runs
    runner = get_runner()
    runner.start_worker()
    await runner.wait_idle()
    assert (
        dict(run_sql(clean_db, "SELECT id::text, status FROM worthjob.investigations"))[ids[0]]
        == "completed"
    )


async def test_enqueue_again_resets_the_job(api, clean_db, fake_fetch):
    from src.resources.db.engine import get_sessionmaker  # pylint: disable=import-outside-toplevel

    ids, _ = await analyses(api, 1)
    await job_queue.claim("worker-a", 1)
    async with get_sessionmaker()() as session:
        await job_queue.enqueue(session, ids[0])
        await session.commit()
    assert run_sql(
        clean_db, "SELECT status, attempts, locked_by FROM worthjob.investigation_jobs"
    ) == [("queued", 0, None)]


async def test_health_reports_a_stalled_queue(api, clean_db, fake_fetch):
    assert (await api.get("/health")).json()["queue"] == "ok"
    await analyses(api, 1)
    old = datetime.now(UTC) - timedelta(minutes=30)
    run_sql(clean_db, "UPDATE worthjob.investigation_jobs SET run_after = %s", (old,))
    health = (await api.get("/health")).json()
    assert (health["status"], health["queue"]) == ("degraded", "stalled")
