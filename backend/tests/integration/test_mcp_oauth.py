"""Built-in OAuth 2.1 authorization server for MCP clients (MCP plan phase M7, ADR-0026)."""

import asyncio
import base64
import hashlib
import secrets
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from tests.integration.conftest import run_sql
from tests.integration.test_mcp_tools import rpc

pytestmark = pytest.mark.integration

EMAIL = "oauth.agent@company.co.uk"
PASSWORD = "Str0ng!Passw0rd"
REDIRECT = "http://127.0.0.1:33418/callback"


@pytest.fixture
async def api(clean_db, settings_env):
    from main import create_app  # pylint: disable=import-outside-toplevel
    from src.resources.db import engine as db_engine  # pylint: disable=import-outside-toplevel

    await db_engine.dispose_engine()
    settings_env(
        DATABASE_URL=clean_db,
        MCP_ENABLED="true",
        MCP_OAUTH_ENABLED="true",
        API_KEY_PEPPER="o" * 64,
        PUBLIC_BASE_URL="https://worthjob.onrender.com",
        ADMIN_EMAILS="boss@company.co.uk",
    )
    app = create_app()
    started, stop = asyncio.Event(), asyncio.Event()

    async def run_session_manager():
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


def pkce():
    verifier = secrets.token_urlsafe(48)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    )
    return verifier, challenge


async def account(api, clean_db, plan="mcp"):
    await api.post("/auth/register", json={"email": EMAIL, "password": PASSWORD})
    run_sql(clean_db, "UPDATE worthjob.users SET plan = %s WHERE email = %s", (plan, EMAIL))


async def register(api):
    response = await api.post(
        "/oauth/register", json={"client_name": "Test Agent", "redirect_uris": [REDIRECT]}
    )
    assert response.status_code == 201, response.text
    return response.json()["client_id"]


async def authorize(api, client_id, challenge, decision="allow", password=PASSWORD):
    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": REDIRECT,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "state": "xyz",
    }
    page = await api.get("/oauth/authorize", params=params)
    assert page.status_code == 200 and "Test Agent" in page.text
    assert page.headers["x-frame-options"] == "DENY"
    return await api.post(
        "/oauth/authorize",
        data={**params, "email": EMAIL, "password": password, "decision": decision},
    )


async def full_flow(api):
    client_id = await register(api)
    verifier, challenge = pkce()
    redirect = await authorize(api, client_id, challenge)
    assert redirect.status_code == 302
    query = parse_qs(urlsplit(redirect.headers["location"]).query)
    assert query["state"] == ["xyz"]
    tokens = await api.post(
        "/oauth/token",
        data={
            "grant_type": "authorization_code",
            "code": query["code"][0],
            "redirect_uri": REDIRECT,
            "client_id": client_id,
            "code_verifier": verifier,
        },
    )
    assert tokens.status_code == 200, tokens.text
    return client_id, query["code"][0], verifier, tokens.json()


async def test_discovery(api):
    server = (await api.get("/.well-known/oauth-authorization-server")).json()
    assert server["issuer"] == "https://worthjob.onrender.com"
    assert server["code_challenge_methods_supported"] == ["S256"]
    resource = (await api.get("/.well-known/oauth-protected-resource/mcp")).json()
    assert resource["authorization_servers"] == ["https://worthjob.onrender.com"]
    challenge = await rpc(api, None, "tools/list")
    assert (
        challenge.status_code == 401
        and "resource_metadata=" in challenge.headers["www-authenticate"]
    )


