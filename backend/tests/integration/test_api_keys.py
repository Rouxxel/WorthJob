"""API keys and the separate MCP quota (MCP plan phase M1, ADR-0020, ADR-0021)."""

import logging
import uuid
from datetime import UTC, datetime

import pytest

from src.services import api_key_service, mcp_quota_service
from src.utils.errors import AppError
from tests.integration.conftest import run_sql

pytestmark = pytest.mark.integration

PASSWORD = "Str0ng!Passw0rd"
PEPPER = "p" * 64


@pytest.fixture
def pepper(settings_env):
    """API keys need API_KEY_PEPPER."""
    settings_env(API_KEY_PEPPER=PEPPER, ADMIN_EMAILS="boss@company.co.uk")


async def signed_in(api, email):
    token = (await api.post("/auth/register", json={"email": email, "password": PASSWORD})).json()[
        "access_token"
    ]
    return {"Authorization": f"Bearer {token}"}


async def mcp_user(api, clean_db, email="agent.owner@company.co.uk"):
    headers = await signed_in(api, email)
    run_sql(clean_db, f"UPDATE worthjob.users SET plan = 'mcp' WHERE email = '{email}'")
    return headers


async def test_key_lifecycle(api, clean_db, pepper, caplog):
    headers = await mcp_user(api, clean_db)
    me = (await api.get("/users/me", headers=headers)).json()["plan"]
    assert (me["id"], me["mcp_access"], me["daily_limit"]) == ("mcp", True, None)
    assert me["mcp_limits"]["max_api_keys"] == 5

    with caplog.at_level(logging.DEBUG):
        created = await api.post("/api-keys", json={"name": " n8n flow "}, headers=headers)
    assert created.status_code == 201
    body = created.json()
    secret = body["secret"]
    assert secret.startswith("wj_live_") and len(secret) == 8 + 43
    assert body["prefix"] == secret[:12] and body["name"] == "n8n flow"
    assert body["scopes"] == ["investigations:read", "investigations:write"] and body["active"]
    # The secret appears in this response only: never in logs, lists or the database
    assert secret not in caplog.text
    listed = (await api.get("/api-keys", headers=headers)).json()
    assert [k["id"] for k in listed] == [body["id"]] and "secret" not in listed[0]
    stored = run_sql(clean_db, "SELECT prefix, length(key_hash) FROM worthjob.api_keys")
    assert stored == [(secret[:12], 32)]
    assert not run_sql(
        clean_db, f"SELECT 1 FROM worthjob.api_keys WHERE key_hash::text LIKE '%{secret[12:20]}%'"
    )

    # Revoking works once, then is harmless; the key stops authenticating
    assert (await api.delete(f"/api-keys/{body['id']}", headers=headers)).status_code == 204
    assert (await api.delete(f"/api-keys/{body['id']}", headers=headers)).status_code == 204
    assert (await api.get("/api-keys", headers=headers)).json()[0]["active"] is False


async def test_only_mcp_plan_and_admins_can_create_keys(api, clean_db, pepper):
    pro = await signed_in(api, "pro.user@company.co.uk")
    run_sql(
        clean_db, "UPDATE worthjob.users SET plan = 'pro' WHERE email = 'pro.user@company.co.uk'"
    )
    refused = await api.post("/api-keys", json={"name": "x"}, headers=pro)
    assert refused.status_code == 403 and refused.json()["error_code"] == "MCP_PLAN_REQUIRED"
    assert (await api.get("/users/me", headers=pro)).json()["plan"]["mcp_access"] is False
    # Listing and usage still work without MCP access (so keys can always be revoked)
    assert (await api.get("/api-keys", headers=pro)).json() == []
    assert (await api.get("/api-keys/usage", headers=pro)).json()["mcp_access"] is False

    admin = await signed_in(api, "boss@company.co.uk")
    assert (await api.post("/api-keys", json={"name": "admin"}, headers=admin)).status_code == 201


