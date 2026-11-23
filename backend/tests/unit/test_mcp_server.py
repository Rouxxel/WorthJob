"""MCP server (phase M0): tool surface, mounting at /mcp, feature flag and DNS-rebinding protection."""

import pytest
from fastapi.testclient import TestClient
from mcp import Client

from src.mcp_server.server import build_mcp_server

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


async def test_status_tool_in_memory():
    async with Client(build_mcp_server()) as client:
        tools = (await client.list_tools()).tools
        assert [t.name for t in tools] == ["worthjob_status"]
        assert tools[0].annotations.read_only_hint is True
        result = await client.call_tool("worthjob_status", {})
        assert result.structured_content["name"] == "WorthJob"
        assert result.structured_content["tools_available"] == ["worthjob_status"]


def _app(settings_env, **env):
    settings_env(**env)
    from main import create_app  # pylint: disable=import-outside-toplevel

    return create_app()


def test_mcp_disabled_by_default(settings_env):
    with TestClient(_app(settings_env), raise_server_exceptions=False) as client:
        assert client.post("/mcp/", json=_tools_list(), headers=MCP_HEADERS).status_code == 404


@pytest.mark.parametrize("path", ["/mcp", "/mcp/"])
def test_mcp_served_at_both_paths_without_redirect(settings_env, path):
    with TestClient(
        _app(settings_env, MCP_ENABLED="true"), raise_server_exceptions=False
    ) as client:
        response = client.post(
            path, json=_tools_list(), headers=MCP_HEADERS, follow_redirects=False
        )
        assert response.status_code == 200
        assert [t["name"] for t in response.json()["result"]["tools"]] == ["worthjob_status"]
        # The rest of the API is unaffected
        assert client.get("/health").status_code == 200
        assert client.get("/nope").json()["error_code"] == "NOT_FOUND"


def test_foreign_host_rejected_and_public_host_allowed(settings_env):
    app = _app(settings_env, MCP_ENABLED="true", PUBLIC_BASE_URL="https://worthjob.onrender.com")
    with TestClient(app, raise_server_exceptions=False) as client:
        evil = {**MCP_HEADERS, "Host": "evil.example"}
        assert client.post("/mcp/", json=_tools_list(), headers=evil).status_code == 421
        public = {**MCP_HEADERS, "Host": "worthjob.onrender.com"}
        assert client.post("/mcp/", json=_tools_list(), headers=public).status_code == 200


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
