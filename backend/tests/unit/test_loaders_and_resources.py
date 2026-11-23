"""Unit tests for config/data loaders (T6), the logger, Redis helpers and the DB engine."""

import importlib
import logging

import pytest

from src.core_specs.configuration import config_loader as config_module
from src.core_specs.data import data_loader as data_module
from src.resources.cache import redis_client, redis_service
from src.resources.db import engine as db_engine
from src.utils import custom_logger

pytestmark = pytest.mark.unit


def test_loaders_work_from_any_working_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    config = importlib.reload(config_module).config_loader
    data = importlib.reload(data_module).data_loader
    assert config["logging"]["log_file_name"] == "worthjob_api"
    assert "health_endpoint" in config["endpoints"]
    assert data["product"]["name"] == "WorthJob"


def test_config_has_only_worthjob_endpoints():
    endpoints = config_module.config_loader["endpoints"]
    assert set(endpoints) == {
        "root_directory_endpoint",
        "health_endpoint",
        "auth_register",
        "auth_login",
        "users_me",
        "jobs_analyze",
        "jobs_status",
        "jobs_manual_input",
        "reports_get",
        "profile_get",
        "profile_update",
        "profile_questionnaire",
        "profile_preferences",
        "profile_cv_upload",
        "profile_cv_get",
        "profile_cv_delete",
        "reports_list",
        "reports_delete",
        "reports_feedback",
        "analytics_events",
        "analytics_admin",
        "users_delete_me",
        "api_keys_create",
        "api_keys_list",
        "api_keys_revoke",
        "api_keys_usage",
        "v1_investigations_create",
        "v1_investigations_get",
        "v1_evidence_get",
        "v1_check_url",
        "v1_schema",
        "analytics_admin_revoke_keys",
        "oauth_register",
        "oauth_authorize",
        "oauth_token",
        "oauth_revoke",
    }


@pytest.mark.parametrize("name", sorted(config_module.config_loader["endpoints"]))
def test_every_endpoint_rate_limit_parses(name):
    """slowapi silently ignores limits it cannot parse (the original "5/m" values did nothing)."""
    from limits import parse  # pylint: disable=import-outside-toplevel

    cfg = config_module.config_loader["endpoints"][name]
    item = parse(f"{cfg['request_limit']}/{cfg['unit_of_time_for_limit']}")
    assert item.amount == cfg["request_limit"]


@pytest.mark.parametrize("module", [config_module, data_module])
def test_loader_missing_or_invalid_file(module, tmp_path):
    reader = (
        module.read_data_from_config_json
        if module is config_module
        else module.read_data_from_data_json
    )
    assert reader(str(tmp_path / "missing.json"), exit_on_error=False) is None
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert reader(str(bad), exit_on_error=False) is None
    with pytest.raises(SystemExit):
        reader(str(bad), exit_on_error=True)


def test_logger_shutdown_closes_handlers():
    logger = custom_logger.log_handler
    handler = logging.NullHandler()
    logger.addHandler(handler)
    custom_logger.shutdown_logger()
    assert handler not in logger.handlers


def test_redis_disabled_helpers_are_safe():
    assert redis_client.get_redis_status() == "disabled"
    assert redis_service.cache_get("k") is None
    assert redis_service.cache_set("k", {"a": 1}, 10) is False
    assert redis_service.cache_delete("k") is False
    redis_client.close_redis()


class _FakeRedis:
    def __init__(self, fail=False):
        self.store = {}
        self.fail = fail

    def ping(self):
        if self.fail:
            raise ConnectionError("down")
        return True

    def get(self, key):
        if self.fail:
            raise ConnectionError("down")
        return self.store.get(key)

    def setex(self, key, _ttl, value):
        if self.fail:
            raise ConnectionError("down")
        self.store[key] = value

    def delete(self, key):
        if self.fail:
            raise ConnectionError("down")
        self.store.pop(key, None)

    def close(self):
        if self.fail:
            raise ConnectionError("down")


def test_redis_helpers_with_client(monkeypatch):
    fake = _FakeRedis()
    monkeypatch.setattr(redis_service, "redis_client", fake)
    monkeypatch.setattr(redis_client, "redis_client", fake)
    monkeypatch.setattr(redis_client, "REDIS_ENABLED", True)
    assert redis_service.cache_set("k", {"a": 1}, 10) is True
    assert redis_service.cache_get("k") == {"a": 1}
    assert redis_service.cache_get("missing") is None
    assert redis_service.cache_delete("k") is True
    assert redis_client.get_redis_status() == "connected"
    redis_client.close_redis()

    broken = _FakeRedis(fail=True)
    monkeypatch.setattr(redis_service, "redis_client", broken)
    monkeypatch.setattr(redis_client, "redis_client", broken)
    assert redis_service.cache_get("k") is None
    assert redis_service.cache_set("k", 1, 10) is False
    assert redis_service.cache_delete("k") is False
    assert redis_client.get_redis_status() == "unavailable"
    redis_client.close_redis()

    monkeypatch.setattr(redis_client, "redis_client", None)
    assert redis_client.get_redis_status() == "unavailable"


async def test_engine_not_configured(settings_env):
    await db_engine.dispose_engine()
    settings_env(DATABASE_URL=None)
    assert db_engine.get_engine() is None
    assert db_engine.get_sessionmaker() is None
    assert await db_engine.check_database(1) == "not_configured"


async def test_engine_created_lazily_and_unreachable_db_reports_unavailable(settings_env):
    await db_engine.dispose_engine()
    settings_env(DATABASE_URL="postgresql://postgres:pw@127.0.0.1:1/postgres")
    engine = db_engine.get_engine()
    assert engine is not None
    assert db_engine.get_engine() is engine
    assert db_engine.get_sessionmaker() is not None
    assert engine.url.drivername == "postgresql+psycopg"
    assert await db_engine.check_database(2) == "unavailable"
    await db_engine.dispose_engine()
    assert db_engine._engine is None  # pylint: disable=protected-access
