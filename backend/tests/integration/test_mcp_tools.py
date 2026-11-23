"""MCP tools over real Streamable HTTP with API keys (MCP plan phase M4)."""

import asyncio
import json
import logging

import httpx
import pytest

from src.core_specs.configuration.config_loader import config_loader
from src.models.public_models import EvidenceReportV1
from src.services.investigation_runner import get_runner
from tests.integration.conftest import run_sql

pytestmark = pytest.mark.integration

PASSWORD = "Str0ng!Passw0rd"
OWNER = "mcp.agent@company.co.uk"
META = {
    "io.modelcontextprotocol/protocolVersion": "2026-07-28",
    "io.modelcontextprotocol/clientCapabilities": {},
}
NAME_PARAM = {"tools/call": "name", "prompts/get": "name", "resources/read": "uri"}


@pytest.fixture
async def api(clean_db, settings_env):
    """App with MCP enabled; the MCP session manager runs as the host lifespan would run it."""
    from main import create_app  # pylint: disable=import-outside-toplevel
    from src.resources.db import engine as db_engine  # pylint: disable=import-outside-toplevel

    await db_engine.dispose_engine()
    settings_env(
        DATABASE_URL=clean_db,
        MCP_ENABLED="true",
        API_KEY_PEPPER="m" * 64,
        PUBLIC_BASE_URL="https://worthjob.onrender.com",
        TEST_ACCOUNT_DOMAINS="example.com",
    )
    app = create_app()
    started, stop = asyncio.Event(), asyncio.Event()

    async def run_session_manager():
        # Entered and exited in this one task (anyio task groups require it)
        async with app.state.mcp_server.session_manager.run():
            started.set()
            await stop.wait()

    manager = asyncio.create_task(run_session_manager())
    await started.wait()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as client:
        yield client
    stop.set()
    await manager
    await db_engine.dispose_engine()


async def key_for(api, clean_db, email=OWNER, scopes=None):
    jwt = (await api.post("/auth/register", json={"email": email, "password": PASSWORD})).json()
    jwt = {"Authorization": f"Bearer {jwt['access_token']}"}
    run_sql(clean_db, "UPDATE worthjob.users SET plan = 'mcp' WHERE email = %s", (email,))
    body = {"name": "agent", **({"scopes": scopes} if scopes else {})}
    created = (await api.post("/api-keys", json=body, headers=jwt)).json()
    return created["secret"], created["id"], jwt


async def rpc(api, secret, method, params=None, host="localhost"):
    params = {**(params or {}), "_meta": META}
    headers = {
        "Host": host,
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "Mcp-Protocol-Version": "2026-07-28",
        "Mcp-Method": method,
    }
    if method in NAME_PARAM:
        headers["Mcp-Name"] = params[NAME_PARAM[method]]
    if secret:
        headers["Authorization"] = f"Bearer {secret}"
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    return await api.post("/mcp", json=body, headers=headers)


async def call_tool(api, secret, name, arguments):
    response = await rpc(api, secret, "tools/call", {"name": name, "arguments": arguments})
    assert response.status_code == 200, response.text
    return response.json()["result"]


async def test_tools_list_hosts_and_gate(api, clean_db):
    secret, key_id, jwt = await key_for(api, clean_db)
    listed = await rpc(api, secret, "tools/list")
    assert listed.status_code == 200
    assert {t["name"] for t in listed.json()["result"]["tools"]} >= {
        "investigate_job",
        "check_job_url",
    }
    assert (await rpc(api, secret, "tools/list", host="worthjob.onrender.com")).status_code == 200
    assert (await rpc(api, secret, "tools/list", host="evil.example")).status_code == 421
    # A revoked key is stopped at the gate with 401 + WWW-Authenticate
    await api.delete(f"/api-keys/{key_id}", headers=jwt)
    revoked = await rpc(api, secret, "tools/list")
    assert revoked.status_code == 401 and revoked.headers["www-authenticate"].startswith("Bearer")


