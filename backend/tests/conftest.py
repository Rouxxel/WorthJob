"""
#############################################################################
### Shared test fixtures
###
### @file conftest.py
### @author WorthJob team
### @date 2026
#############################################################################

Test environment rules (documentation/TESTING.md):

* ``backend/.env`` is NEVER read (``ENV_FILE`` is empty), so tests can never
  reach the Supabase project or spend Gemini/Tavily quota.
* AI and research providers are forced to ``fake``; storage is local.
* Unit tests may not open network connections (except loopback).
* Integration tests use ``TEST_DATABASE_URL`` (a throwaway local Postgres
  container); they are skipped when it is not set.
"""

# Native imports
import asyncio
import os
import secrets
import socket
import sys

# Safe, deterministic environment BEFORE any application module is imported
_TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "")
for _name in list(os.environ):
    if _name.startswith(("SUPABASE_", "GEMINI_", "TAVILY_", "APIFY_", "REDDIT_")) or _name in (
        "DATABASE_URL",
        "MIGRATIONS_DATABASE_URL",
    ):
        del os.environ[_name]
os.environ.update(
    {
        "ENV_FILE": "",
        "APP_ENV": "test",
        "JWT_SECRET": secrets.token_urlsafe(48),
        "LLM_PROVIDER": "fake",
        "RESEARCH_PROVIDER": "fake",
        "STORAGE_BACKEND": "local",
        "REDIS_ENABLED": "false",
        "LOG_LEVEL": "warning",
        "ALLOWED_ORIGINS": "http://localhost:8000,chrome-extension://testextensionid",
    }
)

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

# Third-party imports
import pytest
from fastapi.testclient import TestClient

# Other files imports
from src.core_specs.configuration.settings import get_settings

_LOOPBACK = {"127.0.0.1", "::1", "localhost"}


@pytest.fixture(autouse=True)
def _block_network_for_unit_tests(request, monkeypatch):
    """Fail any non-loopback socket connection in tests marked ``unit``."""
    if request.node.get_closest_marker("unit") is None:
        return
    original_connect = socket.socket.connect

    def guarded_connect(sock, address):
        host = address[0] if isinstance(address, tuple) else address
        if host not in _LOOPBACK:
            raise RuntimeError(f"Network access is blocked in unit tests (tried {host!r})")
        return original_connect(sock, address)

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)


@pytest.fixture(autouse=True)
def _reset_rate_limits():
    """Rate-limit counters are in memory; reset them so tests stay independent."""
    from src.utils.limiter import limiter  # pylint: disable=import-outside-toplevel

    limiter.reset()


@pytest.fixture(autouse=True)
def _fast_pipeline(monkeypatch):
    """No artificial stage delay, and a fresh background runner per test (per event loop)."""
    from src.core_specs.configuration.config_loader import config_loader  # pylint: disable=import-outside-toplevel
    from src.services import api_key_service, investigation_runner  # pylint: disable=import-outside-toplevel

    monkeypatch.setitem(config_loader["investigations"], "stub_stage_delay_seconds", 0)
    investigation_runner.reset_runner()
    api_key_service.reset_auth_failures()
    yield
    investigation_runner.reset_runner()
    api_key_service.reset_auth_failures()


@pytest.fixture
def settings_env(monkeypatch):
    """
    Change environment variables for one test and rebuild cached settings.

    Usage: ``settings_env(JWT_SECRET="...")`` returns the fresh Settings.
    """

    def apply(**values):
        for key, value in values.items():
            if value is None:
                monkeypatch.delenv(key, raising=False)
            else:
                monkeypatch.setenv(key, value)
        get_settings.cache_clear()
        return get_settings()

    yield apply
    get_settings.cache_clear()


@pytest.fixture
def app():
    """A fresh application instance."""
    from main import create_app  # pylint: disable=import-outside-toplevel

    return create_app()


@pytest.fixture
def client(app):
    """HTTP client for the app; server errors become 500 responses, not exceptions."""
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def storage_root(tmp_path):
    """A private temporary directory standing in for the local CV storage root."""
    root = tmp_path / "storage"
    root.mkdir()
    return root


@pytest.fixture
def test_database_url():
    """URL of the throwaway integration-test database (skips when not configured)."""
    if not _TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL is not set (start backend/docker-compose.test.yml)")
    return _TEST_DATABASE_URL


@pytest.fixture
async def db_app(test_database_url, settings_env):
    """App wired to the integration-test database; engine disposed afterwards."""
    from main import create_app  # pylint: disable=import-outside-toplevel
    from src.resources.db import engine as db_engine  # pylint: disable=import-outside-toplevel

    await db_engine.dispose_engine()
    settings_env(DATABASE_URL=test_database_url)
    yield create_app()
    await db_engine.dispose_engine()
