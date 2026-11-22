"""Integration tests for Phase 6: CV upload/parse/replace/delete, profile review, preferences."""

from pathlib import Path

import pytest

from src.services.investigation_runner import get_runner
from src.services.providers import factory
from src.services.providers.errors import ProviderError
from src.services.providers.fake_llm_provider import FakeLLMProvider
from tests.integration.conftest import run_sql
from tests.pdf_factory import make_cv_pdf, make_pdf

pytestmark = pytest.mark.integration

PASSWORD = "Str0ng!Passw0rd"


@pytest.fixture
async def user(api, settings_env, tmp_path):
    """A signed-in user with CV storage in a temporary folder."""
    settings_env(STORAGE_BACKEND="local", LOCAL_STORAGE_ROOT=str(tmp_path / "storage"))
    response = await api.post(
        "/auth/register", json={"email": "cv.user@company.co.uk", "password": PASSWORD}
    )
    return {"Authorization": f"Bearer {response.json()['access_token']}"}, tmp_path / "storage"


async def upload(api, headers, data=None, name="cv.pdf", content_type="application/pdf"):
    files = {"file": (name, data if data is not None else make_cv_pdf(), content_type)}
    return await api.post("/profile/cv", files=files, headers=headers)


def stored_files(root: Path) -> list[Path]:
    return [p for p in root.rglob("*.pdf")] if root.exists() else []


async def test_upload_parse_and_profile(api, user, clean_db, monkeypatch):
    headers, root = user
    prompts = []

    class SpyLLM(FakeLLMProvider):
        async def generate_structured(self, prompt_id, prompt, schema):
            prompts.append(prompt)
            return await super().generate_structured(prompt_id, prompt, schema)

    monkeypatch.setattr(factory, "get_llm_provider", SpyLLM)
    response = await upload(api, headers)
    assert response.status_code == 202
    assert response.json()["status"] == "uploaded"

    status = (await api.get("/profile/cv", headers=headers)).json()
    assert status["status"] == "parsed"
    assert status["parse_error"] is None
    profile = (await api.get("/profile", headers=headers)).json()
    skills = {s["name"] for s in profile["candidate_profile"]["skills"]}
    assert {
        "Python",
        "SQL",
        "Airflow",
        "AWS",
        "PostgreSQL",
        "Docker",
        "Kubernetes",
        "Scrum",
    } <= skills
    assert profile["candidate_profile_version"] == 1
    assert profile["candidate_profile_reviewed_at"] is None
    assert profile["completeness"] == {
        "has_cv": True,
        "profile_reviewed": False,
        "preferences_completed": False,
        "percent": 40,
    }
    assert (await api.get("/users/me", headers=headers)).json()["onboarding"]["has_cv"] is True

    # contact details were redacted before the LLM call, and the file is in private storage
    assert prompts and all(
        m not in prompts[0]
        for m in ("alex.example@mail.example", "2345 6789", "linkedin.com", "Musterstrasse")
    )
    assert len(stored_files(root)) == 1
    assert run_sql(
        clean_db,
        "SELECT event_name FROM worthjob.analytics_events WHERE event_name = 'cv_uploaded'",
    ) == [("cv_uploaded",)]
    # the CV text is not stored anywhere in the database
    dump = str(run_sql(clean_db, "SELECT data FROM worthjob.candidate_profiles"))
    assert "Mentored two junior engineers" not in dump and "alex.example" not in dump


async def test_review_then_replace_keeps_user_input(api, user, clean_db):
    headers, root = user
    await upload(api, headers)
    profile = (await api.get("/profile", headers=headers)).json()["candidate_profile"]
    profile["skills"].append({"name": "Terraform", "source": "user"})
    profile["explicitly_lacking_skills"] = ["Kubernetes"]
    saved = await api.put(
        "/profile",
        json={"candidate_profile": profile, "career_goals": "Lead a data platform team"},
        headers=headers,
    )
    assert saved.status_code == 200, saved.text
    body = saved.json()
    assert body["candidate_profile_version"] == 2
    assert body["candidate_profile_reviewed_at"] is not None
    assert body["career_goals"] == "Lead a data platform team"
    assert "Kubernetes" not in {s["name"] for s in body["candidate_profile"]["skills"]}

    old_files = stored_files(root)
    await upload(
        api,
        headers,
        make_cv_pdf(["Analyst with Python, Excel and Tableau experience since 2016. " * 5]),
    )
    new_files = stored_files(root)
    assert len(new_files) == 1 and new_files != old_files  # previous object deleted
    assert run_sql(
        clean_db, "SELECT count(*), count(*) FILTER (WHERE is_active) FROM worthjob.cv_documents"
    ) == [(2, 1)]
    replaced = (await api.get("/profile", headers=headers)).json()
    names = {s["name"] for s in replaced["candidate_profile"]["skills"]}
    assert {"Python", "Excel", "Tableau", "Terraform"} <= names
    assert "Kubernetes" not in names
    assert replaced["candidate_profile"]["explicitly_lacking_skills"] == ["Kubernetes"]
    assert replaced["candidate_profile_version"] == 3
    assert replaced["candidate_profile_reviewed_at"] is None


async def test_profile_rejects_protected_characteristics(api, user):
    headers, _ = user
    response = await api.put(
        "/profile", json={"candidate_profile": {"skills": [], "age": 41}}, headers=headers
    )
    assert response.status_code == 422
    assert "41" not in response.text


