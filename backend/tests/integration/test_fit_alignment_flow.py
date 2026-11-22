"""Integration: CV + preferences → investigation → Fit and Alignment persisted and reported."""

import pytest

from src.models.llm.analysis_schemas import JobNormalization
from src.services.investigation_runner import get_runner
from src.services.providers import factory
from src.services.providers.fake_llm_provider import FakeLLMProvider
from tests.integration.conftest import run_sql
from tests.pdf_factory import make_cv_pdf

pytestmark = pytest.mark.integration

PASSWORD = "Str0ng!Passw0rd"


class RequirementsLLM(FakeLLMProvider):
    """Fake LLM whose normalization returns concrete requirements and salary for the fixture job."""

    async def generate_structured(self, prompt_id, prompt, schema):
        result = await super().generate_structured(prompt_id, prompt, schema)
        if schema is JobNormalization:
            data = result.model_dump()
            data.update(
                requirements=[
                    {"text": "Python", "importance": "must"},
                    {"text": "SQL", "importance": "must"},
                    {"text": "Kubernetes", "importance": "must"},
                    {"text": "Spark", "importance": "nice"},
                ],
                work_mode="remote",
                employment_type="full_time",
                salary={"minimum": 50000, "maximum": 55000, "currency": "EUR", "period": "annual"},
            )
            return JobNormalization.model_validate(data)
        return result


