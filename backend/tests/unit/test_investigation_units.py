"""Unit tests for URL normalization, the investigation runner and placeholder reports."""

import asyncio
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from src.services import report_service
from src.services.investigation_pipeline import STAGE_LABELS, STAGES
from src.services.investigation_runner import InvestigationRunner, get_runner, reset_runner
from src.services.retrieval.url_normalization import normalize_job_url
from src.utils.errors import AppError

pytestmark = pytest.mark.unit


# --- URL normalization ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "normalized", "domain"),
    [
        (
            "  HTTPS://Jobs.Example.com/Role/123?utm_source=x&b=2&a=1#apply ",
            "https://jobs.example.com/Role/123?a=1&b=2",
            "jobs.example.com",
        ),
        ("http://example.com:80", "http://example.com/", "example.com"),
        (
            "https://example.com:8443/x?gclid=abc&fbclid=d",
            "https://example.com:8443/x",
            "example.com",
        ),
        (
            "https://boards.example.org./jobs?id=7&ref=feed",
            "https://boards.example.org/jobs?id=7",
            "boards.example.org",
        ),
    ],
)
def test_normalize_job_url(raw, normalized, domain):
    result = normalize_job_url(raw)
    assert result.normalized_url == normalized
    assert result.domain == domain
    assert result.source_url == raw.strip()


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "ftp://example.com/job",
        "javascript:alert(1)",
        "file:///etc/passwd",
        "https://user:pass@example.com/job",
        "https://",
        "https://nodot/job",
        "https://example.com:99999/job",
        "not a url",
        "https://example.com/" + "a" * 2100,
    ],
)
def test_invalid_job_urls(raw):
    with pytest.raises(AppError) as error:
        normalize_job_url(raw)
    assert error.value.status_code == 400
    assert error.value.error_code == "URL_INVALID"


def test_same_ad_with_tracking_maps_to_one_key():
    a = normalize_job_url("https://jobs.example.com/123?utm_campaign=mail")
    b = normalize_job_url("https://JOBS.example.com/123#top")
    assert a.normalized_url == b.normalized_url


# --- Runner ---------------------------------------------------------------------------


async def test_runner_runs_pipeline_and_tracks_tasks():
    seen = []

    async def pipeline(investigation_id):
        await asyncio.sleep(0)
        seen.append(investigation_id)

    runner = InvestigationRunner(max_concurrent=2, timeout_seconds=5, pipeline=pipeline)
    ids = [uuid.uuid4() for _ in range(3)]
    for investigation_id in ids:
        runner.schedule(investigation_id)
    assert runner.active == 3
    await runner.wait_idle()
    assert sorted(seen) == sorted(ids)
    assert runner.active == 0


async def test_runner_limits_concurrency():
    running = 0
    peak = 0

    async def pipeline(_investigation_id):
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        await asyncio.sleep(0.01)
        running -= 1

    runner = InvestigationRunner(max_concurrent=2, timeout_seconds=5, pipeline=pipeline)
    for _ in range(6):
        runner.schedule(uuid.uuid4())
    await runner.wait_idle()
    assert peak == 2


async def test_runner_survives_timeouts_and_errors(monkeypatch):
    failures = []

    async def fake_fail(investigation_id, code):
        failures.append(code)

    async def slow(_investigation_id):
        await asyncio.sleep(10)

    async def broken(_investigation_id):
        raise RuntimeError("secret internals")

    monkeypatch.setattr(InvestigationRunner, "_fail", staticmethod(fake_fail))
    runner_slow = InvestigationRunner(1, 0.01, slow)
    runner_broken = InvestigationRunner(1, 5, broken)
    runner_slow.schedule(uuid.uuid4())
    runner_broken.schedule(uuid.uuid4())
    await runner_slow.wait_idle()
    await runner_broken.wait_idle()
    assert sorted(failures) == ["PIPELINE_ERROR", "TIMEOUT"]


async def test_runner_fail_without_database_is_safe():
    await InvestigationRunner._fail(uuid.uuid4(), "TIMEOUT")  # pylint: disable=protected-access


async def test_runner_shutdown_cancels_running_work():
    started = asyncio.Event()

    async def forever(_investigation_id):
        started.set()
        await asyncio.sleep(60)

    runner = InvestigationRunner(1, 120, forever)
    runner.schedule(uuid.uuid4())
    await started.wait()
    await runner.shutdown()
    assert runner.active == 0


def test_runner_singleton_uses_settings():
    reset_runner()
    runner = get_runner()
    assert get_runner() is runner
    reset_runner()
    assert get_runner() is not runner


def test_every_stage_has_a_label():
    for status, progress in STAGES:
        assert status in STAGE_LABELS
        assert 0 < progress < 100
    assert {"queued", "completed", "failed", "needs_manual_input"} <= set(STAGE_LABELS)


# --- Placeholder report -----------------------------------------------------------------


