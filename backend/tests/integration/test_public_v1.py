"""Public REST API v1 (MCP plan phase M3): API-key auth, evidence-mode investigations, quota."""

import httpx
import pytest

from src.core_specs.configuration.config_loader import config_loader
from src.models.public_models import EvidenceReportV1
from src.services.investigation_runner import get_runner
from tests.integration.conftest import run_sql

pytestmark = pytest.mark.integration

PASSWORD = "Str0ng!Passw0rd"
OWNER = "agent.builder@company.co.uk"


@pytest.fixture
async def api(clean_db, settings_env):
    """App with the public API enabled (MCP_ENABLED=true) on the test database."""
    from main import create_app  # pylint: disable=import-outside-toplevel
    from src.resources.db import engine as db_engine  # pylint: disable=import-outside-toplevel

    await db_engine.dispose_engine()
    settings_env(
        DATABASE_URL=clean_db,
        MCP_ENABLED="true",
        API_KEY_PEPPER="k" * 64,
        TEST_ACCOUNT_DOMAINS="example.com",
    )
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    await db_engine.dispose_engine()


async def account(api, clean_db, email=OWNER, plan="mcp"):
    token = (await api.post("/auth/register", json={"email": email, "password": PASSWORD})).json()[
        "access_token"
    ]
    run_sql(clean_db, "UPDATE worthjob.users SET plan = %s WHERE email = %s", (plan, email))
    return {"Authorization": f"Bearer {token}"}


async def api_key(api, jwt, scopes=None):
    body = {"name": "test", **({"scopes": scopes} if scopes else {})}
    created = await api.post("/api-keys", json=body, headers=jwt)
    assert created.status_code == 201, created.text
    return {"Authorization": f"Bearer {created.json()['secret']}"}, created.json()["id"]


async def test_investigation_lifecycle(api, clean_db, fake_fetch):
    jwt = await account(api, clean_db)
    key, _ = await api_key(api, jwt)
    started = await api.post(
        "/v1/investigations", json={"url": "https://jobs.example.com/v1/a"}, headers=key
    )
    assert started.status_code == 202, started.text
    body = started.json()
    assert (body["status"], body["reused"], body["units_charged"], body["report"]) == (
        "queued",
        False,
        1,
        None,
    )
    await get_runner().wait_idle()

    result = await api.get(f"/v1/investigations/{body['investigation_id']}?wait=5", headers=key)
    assert result.status_code == 200
    report = EvidenceReportV1.model_validate(result.json())
    assert (report.status, report.mode, report.trust.basis) == (
        "completed",
        "evidence",
        "deterministic",
    )
    assert report.trust.scam_risk.band in {"low", "moderate", "high"}

    evidence = (
        await api.get(f"/v1/investigations/{body['investigation_id']}/evidence", headers=key)
    ).json()
    assert evidence["evidence"][0]["id"] == "ev_0" and evidence["status"] == "completed"

    # Same job again: reused, 200, full report, 0 units
    again = await api.post(
        "/v1/investigations", json={"url": "https://jobs.example.com/v1/a"}, headers=key
    )
    assert again.status_code == 200
    assert (again.json()["reused"], again.json()["units_charged"]) == (True, 0)
    assert again.json()["report"]["investigation_id"] == body["investigation_id"]
    usage = (await api.get("/api-keys/usage", headers=jwt)).json()
    assert usage["units_today"] == 1
    # The key's last use is recorded
    assert (await api.get("/api-keys", headers=jwt)).json()[0]["last_used_at"]


async def test_credentials_never_cross_surfaces(api, clean_db):
    jwt = await account(api, clean_db)
    key, key_id = await api_key(api, jwt)
    url = "/v1/check-url"
    missing = await api.post(url, json={"url": "https://jobs.example.com/x"})
    assert (missing.status_code, missing.json()["error_code"]) == (401, "API_KEY_REQUIRED")
    with_jwt = await api.post(url, json={"url": "https://jobs.example.com/x"}, headers=jwt)
    assert (with_jwt.status_code, with_jwt.json()["error_code"]) == (401, "API_KEY_INVALID")
    key_on_extension = await api.get("/users/me", headers=key)
    assert key_on_extension.status_code == 401
    assert key_on_extension.json()["error_code"] in {"AUTH_INVALID_TOKEN", "AUTH_REQUIRED"}
    # Revoked keys stop working immediately
    await api.delete(f"/api-keys/{key_id}", headers=jwt)
    revoked = await api.post(url, json={"url": "https://jobs.example.com/x"}, headers=key)
    assert (revoked.status_code, revoked.json()["error_code"]) == (401, "API_KEY_INVALID")


async def test_scopes_and_plan(api, clean_db, fake_fetch):
    jwt = await account(api, clean_db)
    read_only, _ = await api_key(api, jwt, scopes=["investigations:read"])
    refused = await api.post(
        "/v1/investigations", json={"url": "https://jobs.example.com/v1/s"}, headers=read_only
    )
    assert (refused.status_code, refused.json()["error_code"]) == (403, "API_KEY_SCOPE")
    key, _ = await api_key(api, jwt)
    # The owner loses MCP access: the key no longer works (but stays revocable)
    run_sql(clean_db, "UPDATE worthjob.users SET plan = 'pro'")
    downgraded = await api.post(
        "/v1/check-url", json={"url": "https://jobs.example.com/x"}, headers=key
    )
    assert (downgraded.status_code, downgraded.json()["error_code"]) == (403, "MCP_PLAN_REQUIRED")