async def test_investigate_job_end_to_end(api, clean_db, fake_fetch):
    secret, _, jwt = await key_for(api, clean_db)
    allowed = await call_tool(
        api, secret, "check_job_url", {"url": "https://jobs.example.com/mcp/1"}
    )
    assert allowed["structuredContent"]["allowed"] is True

    result = await call_tool(
        api,
        secret,
        "investigate_job",
        {"url": "https://jobs.example.com/mcp/1", "wait_seconds": 20},
    )
    assert not result.get("isError"), result
    content = result["structuredContent"]
    assert (content["units_charged"], content["reused"]) == (1, False)
    report = EvidenceReportV1.model_validate(content["report"])
    assert (report.status, report.trust.basis) == ("completed", "deterministic")

    investigation_id = content["investigation_id"]
    fetched = await call_tool(
        api, secret, "get_investigation", {"investigation_id": investigation_id}
    )
    assert fetched["structuredContent"]["investigation_id"] == investigation_id
    evidence = await call_tool(api, secret, "get_evidence", {"investigation_id": investigation_id})
    assert evidence["structuredContent"]["evidence"][0]["id"] == "ev_0"

    again = await call_tool(
        api, secret, "investigate_job", {"url": "https://jobs.example.com/mcp/1"}
    )
    assert (again["structuredContent"]["reused"], again["structuredContent"]["units_charged"]) == (
        True,
        0,
    )
    assert (await api.get("/api-keys/usage", headers=jwt)).json()["units_today"] == 1


async def test_tool_errors_are_plain(api, clean_db, fake_fetch, monkeypatch):
    secret, _, _ = await key_for(api, clean_db)
    linkedin = await call_tool(
        api, secret, "check_job_url", {"url": "https://www.linkedin.com/jobs/view/7"}
    )
    assert linkedin["structuredContent"]["code"] == "RETRIEVAL_MANUAL_ONLY"
    refused = await call_tool(
        api, secret, "investigate_job", {"url": "https://www.linkedin.com/jobs/view/7"}
    )
    assert refused["isError"] and "RETRIEVAL_MANUAL_ONLY" in refused["content"][0]["text"]
    missing = await call_tool(api, secret, "get_investigation", {"investigation_id": "not-a-uuid"})
    assert missing["isError"] and "INVESTIGATION_NOT_FOUND" in missing["content"][0]["text"]
    monkeypatch.setitem(config_loader["plans"]["mcp"]["mcp"], "daily_units", 0)
    over = await call_tool(
        api, secret, "investigate_job", {"url": "https://jobs.example.com/mcp/q", "wait_seconds": 0}
    )
    assert over["isError"] and "MCP_QUOTA_EXCEEDED" in over["content"][0]["text"]
    for result in (refused, missing, over):
        assert "Traceback" not in result["content"][0]["text"]


async def test_scopes_apply_to_tools(api, clean_db):
    secret, _, _ = await key_for(api, clean_db, scopes=["investigations:read"])
    refused = await call_tool(
        api, secret, "investigate_job", {"url": "https://jobs.example.com/mcp/s"}
    )
    assert refused["isError"] and "API_KEY_SCOPE" in refused["content"][0]["text"]


async def test_resources_and_prompt(api, clean_db):
    secret, _, _ = await key_for(api, clean_db)
    methodology = await rpc(api, secret, "resources/read", {"uri": "worthjob://methodology/trust"})
    assert "critical_flags" in methodology.json()["result"]["contents"][0]["text"]
    schema = await rpc(api, secret, "resources/read", {"uri": "worthjob://schema/investigation"})
    assert (
        json.loads(schema.json()["result"]["contents"][0]["text"])
        == EvidenceReportV1.model_json_schema()
    )
    prompt = await rpc(
        api, secret, "prompts/get", {"name": "screen_jobs", "arguments": {"criteria": "remote, EU"}}
    )
    text = prompt.json()["result"]["messages"][0]["content"]["text"]
    assert "check_job_url" in text and "remote, EU" in text and "untrusted" in text


async def test_keys_never_logged(api, clean_db, fake_fetch, caplog):
    secret, _, _ = await key_for(api, clean_db)
    with caplog.at_level(logging.DEBUG):
        await call_tool(
            api,
            secret,
            "investigate_job",
            {"url": "https://jobs.example.com/mcp/log", "wait_seconds": 5},
        )
        await rpc(api, "wj_live_wrong", "tools/list")
    await get_runner().wait_idle()
    assert secret not in caplog.text and secret[8:24] not in caplog.text