def _investigation(**overrides):
    now = datetime.now(UTC)
    values = {
        "id": uuid.uuid4(),
        "created_at": now,
        "completed_at": now,
        "engine_versions": {"pipeline": "stub-0.1"},
        "manual_job_description": None,
        "extracted_job": None,
        "candidate_profile_snapshot": None,
        "preferences_snapshot": None,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _job():
    return SimpleNamespace(
        title=None,
        company=None,
        location=None,
        employment_type=None,
        work_mode=None,
        salary=None,
        source_url="https://jobs.example.com/1",
        domain="jobs.example.com",
        retrieval_method="fetch",
    )


def test_placeholder_report_is_explicit():
    report = report_service.build_report(_investigation(), _job())
    assert report.is_placeholder is True
    for section in (report.recommendation, report.trust, report.fit, report.alignment):
        assert section.availability == "not_implemented"
    assert report.recommendation.label is None
    assert report.trust.trust_score is None
    assert any("Placeholder report" in text for text in report.disclosures)
    assert any("No CV profile" in text for text in report.disclosures)
    assert report.job.retrieval_method == "fetch"


def test_report_mentions_manual_description_and_snapshots():
    report = report_service.build_report(
        _investigation(
            manual_job_description="Pasted text",
            extracted_job={"source": "manual", "title": "Pasted role"},
            candidate_profile_snapshot={"version": 1, "data": {}},
            preferences_snapshot={"version": 1, "data": {}},
            engine_versions={"pipeline": "v1"},
        ),
        _job(),
    )
    assert report.is_placeholder is False
    assert report.job.retrieval_method == "manual"
    assert report.job.title == "Pasted role"
    assert any("description you pasted" in text for text in report.disclosures)
    assert not any("No CV profile" in text for text in report.disclosures)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            "https://www.linkedin.com/jobs/search-results/?currentJobId=4487841532&eBP=CwEAAA&refId=3ob%3D%3D"
            "&trackingId=N9N%3D%3D&keywords=full-time&origin=PREFERENCES_LANDING&geoId=90009712",
            "https://www.linkedin.com/jobs/view/4487841532/",
        ),
        (
            "https://de.linkedin.com/jobs/view/software-engineer-at-acme-4487841532?trk=public_jobs",
            "https://www.linkedin.com/jobs/view/4487841532/",
        ),
        (
            "https://www.linkedin.com/jobs/view/4487841532",
            "https://www.linkedin.com/jobs/view/4487841532/",
        ),
        (
            "https://www.linkedin.com/jobs/collections/recommended/",
            "https://www.linkedin.com/jobs/collections/recommended/",
        ),
        (
            "https://www.stepstone.de/stellenangebote--Software-Developer-Zeuthen-DESY--14756712-inline.html?rltr=1_1_25_seorl_m_0",
            "https://www.stepstone.de/stellenangebote--Software-Developer-Zeuthen-DESY--14756712-inline.html",
        ),
        (
            "https://www.infojobs.net/madrid/software-engineer/of-id186fc4c9?applicationOrigin=search-new&page=1&sortBy=RELEVANCE",
            "https://www.infojobs.net/madrid/software-engineer/of-id186fc4c9",
        ),
        (
            "https://careers.example.com/jobs?id=42&utm_source=x",
            "https://careers.example.com/jobs?id=42",
        ),
    ],
)
def test_job_board_urls_are_canonical(raw, expected):
    """Live finding: board search/tracking parameters made the same ad look like different jobs."""
    assert normalize_job_url(raw).normalized_url == expected


def test_prompt_text_budgets_cut_tokens():
    """Token optimization: the ad text is only sent in full once; fit and narrative get none."""
    from src.services import prompt_service

    text = ("Requirement paragraph with details. " * 60 + "\n\n") * 20  # ~43,000 chars
    sizes = {
        pid: len(prompt_service.render(pid, text, {}).text)
        for pid in (
            "job_normalization",
            "evidence_analysis",
            "alignment_signals",
            "fit_mapping",
            "narrative",
        )
    }
    assert sizes["job_normalization"] < 12_000 + 3_000
    assert sizes["evidence_analysis"] < 6_000 + 3_000
    assert sizes["alignment_signals"] < 5_000 + 3_000
    for pid in ("fit_mapping", "narrative"):
        assert "Requirement paragraph" not in prompt_service.render(pid, text, {}).text
    cut = prompt_service._budget("evidence_analysis", text)  # pylint: disable=protected-access
    assert len(cut) <= 6_000 and cut.endswith("details.")  # cut at a sentence/paragraph boundary


def test_clean_text_drops_repeated_page_clutter_but_keeps_bullets():
    from src.services.job_extraction_service import clean_text

    page = "Inicio\nEmpresas\nData Engineer\nRequisitos:\nPython\nSQL\nInicio\nEmpresas\nAceptar cookies\nAceptar cookies\nPython"
    assert clean_text(page).split("\n") == [
        "Inicio",
        "Empresas",
        "Data Engineer",
        "Requisitos:",
        "Python",
        "SQL",
        "Aceptar cookies",
    ]
