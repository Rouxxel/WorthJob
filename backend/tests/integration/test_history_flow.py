"""Integration tests for Phase 9: history, deletion, retention, feedback, analytics, account deletion."""

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from src.services import history_service
from src.services.investigation_runner import get_runner
from tests.integration.conftest import run_sql
from tests.pdf_factory import make_cv_pdf

pytestmark = pytest.mark.integration

PASSWORD = "Str0ng!Passw0rd"


async def signed_in(api, email):
    token = (await api.post("/auth/register", json={"email": email, "password": PASSWORD})).json()[
        "access_token"
    ]
    return {"Authorization": f"Bearer {token}"}


async def analyze(api, headers, n):
    created = await api.post(
        "/jobs/analyze", json={"url": f"https://jobs.example.com/h/{n}"}, headers=headers
    )
    await get_runner().wait_idle()
    return created.json()["investigation_id"]


@pytest.fixture
async def storage(settings_env, tmp_path):
    settings_env(STORAGE_BACKEND="local", LOCAL_STORAGE_ROOT=str(tmp_path / "storage"))
    return tmp_path / "storage"


async def test_history_list_pagination_and_ownership(api, fake_fetch):
    alice = await signed_in(api, "alice@company.co.uk")
    bob = await signed_in(api, "bob@company.co.uk")
    ids = [await analyze(api, alice, n) for n in range(3)]
    await analyze(api, bob, 99)
    page = (await api.get("/reports?limit=2&offset=0", headers=alice)).json()
    assert page["total"] == 3 and len(page["items"]) == 2
    assert [i["investigation_id"] for i in page["items"]] == ids[::-1][:2]
    item = page["items"][0]
    assert item["status"] == "completed" and item["label"] and item["trust_score"] is not None
    assert (
        item["title"] == "Senior Backend Developer | Example Board"
        and item["domain"] == "jobs.example.com"
    )
    assert (await api.get("/reports?offset=2", headers=alice)).json()["items"][0][
        "investigation_id"
    ] == ids[0]
    assert (await api.get("/reports", headers=bob)).json()["total"] == 1
    assert (await api.get("/reports")).status_code == 401


async def test_delete_report_hides_then_purge_removes_everything(api, fake_fetch, clean_db):
    headers = await signed_in(api, "alice@company.co.uk")
    keep = await analyze(api, headers, 1)
    gone = await analyze(api, headers, 2)
    other = await signed_in(api, "bob@company.co.uk")
    assert (await api.delete(f"/reports/{gone}", headers=other)).status_code == 404
    assert (await api.delete(f"/reports/{gone}", headers=headers)).status_code == 204
    assert (await api.get(f"/reports/{gone}", headers=headers)).status_code == 404
    assert (await api.get("/reports", headers=headers)).json()["total"] == 1
    assert (await api.delete(f"/reports/{gone}", headers=headers)).status_code == 404
    assert await history_service.purge_expired() == 0  # within the 7-day grace period
    assert await history_service.purge_expired(now=datetime.now(UTC) + timedelta(days=8)) == 1
    for table in (
        "investigations",
        "evidence",
        "risk_reports",
        "fit_assessments",
        "alignment_assessments",
    ):
        rows = run_sql(
            clean_db,
            f"SELECT count(*) FROM worthjob.{table} WHERE investigation_id = %s"
            if table != "investigations"
            else "SELECT count(*) FROM worthjob.investigations WHERE id = %s",
            (gone,),
        )
        assert rows == [(0,)], table
    assert run_sql(
        clean_db, "SELECT count(*) FROM worthjob.investigations WHERE id = %s", (keep,)
    ) == [(1,)]


async def test_failed_investigations_are_purged_after_30_days(api, fake_fetch, clean_db):
    headers = await signed_in(api, "alice@company.co.uk")
    investigation_id = await analyze(api, headers, 1)
    run_sql(
        clean_db,
        "UPDATE worthjob.investigations SET status = 'failed', created_at = now() - interval '31 days' WHERE id = %s",
        (investigation_id,),
    )
    assert await history_service.purge_expired() == 1


