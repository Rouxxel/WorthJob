"""Integration tests: analyze -> status transitions -> report, ownership, quota, recovery."""

import uuid

import pytest

from src.services import investigation_pipeline
from src.services.investigation_runner import get_runner, recover_interrupted_investigations
from tests.integration.conftest import run_sql

pytestmark = pytest.mark.integration

PASSWORD = "Str0ng!Passw0rd"
JOB_URL = "https://jobs.example.com/role/42?utm_source=newsletter"


async def signed_in(api, email="person@company.co.uk"):
    response = await api.post("/auth/register", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def analyze(api, headers, url=JOB_URL, **extra):
    return await api.post("/jobs/analyze", json={"url": url, **extra}, headers=headers)


async def test_analyze_runs_to_completion_with_trust_only_report(api, clean_db):
    headers = await signed_in(api)
    response = await analyze(api, headers)
    assert response.status_code == 202
    body = response.json()
    assert body["status"] == "queued"
    investigation_id = body["investigation_id"]

    await get_runner().wait_idle()
    status = (await api.get(f"/jobs/{investigation_id}/status", headers=headers)).json()
    assert status["status"] == "completed"
    assert status["progress_pct"] == 100
    assert status["stage_label"] == "Report ready"
    assert status["report_id"] == investigation_id
    assert status["error_code"] is None

    report = (await api.get(f"/reports/{investigation_id}", headers=headers)).json()
    assert report["is_placeholder"] is False
    assert report["recommendation"]["availability"] == "limited"
    assert report["recommendation"]["label"] in {
        "strong_opportunity",
        "worth_considering",
        "proceed_with_caution",
        "low_priority",
        "do_not_apply",
    }
    # No CV or preferences: Fit and Alignment are excluded, weights rebalanced, confidence lowered
    assert "Not included: Candidate Fit" in report["recommendation"]["explanation"]
    assert report["recommendation"]["confidence"] in {"low", "medium"}
    assert report["trust"]["availability"] == "available"
    assert 0 <= report["trust"]["trust_score"] <= 100
    assert report["fit"]["availability"] == "unavailable"  # no CV
    assert report["alignment"]["availability"] == "unavailable"  # no preferences
    assert report["job"]["original_url"] == JOB_URL
    assert report["job"]["domain"] == "jobs.example.com"
    assert report["engine_versions"] == {
        "pipeline": investigation_pipeline.PIPELINE_VERSION,
        "extraction": investigation_pipeline.EXTRACTION_VERSION,
        "llm": "fake:fake-llm-1",
        "research": "fake",
        "trust": "trust-1.0",
        "fit": "fit-1.0",
        "alignment": "alignment-1.0",
        "recommendation": "recommendation-1.0",
    }
    assert report["job"]["title"] == "Senior Backend Developer | Example Board"
    assert report["job"]["work_mode"] == "hybrid"

    events = run_sql(
        clean_db, "SELECT event_name FROM worthjob.analytics_events ORDER BY occurred_at"
    )
    assert [row[0] for row in events] == [
        "account_created",
        "job_scan_started",
        "job_scan_completed",
    ]
    rows = run_sql(
        clean_db,
        "SELECT started_at IS NOT NULL, completed_at IS NOT NULL, stage "
        "FROM worthjob.investigations",
    )
    assert rows == [(True, True, None)]


async def test_stage_transitions_are_recorded(api, clean_db, monkeypatch):
    headers = await signed_in(api)
    seen = []
    original = investigation_pipeline._stub_stage  # pylint: disable=protected-access

    async def observe(investigation_id, stage):
        row = run_sql(
            clean_db,
            "SELECT status, progress_pct FROM worthjob.investigations WHERE id = %s",
            (investigation_id,),
        )
        seen.append(row[0])
        await original(investigation_id, stage)

    monkeypatch.setattr(investigation_pipeline, "_stub_stage", observe)
    await analyze(api, headers)
    await get_runner().wait_idle()
    assert seen == list(investigation_pipeline.LATER_STAGES)


async def test_report_before_completion_is_409(api, clean_db, monkeypatch):
    headers = await signed_in(api)

    async def never_runs(_investigation_id):
        return None

    monkeypatch.setattr(get_runner(), "_pipeline", never_runs)
    investigation_id = (await analyze(api, headers)).json()["investigation_id"]
    await get_runner().wait_idle()
    status = (await api.get(f"/jobs/{investigation_id}/status", headers=headers)).json()
    assert status["status"] == "queued"
    assert status["report_id"] is None
    response = await api.get(f"/reports/{investigation_id}", headers=headers)
    assert response.status_code == 409
    assert response.json()["error_code"] == "REPORT_NOT_READY"


async def test_other_users_cannot_see_investigations(api):
    alice = await signed_in(api, "alice@company.co.uk")
    bob = await signed_in(api, "bob@company.co.uk")
    investigation_id = (await analyze(api, alice)).json()["investigation_id"]
    await get_runner().wait_idle()
    for path in (f"/jobs/{investigation_id}/status", f"/reports/{investigation_id}"):
        response = await api.get(path, headers=bob)
        assert response.status_code == 404
        assert response.json()["error_code"] == "INVESTIGATION_NOT_FOUND"
    missing = await api.get(f"/jobs/{uuid.uuid4()}/status", headers=alice)
    assert missing.status_code == 404


async def test_requires_authentication(api):
    assert (await api.post("/jobs/analyze", json={"url": JOB_URL})).status_code == 401
    assert (await api.get(f"/jobs/{uuid.uuid4()}/status")).status_code == 401


async def test_invalid_url_is_rejected(api, clean_db):
    headers = await signed_in(api)
    response = await analyze(api, headers, url="ftp://example.com/job")
    assert response.status_code == 400
    assert response.json()["error_code"] == "URL_INVALID"
    assert run_sql(clean_db, "SELECT count(*) FROM worthjob.jobs") == [(0,)]


async def test_same_job_is_shared_and_snapshots_are_frozen(api, clean_db):
    alice = await signed_in(api, "alice@company.co.uk")
    bob = await signed_in(api, "bob@company.co.uk")
    user_id = run_sql(
        clean_db, "SELECT id FROM worthjob.users WHERE email = 'alice@company.co.uk'"
    )[0][0]
    run_sql(
        clean_db,
        "INSERT INTO worthjob.user_preferences (user_id, data) "
        'VALUES (%s, \'{"work_mode": ["remote"]}\')',
        (user_id,),
    )
    await analyze(api, alice, url="https://jobs.example.com/role/42")
    await analyze(api, bob, url="https://JOBS.example.com/role/42#apply")
    await get_runner().wait_idle()
    assert run_sql(clean_db, "SELECT count(*) FROM worthjob.jobs") == [(1,)]

    run_sql(clean_db, 'UPDATE worthjob.user_preferences SET data = \'{"work_mode": ["onsite"]}\'')
    snapshots = run_sql(
        clean_db,
        "SELECT u.email, i.preferences_snapshot FROM worthjob.investigations i "
        "JOIN worthjob.users u ON u.id = i.user_id ORDER BY u.email",
    )
    assert snapshots[0] == (
        "alice@company.co.uk",
        {"version": 1, "data": {"work_mode": ["remote"]}, "career_goals": None},
    )
    assert snapshots[1] == ("bob@company.co.uk", None)


async def test_manual_description_is_kept_per_investigation(api, clean_db):
    headers = await signed_in(api)
    pasted = "  Data Engineer\n\nWe are hiring a data engineer. " + "Details. " * 30
    investigation_id = (await analyze(api, headers, job_description=pasted)).json()[
        "investigation_id"
    ]
    await get_runner().wait_idle()
    report = (await api.get(f"/reports/{investigation_id}", headers=headers)).json()
    assert report["job"]["retrieval_method"] == "manual"
    assert report["job"]["title"] == "Data Engineer"
    assert run_sql(clean_db, "SELECT manual_job_description FROM worthjob.investigations") == [
        (pasted.strip(),)
    ]
    assert run_sql(clean_db, "SELECT description_text FROM worthjob.jobs") == [(None,)]


async def test_daily_quota_follows_the_plan(api, monkeypatch, clean_db):
    """Free: limited analyses per UTC day (5 by default; 2 here). Plus: unlimited."""
    from src.core_specs.configuration.config_loader import config_loader
    from tests.integration.conftest import run_sql

    monkeypatch.setitem(config_loader["plans"]["free"], "daily_analyses", 2)
    headers = await signed_in(api)
    me = (await api.get("/users/me", headers=headers)).json()["plan"]
    assert (me["id"], me["daily_limit"], me["used_today"], me["remaining_today"]) == (
        "free",
        2,
        0,
        2,
    )
    assert me["upgrade_available"] is True and me["upgrade_price_eur_month"] == 1.99
    first = await analyze(api, headers, url="https://jobs.example.com/1")
    await analyze(api, headers, url="https://jobs.example.com/2")
    await get_runner().wait_idle()
    # deleting a report doesn't give the analysis back
    await api.delete(f"/reports/{first.json()['investigation_id']}", headers=headers)
    blocked = await analyze(api, headers, url="https://jobs.example.com/3")
    assert blocked.status_code == 429
    body = blocked.json()
    assert body["error_code"] == "ANALYZE_QUOTA_EXCEEDED"
    assert "2 free analyses" in body["message"] and "€1.99/month" in body["message"]
    me = (await api.get("/users/me", headers=headers)).json()["plan"]
    assert (me["used_today"], me["remaining_today"]) == (2, 0)

    run_sql(clean_db, "UPDATE worthjob.users SET plan = 'plus'")
    plus = await analyze(api, headers, url="https://jobs.example.com/4")
    await get_runner().wait_idle()
    assert plus.status_code == 202
    me = (await api.get("/users/me", headers=headers)).json()["plan"]
    assert (me["id"], me["daily_limit"], me["remaining_today"], me["upgrade_available"]) == (
        "plus",
        None,
        None,
        False,
    )


def test_free_plan_default_is_five_per_day():
    from src.core_specs.configuration.config_loader import config_loader

    assert config_loader["plans"]["free"]["daily_analyses"] == 5
    assert config_loader["plans"]["plus"]["daily_analyses"] is None
    assert config_loader["plans"]["plus"]["price_eur_month"] == 1.99


async def test_failed_pipeline_marks_investigation_failed(api, monkeypatch):
    headers = await signed_in(api)

    async def broken(_investigation_id, _stage):
        raise RuntimeError("internal detail that must not leak")

    monkeypatch.setattr(investigation_pipeline, "_stub_stage", broken)
    investigation_id = (await analyze(api, headers)).json()["investigation_id"]
    await get_runner().wait_idle()
    response = await api.get(f"/jobs/{investigation_id}/status", headers=headers)
    status = response.json()
    assert status["status"] == "failed"
    assert status["error_code"] == "PIPELINE_ERROR"
    assert "internal detail" not in response.text


async def test_startup_recovery_marks_interrupted_runs_failed(api, clean_db, monkeypatch):
    headers = await signed_in(api)

    async def never_runs(_investigation_id):
        return None

    monkeypatch.setattr(get_runner(), "_pipeline", never_runs)
    investigation_id = (await analyze(api, headers)).json()["investigation_id"]
    await get_runner().wait_idle()
    run_sql(
        clean_db,
        "UPDATE worthjob.investigations "
        "SET status = 'researching', updated_at = now() - interval '1 minute'",
    )
    assert await recover_interrupted_investigations() == 1
    status = (await api.get(f"/jobs/{investigation_id}/status", headers=headers)).json()
    assert status["status"] == "failed"
    assert status["error_code"] == "INTERRUPTED"
    assert await recover_interrupted_investigations() == 0
