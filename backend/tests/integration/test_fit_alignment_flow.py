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