@pytest.fixture
async def ready_user(api, settings_env, tmp_path, monkeypatch):
    settings_env(STORAGE_BACKEND="local", LOCAL_STORAGE_ROOT=str(tmp_path / "storage"))
    monkeypatch.setattr(factory, "get_llm_provider", RequirementsLLM)
    token = (
        await api.post("/auth/register", json={"email": "fit@company.co.uk", "password": PASSWORD})
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    await api.post(
        "/profile/cv", files={"file": ("cv.pdf", make_cv_pdf(), "application/pdf")}, headers=headers
    )
    profile = (await api.get("/profile", headers=headers)).json()["candidate_profile"]
    profile["explicitly_lacking_skills"] = ["Kubernetes"]
    await api.put(
        "/profile",
        json={"candidate_profile": profile, "career_goals": "Stay hands-on in data engineering"},
        headers=headers,
    )
    await api.put(
        "/profile/preferences",
        json={
            "work_modes": ["remote", "hybrid"],
            "employment_types": ["full_time"],
            "salary": {"minimum": 60000, "preferred": 70000},
            "values": ["work_life_balance"],
            "dealbreakers": ["salary_below_minimum", "no_salary_transparency"],
        },
        headers=headers,
    )
    return headers


async def test_report_contains_fit_and_alignment(api, ready_user, fake_fetch, clean_db):
    headers = ready_user
    fake_fetch.respond("ok", "json_ld_posting.html")
    created = await api.post(
        "/jobs/analyze", json={"url": "https://jobs.example.com/de/1"}, headers=headers
    )
    await get_runner().wait_idle()
    report = (
        await api.get(f"/reports/{created.json()['investigation_id']}", headers=headers)
    ).json()

    fit = report["fit"]
    assert fit["availability"] == "available"
    assert {r["requirement"]: r["state"] for r in fit["requirements"]} == {
        "Python": "confirmed_by_cv",
        "SQL": "confirmed_by_cv",
        "Kubernetes": "explicitly_lacking",
        "Spark": "not_mentioned",
    }
    assert fit["missing_or_unverified"] == ["Spark"]
    assert fit["experience_gaps"] == ["Kubernetes"]
    assert "not a prediction of hiring success" in fit["explanation"]
    assert 0 <= fit["fit_score"] <= 100

    alignment = report["alignment"]
    assert alignment["availability"] == "available"
    statuses = {d["dimension"]: d["status"] for d in alignment["dimensions"]}
    assert statuses["salary"] == "conflict"
    assert statuses["work_mode"] == "match"
    assert statuses["employment_type"] == "match"
    assert statuses["role_intent"] in {"match", "unknown"}
    breakers = {d["id"]: d["status"] for d in alignment["dealbreakers"]}
    assert breakers == {"salary_below_minimum": "triggered", "no_salary_transparency": "clear"}

    versions = report["engine_versions"]
    assert versions["fit"] == "fit-1.0" and versions["alignment"] == "alignment-1.0"
    assert run_sql(clean_db, "SELECT count(*) FROM worthjob.fit_assessments") == [(1,)]
    assert run_sql(clean_db, "SELECT status FROM worthjob.alignment_assessments") == [
        ("available",)
    ]


async def test_engines_use_snapshots_not_live_profile(api, ready_user, fake_fetch, clean_db):
    headers = ready_user
    created = await api.post(
        "/jobs/analyze", json={"url": "https://jobs.example.com/de/2"}, headers=headers
    )
    await get_runner().wait_idle()
    investigation_id = created.json()["investigation_id"]
    before = (await api.get(f"/reports/{investigation_id}", headers=headers)).json()
    await api.delete("/profile/cv", headers=headers)
    await api.put("/profile/preferences", json={"work_modes": ["onsite"]}, headers=headers)
    after = (await api.get(f"/reports/{investigation_id}", headers=headers)).json()
    assert before["fit"] == after["fit"]
    assert before["alignment"] == after["alignment"]


async def test_safety_gate_overrides_excellent_fit_and_alignment(api, ready_user, fake_fetch):
    """A critical scam flag forces Do Not Apply even with strong fit and alignment (PRD §10.2)."""
    headers = ready_user
    await api.put(
        "/profile/preferences",
        json={"work_modes": ["remote"], "employment_types": ["full_time"], "values": ["autonomy"]},
        headers=headers,
    )
    fake_fetch.respond("ok", "scam_posting.html")
    created = await api.post(
        "/jobs/analyze", json={"url": "https://jobs.example.com/scam/1"}, headers=headers
    )
    await get_runner().wait_idle()
    report = (
        await api.get(f"/reports/{created.json()['investigation_id']}", headers=headers)
    ).json()
    assert report["fit"]["fit_score"] >= 50
    assert report["alignment"]["alignment_score"] == 100
    recommendation = report["recommendation"]
    assert recommendation["label"] == "do_not_apply"
    assert "critical warning sign overrides every other score" in recommendation["explanation"]
    assert recommendation["key_concerns"][0].startswith(
        "The advertisement asks candidates to pay money"
    )
    assert report["trust"]["critical_flags"]
    assert any("Don't pay any fee" in step for step in report["next_steps"])


async def test_report_contract(api, ready_user, fake_fetch):
    """The full PRD §11 report shape (contract snapshot of keys)."""
    headers = ready_user
    fake_fetch.respond("ok", "json_ld_posting.html")
    created = await api.post(
        "/jobs/analyze", json={"url": "https://jobs.example.com/de/3"}, headers=headers
    )
    await get_runner().wait_idle()
    report = (
        await api.get(f"/reports/{created.json()['investigation_id']}", headers=headers)
    ).json()
    assert set(report) == {
        "investigation_id",
        "status",
        "is_placeholder",
        "created_at",
        "completed_at",
        "job",
        "recommendation",
        "trust",
        "fit",
        "alignment",
        "community",
        "next_steps",
        "explainability",
        "evidence",
        "disclosures",
        "engine_versions",
    }
    assert set(report["recommendation"]) == {
        "availability",
        "label",
        "overall_score",
        "explanation",
        "key_positives",
        "key_concerns",
        "confidence",
    }
    assert report["recommendation"]["availability"] == "available"
    assert report["community"] is None
    assert set(report["explainability"]) == {
        "attractive",
        "unsuitable",
        "risks",
        "unknowns",
        "counts_by_type",
    }
    assert report["engine_versions"]["recommendation"] == "recommendation-1.0"
    assert report["is_placeholder"] is False
    assert report["next_steps"]