async def test_scanned_pdf_and_llm_failure_are_reported(api, user, monkeypatch):
    headers, _ = user
    await upload(api, headers, make_pdf([[]]))
    status = (await api.get("/profile/cv", headers=headers)).json()
    assert status["status"] == "failed"
    assert "couldn't read text" in status["parse_error"]

    class DownLLM(FakeLLMProvider):
        async def generate_structured(self, prompt_id, prompt, schema):
            raise ProviderError("PROVIDER_UNAVAILABLE", "fake", "down")

    monkeypatch.setattr(factory, "get_llm_provider", DownLLM)
    await upload(api, headers)
    status = (await api.get("/profile/cv", headers=headers)).json()
    assert status["status"] == "failed"
    assert "try uploading it again later" in status["parse_error"]


@pytest.mark.parametrize(
    ("data", "name", "content_type", "code"),
    [
        (b"PK\x03\x04", "cv.pdf", "application/pdf", "CV_INVALID_TYPE"),
        (None, "cv.txt", "text/plain", "CV_INVALID_TYPE"),
        (b"", "cv.pdf", "application/pdf", "CV_EMPTY"),
    ],
)
async def test_invalid_uploads_store_nothing(api, user, clean_db, data, name, content_type, code):
    headers, root = user
    response = await upload(api, headers, data, name, content_type)
    assert response.status_code == 400
    assert response.json()["error_code"] == code
    assert stored_files(root) == []
    assert run_sql(clean_db, "SELECT count(*) FROM worthjob.cv_documents") == [(0,)]


async def test_oversized_upload_is_rejected(api, user, settings_env):
    headers, _ = user
    settings_env(CV_MAX_SIZE_MB="1")
    response = await upload(api, headers, b"%PDF-" + b"0" * (1024 * 1024 + 10))
    assert response.json()["error_code"] == "CV_TOO_LARGE"


async def test_delete_cv_removes_files_rows_and_profile(api, user, clean_db):
    headers, root = user
    await upload(api, headers)
    await upload(api, headers)
    assert (await api.delete("/profile/cv", headers=headers)).status_code == 204
    assert stored_files(root) == []
    assert run_sql(clean_db, "SELECT count(*) FROM worthjob.cv_documents") == [(0,)]
    assert run_sql(clean_db, "SELECT count(*) FROM worthjob.candidate_profiles") == [(0,)]
    assert (await api.get("/profile/cv", headers=headers)).json()["error_code"] == "CV_NOT_FOUND"
    assert (await api.delete("/profile/cv", headers=headers)).status_code == 404
    assert (await api.get("/profile", headers=headers)).json()["cv"] is None


async def test_questionnaire_and_preferences(api, user, clean_db):
    headers, _ = user
    catalogue = (await api.get("/profile/questionnaire", headers=headers)).json()
    assert [s["id"] for s in catalogue["sections"]] == [
        "career",
        "company",
        "conditions",
        "methodologies",
        "values",
        "dealbreakers",
    ]

    bad = await api.put("/profile/preferences", json={"work_modes": ["teleport"]}, headers=headers)
    assert bad.status_code == 422

    partial = (
        await api.put("/profile/preferences", json={"work_modes": ["remote"]}, headers=headers)
    ).json()
    assert partial["completeness"]["preferences_completed"] is False
    assert partial["preferences_version"] == 1
    full = {
        "work_modes": ["hybrid"],
        "company_sizes": ["medium"],
        "company_stages": ["growth"],
        "salary": {"minimum": 55000, "preferred": 65000},
        "values": ["work_life_balance", "career_development"],
        "dealbreakers": ["unpaid_overtime"],
    }
    done = (await api.put("/profile/preferences", json=full, headers=headers)).json()
    assert done["completeness"]["preferences_completed"] is True
    assert done["preferences"]["salary"] == {
        "minimum": 55000.0,
        "preferred": 65000.0,
        "currency": "EUR",
        "period": "annual_gross",
    }
    assert done["preferences_version"] == 2
    await api.put("/profile/preferences", json=full, headers=headers)
    events = run_sql(
        clean_db,
        "SELECT count(*) FROM worthjob.analytics_events WHERE event_name = 'preferences_completed'",
    )
    assert events == [(1,)]
    assert (await api.get("/users/me", headers=headers)).json()["onboarding"][
        "preferences_completed"
    ] is True


async def test_snapshot_is_unchanged_by_later_edits(api, user, clean_db, fake_fetch):
    headers, _ = user
    await api.put("/profile/preferences", json={"work_modes": ["remote"]}, headers=headers)
    await upload(api, headers)
    created = await api.post(
        "/jobs/analyze", json={"url": "https://jobs.example.com/role/1"}, headers=headers
    )
    await get_runner().wait_idle()
    investigation_id = created.json()["investigation_id"]

    await api.put("/profile/preferences", json={"work_modes": ["onsite"]}, headers=headers)
    await api.delete("/profile/cv", headers=headers)
    snapshot = run_sql(
        clean_db,
        "SELECT preferences_snapshot, candidate_profile_snapshot "
        "FROM worthjob.investigations WHERE id = %s",
        (investigation_id,),
    )[0]
    assert snapshot[0]["data"]["work_modes"] == ["remote"]
    assert snapshot[0]["version"] == 1
    assert "Python" in {s["name"] for s in snapshot[1]["data"]["skills"]}


async def test_profile_requires_auth_and_is_per_user(api, user):
    headers, _ = user
    await upload(api, headers)
    assert (await api.get("/profile")).status_code == 401
    other = await api.post(
        "/auth/register", json={"email": "other@company.co.uk", "password": PASSWORD}
    )
    other_headers = {"Authorization": f"Bearer {other.json()['access_token']}"}
    view = (await api.get("/profile", headers=other_headers)).json()
    assert view["candidate_profile"] is None and view["cv"] is None
    assert (await api.delete("/profile/cv", headers=other_headers)).status_code == 404