async def test_key_limit_scopes_and_ownership(api, clean_db, pepper):
    owner = await mcp_user(api, clean_db)
    ids = []
    for n in range(5):
        response = await api.post(
            "/api-keys", json={"name": f"k{n}", "scopes": ["investigations:read"]}, headers=owner
        )
        assert response.status_code == 201 and response.json()["scopes"] == ["investigations:read"]
        ids.append(response.json()["id"])
    sixth = await api.post("/api-keys", json={"name": "k5"}, headers=owner)
    assert sixth.status_code == 409 and sixth.json()["error_code"] == "API_KEY_LIMIT"
    # A revoked key frees a slot
    await api.delete(f"/api-keys/{ids[0]}", headers=owner)
    assert (await api.post("/api-keys", json={"name": "k5"}, headers=owner)).status_code == 201
    # Unknown scope / extra fields are rejected
    bad = await api.post("/api-keys", json={"name": "x", "scopes": ["admin"]}, headers=owner)
    assert bad.status_code == 422
    # Another user's key looks exactly like a missing one
    other = await signed_in(api, "someone.else@company.co.uk")
    foreign = await api.delete(f"/api-keys/{ids[1]}", headers=other)
    missing = await api.delete(f"/api-keys/{uuid.uuid4()}", headers=other)
    assert foreign.status_code == missing.status_code == 404
    assert foreign.json()["error_code"] == missing.json()["error_code"] == "API_KEY_NOT_FOUND"


async def test_authenticate(api, clean_db, pepper):
    from src.resources.db.engine import get_sessionmaker  # pylint: disable=import-outside-toplevel

    owner = await mcp_user(api, clean_db)
    created = (await api.post("/api-keys", json={"name": "auth"}, headers=owner)).json()
    async with get_sessionmaker()() as session:
        key, user = await api_key_service.authenticate(session, created["secret"])
        assert str(key.id) == created["id"] and user.email == "agent.owner@company.co.uk"
        assert key.last_used_at is not None
        for wrong in ("wj_live_nope", "not-a-key", created["secret"] + "x"):
            with pytest.raises(AppError) as error:
                await api_key_service.authenticate(session, wrong)
            assert error.value.error_code == "API_KEY_INVALID"
    # Downgraded owner: the key is valid but MCP access is gone
    run_sql(clean_db, "UPDATE worthjob.users SET plan = 'pro'")
    async with get_sessionmaker()() as session:
        with pytest.raises(AppError) as error:
            await api_key_service.authenticate(session, created["secret"])
        assert error.value.error_code == "MCP_PLAN_REQUIRED"
    run_sql(clean_db, "UPDATE worthjob.users SET plan = 'mcp'")
    await api.delete(f"/api-keys/{created['id']}", headers=owner)
    async with get_sessionmaker()() as session:
        with pytest.raises(AppError) as error:
            await api_key_service.authenticate(session, created["secret"])
        assert error.value.error_code == "API_KEY_INVALID"


async def test_missing_pepper_disables_keys(api, clean_db, settings_env):
    settings_env(API_KEY_PEPPER="")
    owner = await mcp_user(api, clean_db)
    response = await api.post("/api-keys", json={"name": "x"}, headers=owner)
    assert response.status_code == 503 and response.json()["error_code"] == "API_KEYS_UNAVAILABLE"


