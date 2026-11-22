"""Unit tests for the fetcher (redirects, limits, blocks) and deterministic extraction."""

from pathlib import Path

import httpx
import pytest

from src.services import job_extraction_service as extraction
from src.services.retrieval.fetcher import fetch_job_page, looks_like_challenge

pytestmark = pytest.mark.unit

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "jobs"


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def mock(handler):
    return httpx.MockTransport(handler)


def html(body: str, status: int = 200, **headers):
    return httpx.Response(
        status, headers={"content-type": "text/html; charset=utf-8", **headers}, text=body
    )


# --- Fetcher ----------------------------------------------------------------------------


async def test_ok_page_with_hash_and_honest_user_agent():
    seen = {}

    def handler(request):
        seen["ua"] = request.headers["user-agent"]
        seen["cookie"] = request.headers.get("cookie")
        return html(fixture("plain_page.html"))

    result = await fetch_job_page("https://jobs.example.com/1", transport=mock(handler))
    assert result.outcome == "ok"
    assert "Senior Backend Developer" in result.text
    assert len(result.content_hash) == 64
    assert seen["ua"].startswith("WorthJobBot")
    assert seen["cookie"] is None


async def test_redirects_are_followed_and_revalidated():
    def handler(request):
        if request.url.path == "/start":
            return httpx.Response(302, headers={"location": "/next"})
        if request.url.path == "/next":
            return httpx.Response(301, headers={"location": "https://other.example.com/final"})
        return html(fixture("plain_page.html"))

    result = await fetch_job_page("https://jobs.example.com/start", transport=mock(handler))
    assert result.outcome == "ok"
    assert result.final_url == "https://other.example.com/final"
    assert result.redirects == ["https://jobs.example.com/next", "https://other.example.com/final"]


@pytest.mark.parametrize(
    "location",
    [
        "http://127.0.0.1/admin",
        "http://169.254.169.254/latest/meta-data/",
        "http://localhost:8000/",
        "file:///etc/passwd",
        "http://[::ffff:10.0.0.1]/",
        "https://internal.example.com:8443/",
    ],
)
async def test_redirect_to_forbidden_target_is_blocked(location):
    calls = []

    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(302, headers={"location": location})

    result = await fetch_job_page("https://jobs.example.com/x", transport=mock(handler))
    assert result.outcome == "forbidden_address"
    assert calls == ["https://jobs.example.com/x"]  # the forbidden hop was never requested


async def test_cookies_set_by_redirects_are_not_sent():
    sent = []

    def handler(request):
        sent.append(request.headers.get("cookie"))
        if request.url.path == "/a":
            return httpx.Response(
                302, headers={"location": "/b", "set-cookie": "session=abc; Path=/"}
            )
        return html(fixture("plain_page.html"))

    result = await fetch_job_page("https://jobs.example.com/a", transport=mock(handler))
    assert result.outcome == "ok"
    assert sent == [None, None]


async def test_too_many_redirects():
    def handler(request):
        return httpx.Response(302, headers={"location": f"/loop{len(str(request.url))}"})

    result = await fetch_job_page("https://jobs.example.com/loop", transport=mock(handler))
    assert result.outcome == "unreachable"
    assert result.reason == "too_many_redirects"


async def test_redirect_without_location():
    result = await fetch_job_page(
        "https://jobs.example.com/x", transport=mock(lambda request: httpx.Response(302))
    )
    assert result.reason == "redirect_without_location"


@pytest.mark.parametrize(
    ("status", "outcome"),
    [
        (401, "blocked"),
        (403, "blocked"),
        (429, "blocked"),
        (404, "not_found"),
        (410, "not_found"),
        (500, "unreachable"),
    ],
)
async def test_http_statuses(status, outcome):
    result = await fetch_job_page(
        "https://jobs.example.com/x", transport=mock(lambda request: html("nope", status))
    )
    assert result.outcome == outcome


async def test_unsupported_content_type():
    def handler(request):
        return httpx.Response(200, headers={"content-type": "application/pdf"}, content=b"%PDF-1.7")

    result = await fetch_job_page("https://jobs.example.com/x.pdf", transport=mock(handler))
    assert result.outcome == "unsupported"


async def test_size_cap_by_header_and_by_stream(settings_env):
    settings_env(FETCH_MAX_BYTES="2048")
    declared = await fetch_job_page(
        "https://jobs.example.com/x",
        transport=mock(lambda request: html("x" * 10, **{"content-length": "999999"})),
    )
    streamed = await fetch_job_page(
        "https://jobs.example.com/x", transport=mock(lambda request: html("x" * 5000))
    )
    assert declared.outcome == streamed.outcome == "too_large"