async def test_full_pkce_flow_refresh_and_revoke(api, clean_db):
    await account(api, clean_db)
    client_id, code, verifier, tokens = await full_flow(api)
    assert tokens["access_token"].startswith("wj_oat_") and tokens["refresh_token"].startswith(
        "wj_ort_"
    )
    assert (await rpc(api, tokens["access_token"], "tools/list")).status_code == 200
    # Codes are single-use
    reused = await api.post(
        "/oauth/token",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": REDIRECT,
            "client_id": client_id,
            "code_verifier": verifier,
        },
    )
    assert reused.json()["error"] == "invalid_grant"
    # Refresh rotates: the old pair stops working
    refreshed = (
        await api.post(
            "/oauth/token",
            data={
                "grant_type": "refresh_token",
                "refresh_token": tokens["refresh_token"],
                "client_id": client_id,
            },
        )
    ).json()
    assert (await rpc(api, tokens["access_token"], "tools/list")).status_code == 401
    again = await api.post(
        "/oauth/token",
        data={
            "grant_type": "refresh_token",
            "refresh_token": tokens["refresh_token"],
            "client_id": client_id,
        },
    )
    assert again.json()["error"] == "invalid_grant"
    assert (await rpc(api, refreshed["access_token"], "tools/list")).status_code == 200
    # Revocation
    assert (
        await api.post("/oauth/revoke", data={"token": refreshed["access_token"]})
    ).status_code == 200
    assert (await rpc(api, refreshed["access_token"], "tools/list")).status_code == 401
    assert run_sql(
        clean_db, "SELECT count(*) FROM worthjob.oauth_tokens WHERE revoked_at IS NULL"
    ) == [(0,)]


async def test_rejections(api, clean_db):
    await account(api, clean_db)
    client_id = await register(api)
    verifier, challenge = pkce()
    # Wrong verifier
    redirect = await authorize(api, client_id, challenge)
    code = parse_qs(urlsplit(redirect.headers["location"]).query)["code"][0]
    wrong = await api.post(
        "/oauth/token",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": REDIRECT,
            "client_id": client_id,
            "code_verifier": "x" * 50,
        },
    )
    assert wrong.json()["error"] == "invalid_grant"
    # Unregistered redirect URI: an error page, never a redirect
    bad = await api.get(
        "/oauth/authorize",
        params={
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": "https://evil.example/cb",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        },
    )
    assert bad.status_code == 400 and "location" not in bad.headers
    # Deny
    denied = await authorize(api, client_id, challenge, decision="deny")
    assert parse_qs(urlsplit(denied.headers["location"]).query)["error"] == ["access_denied"]
    # Wrong password: the page again, no code
    failed = await authorize(api, client_id, challenge, password="Wrong!Passw0rd")
    assert failed.status_code == 200 and "match a WorthJob account" in failed.text
    # Non-https redirect URIs can't be registered
    insecure = await api.post("/oauth/register", json={"redirect_uris": ["http://evil.example/cb"]})
    assert insecure.json()["error"] == "invalid_redirect_uri"
    assert verifier


async def test_mcp_plan_required(api, clean_db):
    await account(api, clean_db, plan="pro")
    client_id = await register(api)
    _, challenge = pkce()
    response = await authorize(api, client_id, challenge)
    assert response.status_code == 200 and "MCP plan" in response.text


async def test_admin_suspension_also_revokes_oauth_tokens(api, clean_db):
    await account(api, clean_db)
    _, _, _, tokens = await full_flow(api)
    assert (await rpc(api, tokens["access_token"], "tools/list")).status_code == 200
    admin = (
        await api.post("/auth/register", json={"email": "boss@company.co.uk", "password": PASSWORD})
    ).json()
    response = await api.post(
        "/analytics/admin/revoke-api-keys",
        json={"email": EMAIL},
        headers={"Authorization": f"Bearer {admin['access_token']}"},
    )
    assert response.json() == {"revoked": 0, "oauth_tokens_revoked": 1}
    assert (await rpc(api, tokens["access_token"], "tools/list")).status_code == 401
    refresh = await api.post(
        "/oauth/token",
        data={
            "grant_type": "refresh_token",
            "refresh_token": tokens["refresh_token"],
            "client_id": "x",
        },
    )
    assert refresh.status_code in (400, 401)