async def test_ownership_and_extension_reports_are_invisible(api, clean_db, fake_fetch):
    jwt = await account(api, clean_db)
    key, _ = await api_key(api, jwt)
    other_jwt = await account(api, clean_db, email="other.builder@company.co.uk")
    other_key, _ = await api_key(api, other_jwt)
    mine = (
        await api.post(
            "/v1/investigations", json={"url": "https://jobs.example.com/v1/o"}, headers=key
        )
    ).json()
    extension = (
        await api.post("/jobs/analyze", json={"url": "https://jobs.example.com/v1/e"}, headers=jwt)
    ).json()
    await get_runner().wait_idle()
    for investigation_id, headers in (
        (mine["investigation_id"], other_key),
        (extension["investigation_id"], key),
    ):
        for path in (
            f"/v1/investigations/{investigation_id}",
            f"/v1/investigations/{investigation_id}/evidence",
        ):
            response = await api.get(path, headers=headers)
            assert (response.status_code, response.json()["error_code"]) == (
                404,
                "INVESTIGATION_NOT_FOUND",
            )


async def test_check_url(api, clean_db, fake_fetch):
    jwt = await account(api, clean_db)
    key, _ = await api_key(api, jwt)

    async def check(url):
        response = await api.post("/v1/check-url", json={"url": url}, headers=key)
        assert response.status_code == 200
        return response.json()

    assert (await check("not a url"))["code"] == "URL_INVALID"
    assert (await check("http://10.0.0.5/job"))["code"] == "URL_BLOCKED"
    linkedin = await check("https://www.linkedin.com/jobs/view/42")
    assert (linkedin["allowed"], linkedin["code"]) == (False, "RETRIEVAL_MANUAL_ONLY")
    fresh = await check("https://jobs.example.com/v1/c")
    assert (fresh["allowed"], fresh["cached_investigation_id"]) == (True, None)
    started = (
        await api.post(
            "/v1/investigations", json={"url": "https://jobs.example.com/v1/c"}, headers=key
        )
    ).json()
    await get_runner().wait_idle()
    assert (await check("https://jobs.example.com/v1/c"))["cached_investigation_id"] == started[
        "investigation_id"
    ]
    # Pre-checks never use quota
    assert (await api.get("/api-keys/usage", headers=jwt)).json()["units_today"] == 1


async def test_errors_and_quota(api, clean_db, fake_fetch, monkeypatch):
    jwt = await account(api, clean_db)
    key, _ = await api_key(api, jwt)
    linkedin = await api.post(
        "/v1/investigations", json={"url": "https://www.linkedin.com/jobs/view/1"}, headers=key
    )
    assert (linkedin.status_code, linkedin.json()["error_code"]) == (400, "RETRIEVAL_MANUAL_ONLY")
    extra = await api.post(
        "/v1/investigations", json={"url": "https://jobs.example.com/x", "user": "me"}, headers=key
    )
    assert extra.status_code == 422
    monkeypatch.setitem(config_loader["plans"]["mcp"]["mcp"], "daily_units", 1)
    assert (
        await api.post(
            "/v1/investigations", json={"url": "https://jobs.example.com/q/1"}, headers=key
        )
    ).status_code == 202
    await get_runner().wait_idle()
    over = await api.post(
        "/v1/investigations", json={"url": "https://jobs.example.com/q/2"}, headers=key
    )
    assert (over.status_code, over.json()["error_code"]) == (429, "MCP_QUOTA_EXCEEDED")
    # A reused result still works at 0 units when the quota is used up
    reused = await api.post(
        "/v1/investigations", json={"url": "https://jobs.example.com/q/1"}, headers=key
    )
    assert reused.status_code == 200 and reused.json()["units_charged"] == 0


async def test_schema_is_public(api):
    response = await api.get("/v1/schema/investigation.json")
    assert response.status_code == 200
    assert response.json() == EvidenceReportV1.model_json_schema()


async def test_api_keys_never_reach_the_logs(api, clean_db, fake_fetch, caplog):
    import logging  # pylint: disable=import-outside-toplevel

    jwt = await account(api, clean_db)
    key, _ = await api_key(api, jwt)
    secret = key["Authorization"].removeprefix("Bearer ")
    with caplog.at_level(logging.DEBUG):
        started = await api.post(
            "/v1/investigations", json={"url": "https://jobs.example.com/log/1"}, headers=key
        )
        await get_runner().wait_idle()
        await api.get(f"/v1/investigations/{started.json()['investigation_id']}", headers=key)
        await api.post("/v1/check-url", json={"url": "https://jobs.example.com/log/2"}, headers=key)
        await api.post(
            "/v1/check-url",
            json={"url": "https://jobs.example.com/log/2"},
            headers={"Authorization": "Bearer wj_live_wrong"},
        )
    assert secret not in caplog.text and secret[8:24] not in caplog.text


async def test_guessing_keys_is_throttled(api, clean_db):
    jwt = await account(api, clean_db)
    key, _ = await api_key(api, jwt)
    statuses = []
    for n in range(21):
        response = await api.post(
            "/v1/check-url",
            json={"url": "https://jobs.example.com/x"},
            headers={"Authorization": f"Bearer wj_live_guess{n:040d}"},
        )
        statuses.append(response.json()["error_code"])
    assert statuses[:20] == ["API_KEY_INVALID"] * 20 and statuses[20] == "API_KEY_ATTEMPTS"
    # The throttle is per client address: even a valid key from this address waits
    blocked = await api.post(
        "/v1/check-url", json={"url": "https://jobs.example.com/x"}, headers=key
    )
    assert blocked.status_code == 429
