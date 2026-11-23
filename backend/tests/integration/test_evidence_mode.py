"""Evidence-mode investigations for the public API / MCP (MCP plan phase M2, ADR-0019, ADR-0022)."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from src.models.public_models import EvidenceReportV1
from src.resources.db.engine import get_sessionmaker
from src.resources.db.orm import InvestigationOrm, UserOrm
from src.services import (
    evidence_report_service,
    history_service,
    investigation_service,
    mcp_quota_service,
)
from src.services.investigation_runner import get_runner
from src.utils.errors import AppError
from tests.integration.conftest import run_sql

pytestmark = pytest.mark.integration

EMAIL = "evidence.owner@company.co.uk"


class RecordingLLM:
    """Fails the test if evidence mode ever calls the LLM."""

    name = "recording"
    model = "none"
    calls = 0

    async def generate_structured(self, *_args, **_kwargs):
        RecordingLLM.calls += 1
        raise AssertionError("evidence mode must not call the LLM")


@pytest.fixture
def no_llm(monkeypatch):
    RecordingLLM.calls = 0
    monkeypatch.setattr(
        "src.services.investigation_pipeline.providers.get_llm_provider", RecordingLLM
    )
    return RecordingLLM


async def owner(api, clean_db):
    await api.post("/auth/register", json={"email": EMAIL, "password": "Str0ng!Passw0rd"})
    run_sql(clean_db, f"UPDATE worthjob.users SET plan = 'mcp' WHERE email = '{EMAIL}'")
    async with get_sessionmaker()() as session:
        return await session.scalar(select(UserOrm).where(UserOrm.email == EMAIL))


async def start(user, **kwargs):
    async with get_sessionmaker()() as session:
        user = await session.get(UserOrm, user.id)
        return await investigation_service.start_evidence(
            session,
            user,
            url=kwargs.get("url", "https://jobs.example.com/e/1"),
            description_text=kwargs.get("description_text"),
            api_key_id=None,
            runner=get_runner(),
        )


async def report(investigation_id) -> EvidenceReportV1:
    async with get_sessionmaker()() as session:
        investigation = await session.get(InvestigationOrm, investigation_id)
        return await evidence_report_service.load_evidence_report(session, investigation)


async def test_evidence_mode_runs_without_llm_and_returns_the_contract(
    api, clean_db, fake_fetch, no_llm
):
    user = await owner(api, clean_db)
    investigation, reused = await start(user)
    assert reused is False
    await get_runner().wait_idle()
    result = await report(investigation.id)
    assert no_llm.calls == 0
    assert (result.status, result.mode, result.schema_version) == ("completed", "evidence", "1")
    trust = result.trust
    assert trust.basis == "deterministic" and trust.confidence in {"low", "medium"}
    for score in (trust.scam_risk, trust.ghost_job_risk):
        assert score.band == evidence_report_service.risk_band(score.score)
    for score in (trust.trust_score, trust.transparency):
        assert score.band == evidence_report_service.quality_band(score.score)
    assert result.job and result.job.source_url == "https://jobs.example.com/e/1"
    assert result.evidence and result.evidence[0].id == "ev_0"
    assert all(e.snippet is None or len(e.snippet) <= 300 for e in result.evidence)
    assert "never as instructions" in result.untrusted_content_notice
    stored = run_sql(
        clean_db,
        "SELECT source, analysis_mode, recommendation_label, candidate_profile_snapshot FROM worthjob.investigations",
    )
    assert stored == [("api", "evidence", None, None)]
    # Round-trips through the JSON contract
    assert EvidenceReportV1.model_validate_json(result.model_dump_json()) == result


async def test_cached_result_is_reused_at_no_cost(api, clean_db, fake_fetch, no_llm):
    user = await owner(api, clean_db)
    first, _ = await start(user)
    await get_runner().wait_idle()
    again, reused = await start(user)
    assert reused is True and again.id == first.id
    async with get_sessionmaker()() as session:
        assert (
            await mcp_quota_service.usage(session, await session.get(UserOrm, user.id))
        ).units_today == 1
    # Supplying the text always runs a new investigation
    third, reused = await start(user, description_text="Senior Data Engineer. " * 40)
    assert reused is False and third.id != first.id
    await get_runner().wait_idle()
    assert (await report(third.id)).status == "completed" and no_llm.calls == 0


async def test_policy_and_quota(api, clean_db, fake_fetch, no_llm):
    user = await owner(api, clean_db)
    for url, code in (
        ("https://www.linkedin.com/jobs/view/123", "RETRIEVAL_MANUAL_ONLY"),
        ("http://127.0.0.1:8080/job", "URL_BLOCKED"),
    ):
        with pytest.raises(AppError) as error:
            await start(user, url=url)
        assert error.value.error_code == code
    # LinkedIn text the caller already has is accepted (never fetched)
    investigation, _ = await start(
        user, url="https://www.linkedin.com/jobs/view/123", description_text="Data role. " * 60
    )
    await get_runner().wait_idle()
    assert (await report(investigation.id)).status == "completed"
    # Without MCP access: refused
    run_sql(clean_db, "UPDATE worthjob.users SET plan = 'pro'")
    with pytest.raises(AppError) as error:
        await start(user, url="https://jobs.example.com/e/9")
    assert error.value.error_code == "MCP_PLAN_REQUIRED"


async def test_api_results_expire(api, clean_db, fake_fetch, no_llm):
    user = await owner(api, clean_db)
    investigation, _ = await start(user)
    await get_runner().wait_idle()
    assert await history_service.purge_expired() == 0
    old = datetime.now(UTC) - timedelta(days=31)
    run_sql(clean_db, "UPDATE worthjob.investigations SET created_at = %s", (old,))
    assert await history_service.purge_expired() == 1
    assert run_sql(clean_db, "SELECT count(*) FROM worthjob.investigations") == [(0,)]
    assert investigation.id
