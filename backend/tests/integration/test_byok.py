# ruff: noqa: F811
"""Full mode on the caller's own LLM key (MCP plan phase M8)."""

import logging

import pytest

from src.services import byok_service
from src.services.investigation_runner import get_runner
from src.services.providers.fake_llm_provider import FakeLLMProvider
from tests.integration.conftest import run_sql
from tests.integration.test_public_v1 import account, api, api_key  # noqa: F401  (fixture)

pytestmark = pytest.mark.integration

CALLER_KEY = "sk-caller-secret-0123456789"
FULL = {
    "url": "https://jobs.example.com/byok/1",
    "mode": "full",
    "llm": {"provider": "openai_compatible", "model": "m-1"},
}


@pytest.fixture
def caller_llm(monkeypatch):
    seen = []

    def provider_for(config):
        seen.append(config)
        return FakeLLMProvider()

    monkeypatch.setattr(byok_service, "provider_for", provider_for)
    return seen


async def test_full_mode_uses_the_callers_key_and_never_keeps_it(
    api, clean_db, fake_fetch, caller_llm, caplog
):  # noqa: F811
    key, _ = await api_key(api, await account(api, clean_db))
    with caplog.at_level(logging.DEBUG):
        started = await api.post(
            "/v1/investigations", json=FULL, headers={**key, "X-LLM-Api-Key": CALLER_KEY}
        )
        assert started.status_code == 202, started.text
        await get_runner().wait_idle()
        report = (
            await api.get(f"/v1/investigations/{started.json()['investigation_id']}", headers=key)
        ).json()
    assert report["status"] == "completed" and report["mode"] == "full"
    assert report["trust"]["basis"] == "llm" and report["recommendation"]["label"]
    assert [c.api_key for c in caller_llm] == [CALLER_KEY] and caller_llm[0].model == "m-1"
    assert CALLER_KEY not in caplog.text
    dump = run_sql(clean_db, "SELECT row_to_json(i)::text FROM worthjob.investigations i")
    assert dump and all(CALLER_KEY not in row[0] for row in dump)
    assert byok_service.take(started.json()["investigation_id"]) is None  # dropped after use
    # Full mode is never served from the evidence cache
    again = await api.post(
        "/v1/investigations", json=FULL, headers={**key, "X-LLM-Api-Key": CALLER_KEY}
    )
    assert again.status_code == 202 and again.json()["reused"] is False


async def test_settings_are_validated_before_anything_runs(api, clean_db, caller_llm):  # noqa: F811
    key, _ = await api_key(api, await account(api, clean_db))
    with_key = {**key, "X-LLM-Api-Key": CALLER_KEY}
    cases = [
        (FULL, key, "LLM_KEY_REQUIRED"),
        (
            {
                **FULL,
                "llm": {"provider": "openai_compatible", "base_url": "http://api.example.com/v1"},
            },
            with_key,
            "LLM_BASE_URL_BLOCKED",
        ),
        (
            {**FULL, "llm": {"provider": "openai_compatible", "base_url": "https://10.0.0.8/v1"}},
            with_key,
            "LLM_BASE_URL_BLOCKED",
        ),
        (
            {**FULL, "llm": {"provider": "gemini", "base_url": "https://api.example.com/v1"}},
            with_key,
            "LLM_SETTINGS_INVALID",
        ),
        ({"url": FULL["url"], "mode": "full"}, with_key, "LLM_SETTINGS_INVALID"),
        ({"url": FULL["url"], "llm": FULL["llm"]}, with_key, "LLM_SETTINGS_INVALID"),
    ]
    for body, headers, code in cases:
        response = await api.post("/v1/investigations", json=body, headers=headers)
        assert (response.status_code, response.json()["error_code"]) == (400, code), body
    assert run_sql(clean_db, "SELECT count(*) FROM worthjob.investigations") == [(0,)]


async def test_a_lost_key_fails_cleanly(api, clean_db, fake_fetch, caller_llm, monkeypatch):  # noqa: F811
    monkeypatch.setattr(byok_service, "hold", lambda *_: None)  # e.g. the process restarted
    key, _ = await api_key(api, await account(api, clean_db))
    started = await api.post(
        "/v1/investigations", json=FULL, headers={**key, "X-LLM-Api-Key": CALLER_KEY}
    )
    await get_runner().wait_idle()
    report = (
        await api.get(f"/v1/investigations/{started.json()['investigation_id']}", headers=key)
    ).json()
    assert (report["status"], report["error"]["code"]) == ("failed", "LLM_KEY_UNAVAILABLE")
    assert caller_llm == []
