"""Integration: Tavily Extract retrieval fallback for sites that block direct reading (GAPS G-120)."""

import pytest

from src.core_specs.configuration.config_loader import config_loader
from src.services.investigation_runner import get_runner
from src.services.providers import factory
from src.services.providers.errors import ProviderError
from src.services.providers.research_provider import FakeResearchProvider
from tests.integration.conftest import run_sql

pytestmark = pytest.mark.integration

PASSWORD = "Str0ng!Passw0rd"
AD = (
    "Trainee Cloud & Data (m/w/d)\nDeloitte, Berlin. Hybrid, full-time. Your tasks: build data pipelines with "
    "Python and SQL on AWS, support cloud migration projects and work with clients on analytics use cases. "
    "Your profile: degree in computer science or similar, first experience with Python and SQL, interest in cloud "
    "and AI, good German and English. We offer structured training, mentoring and flexible working hours. "
    * 2
)


class Extracting(FakeResearchProvider):
    calls: list = []

    async def extract(self, url):
        Extracting.calls.append(url)
        return AD


async def signed_in(api):
    token = (
        await api.post("/auth/register", json={"email": "ex@company.co.uk", "password": PASSWORD})
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def analyze(api, headers, url):
    created = await api.post("/jobs/analyze", json={"url": url}, headers=headers)
    await get_runner().wait_idle()
    investigation_id = created.json()["investigation_id"]
    return investigation_id, (
        await api.get(f"/jobs/{investigation_id}/status", headers=headers)
    ).json()


@pytest.mark.parametrize("outcome", [("blocked", "http_429"), ("unreachable", "timeout")])
async def test_blocked_site_is_read_through_extract(
    api, fake_fetch, monkeypatch, clean_db, outcome
):
    Extracting.calls = []
    monkeypatch.setattr(factory, "get_research_provider", Extracting)
    fake_fetch.respond(outcome[0], reason=outcome[1])
    headers = await signed_in(api)
    investigation_id, status = await analyze(
        api,
        headers,
        "https://www.stepstone.de/stellenangebote--Software-Developer-Zeuthen-DESY--14756712-inline.html",
    )
    assert status["status"] == "completed"
    assert Extracting.calls == [
        "https://www.stepstone.de/stellenangebote--Software-Developer-Zeuthen-DESY--14756712-inline.html"
    ]
    report = (await api.get(f"/reports/{investigation_id}", headers=headers)).json()
    assert report["job"]["title"] == "Trainee Cloud & Data (m/w/d)"
    assert any("Tavily Extract" in d for d in report["disclosures"])
    assert run_sql(clean_db, "SELECT retrieval_method FROM worthjob.jobs") == [("extract",)]


async def test_page_with_too_little_text_uses_extract(api, fake_fetch, monkeypatch):
    monkeypatch.setattr(factory, "get_research_provider", Extracting)
    fake_fetch.respond("ok", "thin_page.html")
    headers = await signed_in(api)
    _, status = await analyze(api, headers, "https://jobs.example.com/thin")
    assert status["status"] == "completed"


async def test_denied_domain_and_not_found_skip_extract(api, fake_fetch, monkeypatch):
    Extracting.calls = []
    monkeypatch.setattr(factory, "get_research_provider", Extracting)
    monkeypatch.setitem(
        config_loader["retrieval"]["extract_fallback"], "denied_domains", ["stepstone.de"]
    )
    headers = await signed_in(api)
    fake_fetch.respond("blocked", reason="http_429")
    _, status = await analyze(
        api, headers, "https://www.stepstone.de/stellenangebote--x--1234567-inline.html"
    )
    assert (status["status"], status["error_code"]) == ("needs_manual_input", "RETRIEVAL_BLOCKED")
    fake_fetch.respond("not_found", reason="http_404")
    _, status = await analyze(api, headers, "https://jobs.example.com/gone")
    assert status["error_code"] == "RETRIEVAL_NOT_FOUND"
    assert Extracting.calls == []


async def test_extract_failure_or_short_text_asks_for_paste(api, fake_fetch, monkeypatch):
    class Failing(FakeResearchProvider):
        async def extract(self, url):
            raise ProviderError("PROVIDER_QUOTA_EXCEEDED", "tavily", "http_432")

    class Short(FakeResearchProvider):
        async def extract(self, url):
            return "Sign in to see this job."

    headers = await signed_in(api)
    for provider in (Failing, Short):
        monkeypatch.setattr(factory, "get_research_provider", provider)
        fake_fetch.respond("blocked", reason="http_403")
        _, status = await analyze(api, headers, f"https://jobs.example.com/{provider.__name__}")
        assert (status["status"], status["error_code"]) == (
            "needs_manual_input",
            "RETRIEVAL_BLOCKED",
        )


@pytest.mark.parametrize(
    "page",
    [
        "No podemos identificar tu navegador. Para continuar, habilita JavaScript y las cookies. "
        * 20,
        "Access Denied. You don't have permission to access this page on this server. " * 20,
        "Join to see this job and thousands more on LinkedIn. Sign in to view full details. " * 20,
    ],
    ids=["infojobs-browser-check", "access-denied", "linkedin-wall"],
)
async def test_block_pages_from_extract_are_rejected(api, fake_fetch, monkeypatch, page):
    """Live finding: Tavily returned InfoJobs' browser-check page, which was analysed as an ad."""

    class BlockPage(FakeResearchProvider):
        async def extract(self, url):
            return page

    monkeypatch.setattr(factory, "get_research_provider", BlockPage)
    fake_fetch.respond("unreachable", reason="http_405")
    headers = await signed_in(api)
    _, status = await analyze(api, headers, "https://www.infojobs.net/madrid/x/of-id1")
    assert (status["status"], status["error_code"]) == ("needs_manual_input", "RETRIEVAL_FAILED")


async def test_extract_is_retried_once_when_empty(api, fake_fetch, monkeypatch):
    class Flaky(FakeResearchProvider):
        calls = 0

        async def extract(self, url):
            Flaky.calls += 1
            return None if Flaky.calls == 1 else AD

    monkeypatch.setattr(factory, "get_research_provider", Flaky)
    fake_fetch.respond("blocked", reason="http_429")
    headers = await signed_in(api)
    _, status = await analyze(
        api,
        headers,
        "https://www.stepstone.de/stellenangebote--Software-Developer-Zeuthen-DESY--14756712-inline.html",
    )
    assert status["status"] == "completed" and Flaky.calls == 2


async def test_linkedin_is_never_accessed_automatically(api, fake_fetch, monkeypatch):
    """ToS decision (2026-11-22): LinkedIn pages are neither fetched nor extracted; the user pastes."""
    Extracting.calls = []
    monkeypatch.setattr(factory, "get_research_provider", Extracting)
    headers = await signed_in(api)
    investigation_id, status = await analyze(
        api, headers, "https://de.linkedin.com/jobs/view/software-engineer-4487841532/"
    )
    assert (status["status"], status["error_code"]) == (
        "needs_manual_input",
        "RETRIEVAL_MANUAL_ONLY",
    )
    assert "terms don't allow automatic reading" in status["error_message_public"]
    assert fake_fetch.calls == [] and Extracting.calls == []
    resumed = await api.post(
        f"/jobs/{investigation_id}/manual-input", json={"job_description": AD}, headers=headers
    )
    assert resumed.status_code == 202
    await get_runner().wait_idle()
    assert (await api.get(f"/jobs/{investigation_id}/status", headers=headers)).json()[
        "status"
    ] == "completed"


async def test_analyze_this_page_uses_the_captured_text_without_fetching(api, fake_fetch, clean_db):
    """'Analyze this page' (G-120): text read from the user's open tab; WorthJob never fetches the URL."""
    Extracting.calls = []
    headers = await signed_in(api)
    created = await api.post(
        "/jobs/analyze",
        json={
            "url": "https://www.infojobs.net/madrid/software-engineer/of-id186fc4c9",
            "job_description": AD,
            "description_source": "page",
        },
        headers=headers,
    )
    assert created.status_code == 202
    await get_runner().wait_idle()
    investigation_id = created.json()["investigation_id"]
    status = (await api.get(f"/jobs/{investigation_id}/status", headers=headers)).json()
    assert status["status"] == "completed"
    assert fake_fetch.calls == [] and Extracting.calls == []
    report = (await api.get(f"/reports/{investigation_id}", headers=headers)).json()
    assert any("read from the page open in your browser" in d for d in report["disclosures"])
    assert not any("description you pasted" in d for d in report["disclosures"])
    events = run_sql(
        clean_db,
        "SELECT properties->>'capture' FROM worthjob.analytics_events WHERE event_name = 'job_scan_started'",
    )
    assert events == [("page",)]


async def test_page_capture_is_refused_for_manual_only_sites(api):
    headers = await signed_in(api)
    response = await api.post(
        "/jobs/analyze",
        json={
            "url": "https://www.linkedin.com/jobs/view/4487841532/",
            "job_description": AD,
            "description_source": "page",
        },
        headers=headers,
    )
    assert (
        response.status_code == 400 and response.json()["error_code"] == "PAGE_CAPTURE_NOT_ALLOWED"
    )
    pasted = await api.post(
        "/jobs/analyze",
        json={"url": "https://www.linkedin.com/jobs/view/4487841532/", "job_description": AD},
        headers=headers,
    )
    assert pasted.status_code == 202  # the user's own pasted text is always allowed
    bad = await api.post(
        "/jobs/analyze",
        json={"url": "https://x.example/1", "description_source": "scrape"},
        headers=headers,
    )
    assert bad.status_code == 422
