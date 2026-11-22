"""
Failure-mode suite (plan Phase 10, PRD §19, §21.14, §24): each failure ends in a clear
user-facing outcome and never leaks internals (stack traces, exception names, keys).
"""

import pytest

from src.services import investigation_pipeline
from src.services.investigation_runner import get_runner
from src.services.providers import factory
from src.services.providers.errors import LLMOutputError, ProviderError
from src.services.providers.fake_llm_provider import FakeLLMProvider
from src.services.providers.research_provider import FakeResearchProvider
from src.services.storage import storage_provider
from tests.pdf_factory import make_cv_pdf

pytestmark = pytest.mark.integration

PASSWORD = "Str0ng!Passw0rd"
INTERNALS = (
    "Traceback",
    "Error:",
    "Exception",
    "sqlalchemy",
    "psycopg",
    "httpx",
    "boto",
    "secret",
    "api_key",
)


def no_internals(text: str) -> None:
    for marker in INTERNALS:
        assert marker not in text, marker


async def signed_in(api):
    token = (
        await api.post("/auth/register", json={"email": "fm@company.co.uk", "password": PASSWORD})
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def run(api, headers, url="https://jobs.example.com/fm/1"):
    created = await api.post("/jobs/analyze", json={"url": url}, headers=headers)
    await get_runner().wait_idle()
    investigation_id = created.json()["investigation_id"]
    status = await api.get(f"/jobs/{investigation_id}/status", headers=headers)
    return investigation_id, status


@pytest.mark.parametrize(
    "error",
    [
        ProviderError("PROVIDER_TIMEOUT", "gemini", "timeout"),
        ProviderError("PROVIDER_QUOTA_EXCEEDED", "gemini", "http_429"),
        LLMOutputError("gemini", "invalid json twice"),
        ProviderError("PROVIDER_AUTH", "gemini", "http_401"),
    ],
    ids=["gemini-timeout", "gemini-quota", "gemini-invalid-json", "gemini-auth"],
)
async def test_llm_failures_degrade_to_a_complete_report(api, fake_fetch, monkeypatch, error):
    class Failing(FakeLLMProvider):
        async def generate_structured(self, prompt_id, prompt, schema):
            raise error

    monkeypatch.setattr(factory, "get_llm_provider", Failing)
    headers = await signed_in(api)
    investigation_id, status = await run(api, headers)
    assert status.json()["status"] == "completed"
    report = await api.get(f"/reports/{investigation_id}", headers=headers)
    assert any("AI normalization was unavailable" in d for d in report.json()["disclosures"])
    no_internals(report.text)


async def test_research_down_is_disclosed(api, fake_fetch, monkeypatch):
    class Down(FakeResearchProvider):
        async def search(self, query, max_results=5, include_domains=None):
            raise ProviderError("PROVIDER_UNAVAILABLE", "tavily", "http_503")

    monkeypatch.setattr(factory, "get_research_provider", Down)
    headers = await signed_in(api)
    investigation_id, _ = await run(api, headers)
    report = await api.get(f"/reports/{investigation_id}", headers=headers)
    assert any("Independent research was unavailable" in d for d in report.json()["disclosures"])
    assert report.json()["recommendation"]["confidence"] in {"low", "medium"}
    no_internals(report.text)


async def test_job_page_403_asks_for_manual_input(api, fake_fetch):
    headers = await signed_in(api)
    fake_fetch.respond("blocked", reason="http_403")
    _, status = await run(api, headers)
    body = status.json()
    assert (body["status"], body["error_code"]) == ("needs_manual_input", "RETRIEVAL_BLOCKED")
    no_internals(status.text)


async def test_unexpected_pipeline_crash_is_generic(api, fake_fetch, monkeypatch):
    async def boom(*args, **kwargs):
        raise RuntimeError("psycopg connection lost at 10.0.0.5 with secret=abc")

    monkeypatch.setattr(investigation_pipeline, "_stub_stage", boom)
    headers = await signed_in(api)
    _, status = await run(api, headers)
    assert status.json()["error_code"] == "PIPELINE_ERROR"
    no_internals(status.text)
    assert "10.0.0.5" not in status.text


async def test_storage_down_on_upload_is_a_clean_503(api, monkeypatch, settings_env, tmp_path):
    settings_env(STORAGE_BACKEND="local", LOCAL_STORAGE_ROOT=str(tmp_path))

    class Down(storage_provider.LocalStorage):
        async def put(self, key, data, content_type):
            raise storage_provider.StorageError("put_object failed: EndpointConnectionError")

    monkeypatch.setattr("src.services.cv_service.get_storage", lambda: Down(tmp_path))
    headers = await signed_in(api)
    response = await api.post(
        "/profile/cv", files={"file": ("cv.pdf", make_cv_pdf(), "application/pdf")}, headers=headers
    )
    assert response.status_code == 503
    assert response.json()["error_code"] == "STORAGE_UNAVAILABLE"
    no_internals(response.text)
    assert "EndpointConnectionError" not in response.text


async def test_unknown_route_and_bad_input_are_generic(api):
    for response in (
        await api.get("/nope"),
        await api.post(
            "/auth/login", content=b"{not json", headers={"content-type": "application/json"}
        ),
    ):
        assert response.status_code in {404, 422}
        assert set(response.json()) >= {"error_code", "message"}
        no_internals(response.text)


async def test_rate_limits_on_analyze_and_events(api, fake_fetch):
    headers = await signed_in(api)
    codes = [
        (
            await api.post(
                "/jobs/analyze", json={"url": f"https://jobs.example.com/rl/{i}"}, headers=headers
            )
        ).status_code
        for i in range(6)
    ]
    await get_runner().wait_idle()
    assert codes[:5] == [202] * 5 and codes[5] == 429
    events = [
        (await api.post("/analytics/events", json={"event_name": "report_viewed"})).status_code
        for _ in range(31)
    ]
    assert events[:30] == [202] * 30 and events[30] == 429