async def test_bot_challenge_is_blocked():
    result = await fetch_job_page(
        "https://jobs.example.com/x",
        transport=mock(lambda request: html(fixture("bot_challenge.html"))),
    )
    assert result.outcome == "blocked"
    assert result.reason == "bot_challenge"


async def test_network_errors_and_timeouts():
    def refused(request):
        raise httpx.ConnectError("refused")

    def slow(request):
        raise httpx.ReadTimeout("slow")

    assert (
        await fetch_job_page("https://a.example/", transport=mock(refused))
    ).outcome == "unreachable"
    timeout = await fetch_job_page("https://a.example/", transport=mock(slow))
    assert (timeout.outcome, timeout.reason) == ("unreachable", "timeout")


async def test_initial_url_shape_is_checked():
    result = await fetch_job_page("http://10.0.0.1/", transport=mock(lambda request: html("x")))
    assert result.outcome == "forbidden_address"


def test_challenge_heuristic_ignores_recaptcha_on_apply_forms():
    assert not looks_like_challenge(
        '<script src="https://www.google.com/recaptcha/api.js"></script> Apply'
    )
    assert looks_like_challenge(fixture("bot_challenge.html"))


# --- Extraction ---------------------------------------------------------------------------


def test_json_ld_job_posting():
    job = extraction.extract_from_html(fixture("json_ld_posting.html"))
    assert job.has_json_ld is True
    assert job.title == "Data Engineer"
    assert job.company == "Acme Analytics"
    assert job.company_url == "https://acme-analytics.example"
    assert job.location == "Berlin, DE"
    assert job.employment_type == "full time"
    assert job.work_mode == "remote"
    assert job.salary == {"currency": "EUR", "min": 55000, "max": 70000, "unit": "YEAR"}
    assert (job.date_posted, job.valid_through) == ("2026-10-01", "2026-12-31")
    assert "Design batch and streaming pipelines" in job.description_text
    assert "<b>" not in job.description_text
    assert "should-not-appear" not in job.description_text
    assert job.has_enough_text
    assert job.warnings == []


def test_page_without_json_ld_uses_meta_and_visible_text():
    job = extraction.extract_from_html(fixture("plain_page.html"))
    assert job.has_json_ld is False
    assert job.title == "Senior Backend Developer | Example Board"
    assert job.company == "Example Board"
    assert job.work_mode == "hybrid"
    assert "mentoring two junior developers" in job.description_text
    for hidden in (
        "never extracted",
        "hidden-tracking-text",
        "color:red",
        "Example Board navigation",
        "Imprint",
    ):
        assert hidden not in job.description_text
    assert "no_structured_job_data" in job.warnings


def test_login_wall_has_too_little_text():
    job = extraction.extract_from_html(fixture("login_wall.html"))
    assert not job.has_enough_text
    assert "too_little_text" in job.warnings


def test_invalid_json_ld_is_ignored_and_types_lists_supported():
    page = (
        '<script type="application/ld+json">{not json</script>'
        '<script type="application/ld+json">[{"@type":["Thing","JobPosting"],"title":"QA Lead",'
        '"hiringOrganization":"Plain Org","employmentType":"CONTRACTOR",'
        '"jobLocation":[{"address":"Remote, EU"}],'
        '"baseSalary":{"currency":"EUR","value":40}}]</script>'
        "<p>" + "Testing role. " * 30 + "</p>"
    )
    job = extraction.extract_from_html(page)
    assert job.title == "QA Lead"
    assert job.company == "Plain Org"
    assert job.location == "Remote, EU"
    assert job.employment_type == "contractor"
    assert job.salary == {"currency": "EUR", "value": 40}


def test_pasted_text_extraction():
    text = "Product Designer\n\n\n  We are   hiring a product designer.  " + "Details. " * 40
    job = extraction.extract_from_text(text)
    assert job.source == "manual"
    assert job.title == "Product Designer"
    assert "We are hiring a product designer." in job.description_text
    assert "\n\n\n" not in job.description_text
    assert job.has_enough_text
    assert not extraction.extract_from_text("Too short").has_enough_text


def test_text_is_capped():
    job = extraction.extract_from_text("word " * 20000)
    assert job.text_length == extraction.MAX_TEXT_CHARS