async def test_mcp_quota_is_separate_from_extension_analyses(api, clean_db, pepper, fake_fetch):
    from src.resources.db.engine import get_sessionmaker  # pylint: disable=import-outside-toplevel
    from src.services.investigation_runner import get_runner  # pylint: disable=import-outside-toplevel

    owner = await mcp_user(api, clean_db)
    # An extension analysis doesn't use MCP units
    await api.post("/jobs/analyze", json={"url": "https://jobs.example.com/q/1"}, headers=owner)
    await get_runner().wait_idle()
    usage = (await api.get("/api-keys/usage", headers=owner)).json()
    assert (usage["units_today"], usage["units_month"], usage["running"]) == (0, 0, 0)
    assert (usage["daily_units"], usage["monthly_units"], usage["max_concurrent"]) == (100, 2000, 3)

    # API investigations (phase M3 creates them) count as units; mark existing rows as API ones
    run_sql(
        clean_db, "UPDATE worthjob.investigations SET source = 'api', analysis_mode = 'evidence'"
    )
    usage = (await api.get("/api-keys/usage", headers=owner)).json()
    assert (usage["units_today"], usage["units_month"]) == (1, 1)
    # ...and no longer count against the extension's daily analyses
    assert (await api.get("/users/me", headers=owner)).json()["plan"]["used_today"] == 0

    async with get_sessionmaker()() as session:
        from src.resources.db.orm import UserOrm  # pylint: disable=import-outside-toplevel
        from sqlalchemy import select  # pylint: disable=import-outside-toplevel

        user = await session.scalar(
            select(UserOrm).where(UserOrm.email == "agent.owner@company.co.uk")
        )
        assert (await mcp_quota_service.check_can_investigate(session, user)).units_today == 1
        limits = {"daily_units": 1, "monthly_units": 2000, "max_concurrent": 3, "max_api_keys": 5}
        from src.core_specs.configuration.config_loader import config_loader  # pylint: disable=import-outside-toplevel

        original = config_loader["plans"]["mcp"]["mcp"]
        config_loader["plans"]["mcp"]["mcp"] = limits
        try:
            with pytest.raises(AppError) as error:
                await mcp_quota_service.check_can_investigate(session, user)
            assert error.value.status_code == 429 and error.value.error_code == "MCP_QUOTA_EXCEEDED"
            config_loader["plans"]["mcp"]["mcp"] = {**limits, "daily_units": 10, "monthly_units": 1}
            with pytest.raises(AppError) as error:
                await mcp_quota_service.check_can_investigate(session, user)
            assert "this month" in error.value.message
            run_sql(clean_db, "UPDATE worthjob.investigations SET status = 'fetching'")
            config_loader["plans"]["mcp"]["mcp"] = {
                **limits,
                "daily_units": 10,
                "max_concurrent": 1,
            }
            with pytest.raises(AppError) as error:
                await mcp_quota_service.check_can_investigate(session, user)
            assert error.value.error_code == "MCP_CONCURRENCY_LIMIT"
        finally:
            config_loader["plans"]["mcp"]["mcp"] = original


def test_quota_reset_times():
    now = datetime(2026, 12, 31, 15, 0, tzinfo=UTC)
    assert mcp_quota_service._next_month(now) == datetime(2027, 1, 1, tzinfo=UTC)  # pylint: disable=protected-access
    assert mcp_quota_service._month(now) == datetime(2026, 12, 1, tzinfo=UTC)  # pylint: disable=protected-access


async def test_admin_can_revoke_an_accounts_keys_and_sees_mcp_metrics(api, clean_db, pepper):
    owner = await mcp_user(api, clean_db)
    for n in range(2):
        await api.post("/api-keys", json={"name": f"k{n}"}, headers=owner)
    plain = await signed_in(api, "plain.user@company.co.uk")
    denied = await api.post(
        "/analytics/admin/revoke-api-keys",
        json={"email": "agent.owner@company.co.uk"},
        headers=plain,
    )
    assert denied.status_code == 403
    admin = await signed_in(api, "boss@company.co.uk")
    metrics = (await api.get("/analytics/admin", headers=admin)).json()["mcp"]
    assert (metrics["mcp_plan_users"], metrics["active_api_keys"]) == (1, 2)
    assert (metrics["units_per_day"], metrics["top_keys"], metrics["cache_hit_rate"]) == (
        [],
        [],
        None,
    )
    revoked = await api.post(
        "/analytics/admin/revoke-api-keys",
        json={"email": "Agent.Owner@company.co.uk"},
        headers=admin,
    )
    assert revoked.json() == {"revoked": 2, "oauth_tokens_revoked": 0}
    assert all(not k["active"] for k in (await api.get("/api-keys", headers=owner)).json())
    assert (
        await api.post(
            "/analytics/admin/revoke-api-keys",
            json={"email": "nobody@company.co.uk"},
            headers=admin,
        )
    ).json() == {"revoked": 0, "oauth_tokens_revoked": 0}
