"""MCP server: tool surface, mounting at /mcp, feature flag and the API-key gate (phases M0, M4)."""

import pytest
from fastapi.testclient import TestClient
from mcp import Client

from src.mcp_server.server import TOOL_NAMES, build_mcp_server

pytestmark = pytest.mark.unit

MCP_HEADERS = {
    "Host": "localhost",
    "Content-Type": "application/json",
    "Accept": "application/json, text/event-stream",
    "Mcp-Protocol-Version": "2026-07-28",
    # Required by revision 2026-07-28: must match the JSON-RPC method in the body
    "Mcp-Method": "tools/list",
}


def _tools_list():
    meta = {
        "io.modelcontextprotocol/protocolVersion": "2026-07-28",
        "io.modelcontextprotocol/clientCapabilities": {},
    }
    return {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {"_meta": meta}}


async def test_surface_in_memory():
    async with Client(build_mcp_server()) as client:
        tools = {t.name: t for t in (await client.list_tools()).tools}
        assert sorted(tools) == sorted(TOOL_NAMES)
        assert tools["investigate_job"].annotations.read_only_hint is False
        assert tools["investigate_job"].annotations.open_world_hint is True
        for name in ("check_job_url", "get_investigation", "get_evidence", "worthjob_status"):
            assert tools[name].annotations.read_only_hint is True
        assert tools["investigate_job"].output_schema["properties"]["report"]
        resources = sorted(str(r.uri) for r in (await client.list_resources()).resources)
        assert resources == ["worthjob://methodology/trust", "worthjob://schema/investigation"]
        assert [p.name for p in (await client.list_prompts()).prompts] == ["screen_jobs"]
        status = await client.call_tool("worthjob_status", {})
        assert status.structured_content["tools_available"] == TOOL_NAMES
        # Without HTTP headers there's no API key: investigation tools refuse cleanly
        refused = await client.call_tool("check_job_url", {"url": "https://jobs.example.com/x"})
        assert refused.is_error and "API_KEY_REQUIRED" in refused.content[0].text


def _app(settings_env, **env):
    settings_env(**env)
    from main import create_app  # pylint: disable=import-outside-toplevel

    return create_app()


def test_mcp_disabled_by_default(settings_env):
    with TestClient(_app(settings_env), raise_server_exceptions=False) as client:
        assert client.post("/mcp/", json=_tools_list(), headers=MCP_HEADERS).status_code == 404
        assert client.get("/v1/schema/investigation.json").status_code == 404


@pytest.mark.parametrize("path", ["/mcp", "/mcp/"])
@pytest.mark.parametrize("authorization", [None, "Bearer", "Basic abc", "Bearer not-a-key"])
def test_mcp_requires_an_api_key(settings_env, path, authorization):
    app = _app(settings_env, MCP_ENABLED="true", API_KEY_PEPPER="p" * 64)
    headers = {**MCP_HEADERS, **({"Authorization": authorization} if authorization else {})}
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post(path, json=_tools_list(), headers=headers, follow_redirects=False)
        assert response.status_code in {401, 503}, response.text
        if response.status_code == 401:
            assert response.headers["www-authenticate"].startswith("Bearer")
            assert response.json()["error_code"] in {"API_KEY_REQUIRED", "API_KEY_INVALID"}
        # The rest of the API is unaffected
        assert client.get("/health").status_code == 200
        assert client.get("/nope").json()["error_code"] == "NOT_FOUND"


def test_production_requires_public_base_url(settings_env):
    with pytest.raises(Exception, match="PUBLIC_BASE_URL is required"):
        settings_env(MCP_ENABLED="true", APP_ENV="production")
    assert settings_env(
        MCP_ENABLED="true",
        APP_ENV="production",
        PUBLIC_BASE_URL="https://worthjob.onrender.com/",
        API_KEY_PEPPER="p" * 64,
    ).mcp_allowed_hosts == [
        "localhost",
        "localhost:*",
        "127.0.0.1",
        "127.0.0.1:*",
        "worthjob.onrender.com",
        "worthjob.onrender.com:*",
    ]