async def test_feedback_upsert_and_event(api, fake_fetch, clean_db):
    headers = await signed_in(api, "alice@company.co.uk")
    investigation_id = await analyze(api, headers, 1)
    body = {"useful": True, "changed_decision": True, "inaccurate_finding": False}
    first = await api.post(f"/reports/{investigation_id}/feedback", json=body, headers=headers)
    assert first.status_code == 201 and first.json()["updated"] is False
    second = await api.post(
        f"/reports/{investigation_id}/feedback",
        json={**body, "useful": False, "inaccurate_finding": True, "finding_id": "t_listing_age"},
        headers=headers,
    )
    assert second.json()["updated"] is True
    assert run_sql(
        clean_db,
        "SELECT useful, inaccurate_finding, finding_id FROM worthjob.investigation_feedback",
    ) == [(False, True, "t_listing_age")]
    assert run_sql(
        clean_db,
        "SELECT count(*) FROM worthjob.analytics_events WHERE event_name = 'feedback_submitted'",
    ) == [(2,)]
    bad = await api.post(
        f"/reports/{investigation_id}/feedback",
        json={**body, "finding_id": "<script>"},
        headers=headers,
    )
    assert bad.status_code == 422
    other = await signed_in(api, "bob@company.co.uk")
    assert (
        await api.post(f"/reports/{investigation_id}/feedback", json=body, headers=other)
    ).status_code == 404


async def test_client_events_anonymous_and_pii_scrubbed(api, clean_db):
    install_id = str(uuid.uuid4())
    anon = await api.post(
        "/analytics/events",
        json={
            "event_name": "extension_installed",
            "anonymous_install_id": install_id,
            "properties": {
                "version": "0.10.0",
                "email": "a@b.example",
                "note": "call +49 151 2345 6789",
            },
        },
    )
    assert anon.status_code == 202 and anon.json() == {"recorded": True}
    row = run_sql(
        clean_db,
        "SELECT user_id, anonymous_install_id, properties FROM worthjob.analytics_events WHERE event_name = 'extension_installed'",
    )[0]
    assert row[0] is None and row[1] == install_id
    assert row[2] == {"version": "0.10.0", "note": "call [phone]"}
    headers = await signed_in(api, "alice@company.co.uk")
    viewed = await api.post(
        "/analytics/events", json={"event_name": "report_viewed"}, headers=headers
    )
    assert viewed.status_code == 202
    assert run_sql(
        clean_db,
        "SELECT user_id IS NOT NULL FROM worthjob.analytics_events WHERE event_name = 'report_viewed'",
    ) == [(True,)]
    for bad in (
        {"event_name": "account_created"},
        {"event_name": "report_viewed", "anonymous_install_id": "nope"},
        {"event_name": "report_viewed", "extra": 1},
    ):
        assert (await api.post("/analytics/events", json=bad)).status_code == 422


async def test_admin_metrics_seeded_and_test_accounts_excluded(api, fake_fetch, clean_db, storage):
    admin = await signed_in(api, "boss@company.co.uk")  # ADMIN_EMAILS in the api fixture
    user = await signed_in(api, "alice@company.co.uk")
    tester = await signed_in(api, "qa@example.com")  # TEST_ACCOUNT_DOMAINS
    first = await analyze(api, user, 1)
    await analyze(api, user, 2)
    await analyze(api, tester, 3)
    run_sql(
        clean_db,
        "UPDATE worthjob.investigations SET created_at = now() - interval '2 days' WHERE id = %s",
        (first,),
    )
    await api.post(
        "/profile/cv", files={"file": ("cv.pdf", make_cv_pdf(), "application/pdf")}, headers=user
    )
    await api.put(
        "/profile/preferences",
        json={"work_modes": ["remote"], "salary": {"minimum": 50000}, "values": ["autonomy"]},
        headers=user,
    )
    await api.post(f"/reports/{first}/feedback", json={"useful": True}, headers=user)
    await api.post("/analytics/events", json={"event_name": "report_shared"}, headers=user)
    await api.post("/analytics/events", json={"event_name": "report_shared"}, headers=tester)

    assert (await api.get("/analytics/admin", headers=user)).status_code == 403
    metrics = (await api.get("/analytics/admin", headers=admin)).json()
    assert metrics["registered_users"] == 2  # admin + alice (test account excluded)
    assert (
        metrics["scans_started"] == 2
        and metrics["scans_completed"] == 2
        and metrics["completion_rate"] == 1.0
    )
    assert metrics["cv_uploads_users"] == 1
    assert metrics["onboarding_completion_rate"] == 0.5
    assert metrics["returning_users"] == 1
    assert metrics["shared_reports"] == 1
    assert metrics["feedback_count"] == 1 and metrics["usefulness_rate"] == 1.0
    assert metrics["active_users"] == 2
    with_test = (await api.get("/analytics/admin?include_test=true", headers=admin)).json()
    assert (
        with_test["registered_users"] == 3
        and with_test["scans_started"] == 3
        and with_test["shared_reports"] == 2
    )


