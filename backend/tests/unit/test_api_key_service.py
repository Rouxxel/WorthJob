"""API key secrets and hashing (ADR-0020)."""

import pytest

from src.services import api_key_service
from src.utils.errors import AppError

pytestmark = pytest.mark.unit


def test_secret_format_and_uniqueness():
    secrets = {api_key_service.generate_secret() for _ in range(50)}
    assert len(secrets) == 50
    assert all(s.startswith("wj_live_") and len(s) == 51 for s in secrets)


def test_hash_is_keyed_by_the_pepper(settings_env):
    settings_env(API_KEY_PEPPER="a" * 64)
    secret = api_key_service.generate_secret()
    first = api_key_service.hash_secret(secret)
    assert len(first) == 32 and first == api_key_service.hash_secret(secret)
    assert secret.encode() not in first
    settings_env(API_KEY_PEPPER="b" * 64)
    assert api_key_service.hash_secret(secret) != first, "rotating the pepper invalidates keys"


def test_missing_pepper(settings_env):
    settings_env(API_KEY_PEPPER="")
    with pytest.raises(AppError) as error:
        api_key_service.hash_secret("wj_live_x")
    assert error.value.status_code == 503


def test_pepper_rules(settings_env):
    with pytest.raises(Exception, match="API_KEY_PEPPER must be a random secret"):
        settings_env(API_KEY_PEPPER="short")
    with pytest.raises(Exception, match="API_KEY_PEPPER is required"):
        settings_env(
            MCP_ENABLED="true",
            APP_ENV="production",
            PUBLIC_BASE_URL="https://x.example",
            API_KEY_PEPPER="",
        )
    settings_env(
        MCP_ENABLED="true",
        APP_ENV="production",
        PUBLIC_BASE_URL="https://x.example",
        API_KEY_PEPPER="c" * 64,
    )
