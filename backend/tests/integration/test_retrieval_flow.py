"""Integration tests for Phase 3: retrieval outcomes, manual-input fallback, SSRF and reuse."""

import pytest

from src.services.investigation_runner import get_runner
from tests.integration.conftest import run_sql

pytestmark = pytest.mark.integration

PASSWORD = "Str0ng!Passw0rd"
PASTED = (
    "Data Engineer\n\nAcme is hiring a data engineer to build pipelines. " + "More detail. " * 30
)


async def signed_in(api, email="person@company.co.uk"):
    response = await api.post("/auth/register", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def start(api, headers, url="https://jobs.example.com/role/7"):
    response = await api.post("/jobs/analyze", json={"url": url}, headers=headers)
    assert response.status_code == 202, response.text
    await get_runner().wait_idle()
    return response.json()["investigation_id"]


async def status_of(api, headers, investigation_id):
    return (await api.get(f"/jobs/{investigation_id}/status", headers=headers)).json()


@pytest.mark.parametrize(
    ("outcome", "fixture", "code"),
    [
        ("blocked", None, "RETRIEVAL_BLOCKED"),
        ("not_found", None, "RETRIEVAL_NOT_FOUND"),
        ("unreachable", None, "RETRIEVAL_FAILED"),
        ("too_large", None, "RETRIEVAL_FAILED"),
        ("ok", "login_wall.html", "TOO_LITTLE_TEXT"),
    ],
)
async def test_unreadable_pages_ask_for_manual_input(api, fake_fetch, outcome, fixture, code):
    headers = await signed_in(api)
    fake_fetch.respond(outcome, fixture or "plain_page.html")
    investigation_id = await start(api, headers)
    status = await status_of(api, headers, investigation_id)
    assert status["status"] == "needs_manual_input"
    assert status["error_code"] == code
    assert "Paste" in status["error_message_public"] or "paste" in status["error_message_public"]


async def test_manual_input_resumes_and_completes(api, fake_fetch, clean_db):
    headers = await signed_in(api)
    fake_fetch.respond("blocked")
    investigation_id = await start(api, headers)

    response = await api.post(
        f"/jobs/{investigation_id}/manual-input", json={"job_description": PASTED}, headers=headers
    )
    assert response.status_code == 202
    assert response.json() == {"investigation_id": investigation_id, "status": "queued"}
    await get_runner().wait_idle()

    status = await status_of(api, headers, investigation_id)
    assert status["status"] == "completed"
    assert status["error_code"] is None
    report = (await api.get(f"/reports/{investigation_id}", headers=headers)).json()
    assert report["job"]["retrieval_method"] == "manual"
    assert report["job"]["title"] == "Data Engineer"
    assert any("description you pasted" in text for text in report["disclosures"])
    assert len(fake_fetch.calls) == 1  # the page is not fetched again after manual input
    assert run_sql(clean_db, "SELECT description_text FROM worthjob.jobs") == [(None,)]


async def test_manual_input_rules(api, fake_fetch):
    headers = await signed_in(api)
    investigation_id = await start(api, headers)  # completes normally
    not_expected = await api.post(
        f"/jobs/{investigation_id}/manual-input", json={"job_description": PASTED}, headers=headers
    )
    assert not_expected.status_code == 409
    assert not_expected.json()["error_code"] == "MANUAL_INPUT_NOT_EXPECTED"

    other = await signed_in(api, "other@company.co.uk")
    hidden = await api.post(
        f"/jobs/{investigation_id}/manual-input", json={"job_description": PASTED}, headers=other
    )
    assert hidden.status_code == 404

    fake_fetch.respond("blocked")
    waiting = await start(api, headers, url="https://jobs.example.com/role/8")
    empty = await api.post(
        f"/jobs/{waiting}/manual-input", json={"job_description": ""}, headers=headers
    )
    assert empty.status_code == 422
    short = await api.post(
        f"/jobs/{waiting}/manual-input", json={"job_description": "Too short"}, headers=headers
    )
    assert short.status_code == 202
    await get_runner().wait_idle()
    status = await status_of(api, headers, waiting)
    assert (status["status"], status["error_code"]) == ("needs_manual_input", "TOO_LITTLE_TEXT")


async def test_ssrf_blocked_at_fetch_time_fails_the_investigation(api, fake_fetch):
    headers = await signed_in(api)
    fake_fetch.respond("forbidden_address", reason="non_public_address")
    investigation_id = await start(api, headers, url="https://rebinding.example.com/job")
    status = await status_of(api, headers, investigation_id)
    assert status["status"] == "failed"
    assert status["error_code"] == "URL_BLOCKED"


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost/job",
        "http://127.0.0.1/job",
        "http://169.254.169.254/latest/meta-data/",
        "http://[::1]/job",
        "https://jobs.example.com:8443/job",
        "http://printer.local/job",
    ],
)
async def test_ssrf_obvious_targets_rejected_at_analyze(api, fake_fetch, clean_db, url):
    headers = await signed_in(api)
    response = await api.post("/jobs/analyze", json={"url": url}, headers=headers)
    assert response.status_code == 400
    assert response.json()["error_code"] == "URL_BLOCKED"
    assert fake_fetch.calls == []
    assert run_sql(clean_db, "SELECT count(*) FROM worthjob.investigations") == [(0,)]


async def test_fresh_job_is_reused_and_shared_row_updated(api, fake_fetch, clean_db, settings_env):
    alice = await signed_in(api, "alice@company.co.uk")
    bob = await signed_in(api, "bob@company.co.uk")
    fake_fetch.respond("ok", "json_ld_posting.html")
    await start(api, alice)
    second = await start(api, bob, url="https://JOBS.example.com/role/7#top")
    assert len(fake_fetch.calls) == 1
    report = (await api.get(f"/reports/{second}", headers=bob)).json()
    assert report["job"]["title"] == "Data Engineer"
    assert report["job"]["company"] == "Acme Analytics"
    assert report["job"]["salary"]["currency"] == "EUR"
    row = run_sql(
        clean_db,
        "SELECT title, company, retrieval_method, content_hash IS NOT NULL, "
        "retrieved_at IS NOT NULL FROM worthjob.jobs",
    )
    assert row == [("Data Engineer", "Acme Analytics", "fetch", True, True)]

    run_sql(clean_db, "UPDATE worthjob.jobs SET retrieved_at = now() - interval '2 days'")
    await start(api, alice)
    assert len(fake_fetch.calls) == 2  # stale job is fetched again
