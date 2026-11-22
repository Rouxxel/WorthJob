"""
Live-test fixtures: opt in to the real providers from ``backend/.env``.

The main test suite never reads ``.env``. Live tests (``pytest -m live``) copy
**only** the provider settings (``LLM_PROVIDER``, ``RESEARCH_PROVIDER``,
``GEMINI_*``, ``TAVILY_*``) into the test environment; the database, storage
and secrets stay isolated.
"""

import os

import pytest
from dotenv import dotenv_values

from src.core_specs.configuration.settings import DEFAULT_ENV_FILE, get_settings

_PROVIDER_KEYS = ("LLM_PROVIDER", "RESEARCH_PROVIDER")
_PROVIDER_PREFIXES = ("GEMINI_", "TAVILY_")


@pytest.fixture(autouse=True)
def real_providers(monkeypatch):
    values = dotenv_values(DEFAULT_ENV_FILE) if DEFAULT_ENV_FILE.exists() else {}
    for key, value in values.items():
        if value and (key in _PROVIDER_KEYS or key.startswith(_PROVIDER_PREFIXES)):
            monkeypatch.setenv(key, value)
    # Try another model without editing .env, e.g. LIVE_GEMINI_MODEL=gemini-3.5-flash
    if os.environ.get("LIVE_GEMINI_MODEL"):
        monkeypatch.setenv("GEMINI_MODEL", os.environ["LIVE_GEMINI_MODEL"])
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