async def test_delete_account_removes_everything_and_spares_others(
    api, fake_fetch, clean_db, storage
):
    alice = await signed_in(api, "alice@company.co.uk")
    bob = await signed_in(api, "bob@company.co.uk")
    await api.post(
        "/profile/cv", files={"file": ("cv.pdf", make_cv_pdf(), "application/pdf")}, headers=alice
    )
    await api.post(
        "/profile/cv", files={"file": ("cv.pdf", make_cv_pdf(), "application/pdf")}, headers=bob
    )
    await analyze(api, alice, 1)
    bob_report = await analyze(api, bob, 2)
    files_before = list(Path(storage).rglob("*.pdf"))
    assert len(files_before) == 2

    assert (
        await api.request("DELETE", "/users/me", json={"confirm": "yes"}, headers=alice)
    ).status_code == 422
    assert (
        await api.request("DELETE", "/users/me", json={"confirm": "DELETE"}, headers=alice)
    ).status_code == 204
    assert len(list(Path(storage).rglob("*.pdf"))) == 1
    assert run_sql(
        clean_db, "SELECT count(*) FROM worthjob.users WHERE email = 'alice@company.co.uk'"
    ) == [(0,)]
    for table in (
        "user_profiles",
        "cv_documents",
        "candidate_profiles",
        "investigations",
        "analytics_events",
    ):
        counts = run_sql(
            clean_db,
            f"SELECT count(*) FROM worthjob.{table} t JOIN worthjob.users u ON u.id = t.user_id WHERE u.email = 'bob@company.co.uk'",
        )
        assert counts[0][0] >= 1, table
        orphans = run_sql(
            clean_db,
            f"SELECT count(*) FROM worthjob.{table} t LEFT JOIN worthjob.users u ON u.id = t.user_id WHERE t.user_id IS NOT NULL AND u.id IS NULL",
        )
        assert orphans == [(0,)], table
    assert (await api.get("/users/me", headers=alice)).status_code == 401
    assert (await api.get(f"/reports/{bob_report}", headers=bob)).status_code == 200


async def test_historical_report_unchanged_after_edits(api, fake_fetch, storage):
    """PRD §21.13: editing preferences and replacing the CV doesn't change a past report."""
    headers = await signed_in(api, "alice@company.co.uk")
    await api.post(
        "/profile/cv", files={"file": ("cv.pdf", make_cv_pdf(), "application/pdf")}, headers=headers
    )
    await api.put(
        "/profile/preferences",
        json={"work_modes": ["hybrid"], "values": ["autonomy"]},
        headers=headers,
    )
    investigation_id = await analyze(api, headers, 1)
    before = (await api.get(f"/reports/{investigation_id}", headers=headers)).json()
    await api.put(
        "/profile/preferences",
        json={"work_modes": ["onsite"], "values": ["stability"]},
        headers=headers,
    )
    await api.post(
        "/profile/cv",
        files={
            "file": (
                "cv.pdf",
                make_cv_pdf(["Accountant with Excel skills since 2010. " * 6]),
                "application/pdf",
            )
        },
        headers=headers,
    )
    after = (await api.get(f"/reports/{investigation_id}", headers=headers)).json()
    assert before == after
