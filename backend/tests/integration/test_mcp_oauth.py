"""OAuth 2.1 for MCP with Supabase Auth as the authorization server (MCP plan phase M7)."""

import asyncio
import time

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from src.services import oauth_service
from src.services.investigation_runner import get_runner
from tests.integration.conftest import run_sql
from tests.integration.test_mcp_tools import call_tool, rpc

pytestmark = pytest.mark.integration

ISSUER = "https://abcdefghijklmnopqrst.supabase.co/auth/v1"
PRIVATE_KEY = ec.generate_private_key(ec.SECP256R1())
EMAIL = "oauth.agent@company.co.uk"


def token(email=EMAIL, **overrides):
    claims = {
        "iss": ISSUER,
        "aud": "authenticated",
        "sub": "5b1c5a0e-1111-4c5a-9f00-000000000001",
        "email": email,
        "role": "authenticated",
        "client_id": "mcp-client-1",
        "exp": int(time.time()) + 600,
        **overrides,
    }
    return jwt.encode(claims, PRIVATE_KEY, algorithm="ES256", headers={"kid": "test-key"})


@pytest.fixture
async def api(clean_db, settings_env, monkeypatch):
    """MCP with OAuth on; the Supabase JWKS lookup returns the test key."""
    from main import create_app  # pylint: disable=import-outside-toplevel
    from src.resources.db import engine as db_engine  # pylint: disable=import-outside-toplevel

    async def signing_key(_token):
        return PRIVATE_KEY.public_key()

    monkeypatch.setattr(oauth_service, "_signing_key", signing_key)
    await db_engine.dispose_engine()
    settings_env(
        DATABASE_URL=clean_db,
        MCP_ENABLED="true",
        MCP_OAUTH_ENABLED="true",
        SUPABASE_AUTH_URL=ISSUER,
        API_KEY_PEPPER="o" * 64,
        PUBLIC_BASE_URL="https://worthjob.onrender.com",
        TEST_ACCOUNT_DOMAINS="example.com",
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


async def account(api, clean_db, email=EMAIL, plan="mcp"):
    response = await api.post(
        "/auth/register", json={"email": email, "password": "Str0ng!Passw0rd"}
    )
    run_sql(clean_db, "UPDATE worthjob.users SET plan = %s WHERE email = %s", (plan, email))
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def test_protected_resource_metadata_and_challenge(api):
    for path in (
        "/.well-known/oauth-protected-resource",
        "/.well-known/oauth-protected-resource/mcp",
    ):
        document = (await api.get(path)).json()
        assert document["resource"] == "https://worthjob.onrender.com/mcp"
        assert document["authorization_servers"] == [ISSUER]
    challenge = await rpc(api, None, "tools/list")
    assert challenge.status_code == 401
    assert (
        'resource_metadata="https://worthjob.onrender.com/.well-known/oauth-protected-resource/mcp"'
        in (challenge.headers["www-authenticate"])
    )


async def test_oauth_token_runs_tools_as_the_matching_account(api, clean_db, fake_fetch):
    await account(api, clean_db)
    listed = await rpc(api, token(), "tools/list")
    assert listed.status_code == 200
    result = await call_tool(
        api,
        token(email=EMAIL.upper()),
        "investigate_job",
        {"url": "https://jobs.example.com/oauth/1", "wait_seconds": 15},
    )
    assert not result.get("isError"), result
    assert result["structuredContent"]["report"]["status"] == "completed"
    await get_runner().wait_idle()
    assert run_sql(clean_db, "SELECT source, api_key_id FROM worthjob.investigations") == [
        ("api", None)
    ]


async def test_rejected_tokens(api, clean_db):
    await account(api, clean_db)
    await account(api, clean_db, email="pro.only@company.co.uk", plan="pro")
    hs256 = jwt.encode(
        {
            "iss": ISSUER,
            "aud": "authenticated",
            "sub": "x",
            "email": EMAIL,
            "exp": int(time.time()) + 600,
        },
        "s" * 64,
    )
    cases = {
        "expired": (token(exp=int(time.time()) - 10), 401, "OAUTH_TOKEN_INVALID"),
        "wrong issuer": (token(iss="https://evil.supabase.co/auth/v1"), 401, "OAUTH_TOKEN_INVALID"),
        "wrong audience": (token(aud="anon"), 401, "OAUTH_TOKEN_INVALID"),
        "symmetric": (hs256, 401, "OAUTH_TOKEN_INVALID"),
        "unknown account": (token(email="stranger@company.co.uk"), 403, "OAUTH_ACCOUNT_NOT_FOUND"),
        "no MCP plan": (token(email="pro.only@company.co.uk"), 403, "MCP_PLAN_REQUIRED"),
    }
    for name, (bearer, status, code) in cases.items():
        response = await rpc(api, bearer, "tools/list")
        assert (response.status_code, response.json()["error_code"]) == (status, code), name


async def test_api_keys_still_work_with_oauth_on(api, clean_db):
    jwt_headers = await account(api, clean_db)
    secret = (await api.post("/api-keys", json={"name": "k"}, headers=jwt_headers)).json()["secret"]
    assert (await rpc(api, secret, "tools/list")).status_code == 200
