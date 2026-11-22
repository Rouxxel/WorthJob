"""Integration tests for Phase 4: normalization, research evidence, analysis and degradation."""

import pytest

from src.services import investigation_pipeline
from src.services.investigation_runner import get_runner
from src.services.providers import factory
from src.services.providers.errors import ProviderError
from src.services.providers.fake_llm_provider import FakeLLMProvider
from src.services.providers.research_provider import FakeResearchProvider
from tests.integration.conftest import run_sql

pytestmark = pytest.mark.integration

PASSWORD = "Str0ng!Passw0rd"


async def run_investigation(
    api, url="https://jobs.example.com/role/7", email="person@company.co.uk"
):
    token = (await api.post("/auth/register", json={"email": email, "password": PASSWORD})).json()[
        "access_token"
    ]
    headers = {"Authorization": f"Bearer {token}"}
    created = await api.post("/jobs/analyze", json={"url": url}, headers=headers)
    await get_runner().wait_idle()
    investigation_id = created.json()["investigation_id"]
    return headers, investigation_id


async def test_evidence_is_stored_and_reported(api, fake_fetch, clean_db):
    fake_fetch.respond("ok", "json_ld_posting.html")
    headers, investigation_id = await run_investigation(api)
    status = (await api.get(f"/jobs/{investigation_id}/status", headers=headers)).json()
    assert status["status"] == "completed"

    report = (await api.get(f"/reports/{investigation_id}", headers=headers)).json()
    evidence = report["evidence"]
    assert evidence[0] == {
        **evidence[0],
        "id": "ev_0",
        "source_type": "job_page",
        "url": "https://jobs.example.com/role/7",
    }
    assert len(evidence) > 1
    assert {item["reliability"] for item in evidence} <= {"official", "independent"}
    assert report["job"]["company"] == "Acme Analytics"

    rows = run_sql(clean_db, "SELECT count(*) FROM worthjob.evidence")
    assert rows == [(len(evidence),)]
    analysis = run_sql(clean_db, "SELECT analysis, prompt_versions FROM worthjob.investigations")[0]
    assert analysis[0]["research"]["coverage"] == "full"
    assert analysis[0]["degradations"] == []
    assert analysis[0]["normalized_job"]["title"] == "Data Engineer"
    assert analysis[0]["evidence_analysis"]["available"] is True
    assert analysis[1] == {
        "job_normalization": "v1",
        "evidence_analysis": "v1",
        "fit_mapping": "v1",
        "alignment_signals": "v1",
        "narrative": "v1",
    }


async def test_research_outage_degrades_gracefully(api, fake_fetch, clean_db, monkeypatch):
    class DownResearch(FakeResearchProvider):
        async def search(self, query, max_results=5, include_domains=None):
            raise ProviderError("PROVIDER_UNAVAILABLE", "fake", "down")

    monkeypatch.setattr(factory, "get_research_provider", DownResearch)
    fake_fetch.respond("ok", "json_ld_posting.html")
    headers, investigation_id = await run_investigation(api)
    report = (await api.get(f"/reports/{investigation_id}", headers=headers)).json()
    assert [item["id"] for item in report["evidence"]] == ["ev_0"]
    assert any("Independent research was unavailable" in text for text in report["disclosures"])
    analysis = run_sql(clean_db, "SELECT analysis FROM worthjob.investigations")[0][0]
    assert analysis["research"]["coverage"] == "none"
    assert "research:unavailable" in analysis["degradations"]


async def test_llm_outage_uses_deterministic_extraction(api, fake_fetch, clean_db, monkeypatch):
    class DownLLM(FakeLLMProvider):
        async def generate_structured(self, prompt_id, prompt, schema):
            raise ProviderError("PROVIDER_QUOTA_EXCEEDED", "fake", "quota")

    monkeypatch.setattr(factory, "get_llm_provider", DownLLM)
    fake_fetch.respond("ok", "json_ld_posting.html")
    headers, investigation_id = await run_investigation(api)
    status = (await api.get(f"/jobs/{investigation_id}/status", headers=headers)).json()
    assert status["status"] == "completed"
    report = (await api.get(f"/reports/{investigation_id}", headers=headers)).json()
    assert report["job"]["title"] == "Data Engineer"
    assert any("AI normalization was unavailable" in text for text in report["disclosures"])
    assert any(
        "evidence-based AI analysis was unavailable" in text for text in report["disclosures"]
    )
    analysis = run_sql(clean_db, "SELECT analysis FROM worthjob.investigations")[0][0]
    assert analysis["degradations"] == [
        "normalization:PROVIDER_QUOTA_EXCEEDED",
        "evidence_analysis:PROVIDER_QUOTA_EXCEEDED",
    ]


async def test_cv_and_preferences_never_reach_providers(api, fake_fetch, clean_db, monkeypatch):
    prompts = []
    queries = []

    class SpyLLM(FakeLLMProvider):
        async def generate_structured(self, prompt_id, prompt, schema):
            prompts.append(prompt)
            return await super().generate_structured(prompt_id, prompt, schema)

    class SpyResearch(FakeResearchProvider):
        async def search(self, query, max_results=5, include_domains=None):
            queries.append(query)
            return await super().search(query, max_results, include_domains)

    monkeypatch.setattr(factory, "get_llm_provider", SpyLLM)
    monkeypatch.setattr(factory, "get_research_provider", SpyResearch)
    token = (
        await api.post("/auth/register", json={"email": "p@company.co.uk", "password": PASSWORD})
    ).json()["access_token"]
    user_id = run_sql(clean_db, "SELECT id FROM worthjob.users")[0][0]
    run_sql(
        clean_db,
        "INSERT INTO worthjob.user_preferences (user_id, data) "
        'VALUES (%s, \'{"secret_pref": "PREF-MARKER"}\')',
        (user_id,),
    )
    fake_fetch.respond("ok", "json_ld_posting.html")
    await api.post(
        "/jobs/analyze",
        json={"url": "https://jobs.example.com/role/7"},
        headers={"Authorization": f"Bearer {token}"},
    )
    await get_runner().wait_idle()
    assert prompts and queries
    assert all("PREF-MARKER" not in text for text in prompts + queries)
    assert all("p@company.co.uk" not in text for text in prompts + queries)


def test_pipeline_version_is_no_longer_a_placeholder():
    assert not investigation_pipeline.PIPELINE_VERSION.startswith("stub")
