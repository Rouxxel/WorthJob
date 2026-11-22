"""Unit tests for the Gemini and Tavily providers (respx-mocked HTTP; no real API calls)."""

import json

import httpx
import pytest
import respx

from src.models.llm.analysis_schemas import JobNormalization
from src.services.providers import factory
from src.services.providers.errors import LLMOutputError, ProviderError
from src.services.providers.fake_llm_provider import FakeLLMProvider
from src.services.providers.gemini_provider import GeminiProvider
from src.services.providers.llm_provider import inline_json_schema
from src.services.providers.research_provider import FakeResearchProvider, TavilyProvider

pytestmark = pytest.mark.unit

GEMINI_URL = "https://gemini.test/v1beta/models/test-model:generateContent"
TAVILY_URL = "https://tavily.test/search"


def gemini_text(text: str, status: int = 200) -> httpx.Response:
    return httpx.Response(status, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})


def make_gemini(retries: int = 2, sleeps=None) -> GeminiProvider:
    async def no_sleep(seconds):
        if sleeps is not None:
            sleeps.append(seconds)

    return GeminiProvider(
        api_key="test-key-not-real",
        model="test-model",
        base_url="https://gemini.test/v1beta",
        timeout_seconds=5,
        max_retries=retries,
        sleep=no_sleep,
    )


VALID = json.dumps({"title": "Data Engineer", "work_mode": "remote"})


def test_inline_schema_has_no_refs():
    schema = inline_json_schema(JobNormalization)
    text = json.dumps(schema)
    assert "$ref" not in text and "$defs" not in text and '"title": "JobNormalization"' not in text
    assert schema["properties"]["requirements"]["items"]["properties"]["importance"]["enum"]


@respx.mock
async def test_gemini_success_sends_key_in_header_and_schema():
    route = respx.post(GEMINI_URL).mock(return_value=gemini_text(VALID))
    result = await make_gemini().generate_structured(
        "job_normalization.v1", "prompt", JobNormalization
    )
    assert result.title == "Data Engineer"
    request = route.calls.last.request
    assert request.headers["x-goog-api-key"] == "test-key-not-real"
    assert "key=" not in str(request.url)
    body = json.loads(request.content)
    assert body["generationConfig"]["responseMimeType"] == "application/json"
    assert "responseJsonSchema" in body["generationConfig"]


@respx.mock
async def test_gemini_retries_429_then_succeeds():
    sleeps = []
    respx.post(GEMINI_URL).mock(
        side_effect=[httpx.Response(429), httpx.Response(503), gemini_text(VALID)]
    )
    result = await make_gemini(retries=2, sleeps=sleeps).generate_structured(
        "p", "x", JobNormalization
    )
    assert result.work_mode == "remote"
    assert len(sleeps) == 2


@respx.mock
async def test_gemini_persistent_429_is_quota_exceeded():
    respx.post(GEMINI_URL).mock(return_value=httpx.Response(429))
    with pytest.raises(ProviderError) as error:
        await make_gemini(retries=1).generate_structured("p", "x", JobNormalization)
    assert error.value.code == "PROVIDER_QUOTA_EXCEEDED"


@pytest.mark.parametrize(
    ("status", "code"),
    [(401, "PROVIDER_AUTH"), (403, "PROVIDER_AUTH"), (404, "PROVIDER_BAD_REQUEST")],
)
@respx.mock
async def test_gemini_non_retryable_errors(status, code):
    route = respx.post(GEMINI_URL).mock(return_value=httpx.Response(status, text="nope"))
    with pytest.raises(ProviderError) as error:
        await make_gemini().generate_structured("p", "x", JobNormalization)
    assert error.value.code == code
    assert route.call_count == 1
    assert "test-key-not-real" not in str(error.value)


@respx.mock
async def test_gemini_schema_rejection_falls_back_to_json_mode():
    route = respx.post(GEMINI_URL).mock(
        side_effect=[
            httpx.Response(400, text="Invalid responseJsonSchema field"),
            gemini_text(VALID),
        ]
    )
    await make_gemini().generate_structured("p", "x", JobNormalization)
    second = json.loads(route.calls[1].request.content)
    assert "responseJsonSchema" not in second["generationConfig"]


@respx.mock
async def test_gemini_invalid_json_is_repaired_once():
    route = respx.post(GEMINI_URL).mock(side_effect=[gemini_text("not json"), gemini_text(VALID)])
    result = await make_gemini().generate_structured("p", "x", JobNormalization)
    assert result.title == "Data Engineer"
    repair = json.loads(route.calls[1].request.content)
    assert len(repair["contents"]) == 3
    assert "not valid JSON" in repair["contents"][2]["parts"][0]["text"]


@respx.mock
async def test_gemini_invalid_twice_raises_output_error():
    respx.post(GEMINI_URL).mock(
        side_effect=[gemini_text('{"work_mode": "moon"}'), gemini_text("still bad")]
    )
    with pytest.raises(LLMOutputError):
        await make_gemini().generate_structured("p", "x", JobNormalization)


@respx.mock
async def test_gemini_code_fenced_json_and_missing_candidates():
    respx.post(GEMINI_URL).mock(side_effect=[gemini_text("```json\n" + VALID + "\n```")])
    assert (
        await make_gemini().generate_structured("p", "x", JobNormalization)
    ).title == "Data Engineer"
    respx.post(GEMINI_URL).mock(return_value=httpx.Response(200, json={"candidates": []}))
    with pytest.raises(LLMOutputError):
        await make_gemini().generate_structured("p", "x", JobNormalization)


@respx.mock
async def test_gemini_timeouts_and_network_errors():
    respx.post(GEMINI_URL).mock(side_effect=httpx.ReadTimeout("slow"))
    with pytest.raises(ProviderError) as timeout:
        await make_gemini(retries=1).generate_structured("p", "x", JobNormalization)
    assert timeout.value.code == "PROVIDER_TIMEOUT"
    respx.post(GEMINI_URL).mock(side_effect=httpx.ConnectError("down"))
    with pytest.raises(ProviderError) as down:
        await make_gemini(retries=0).generate_structured("p", "x", JobNormalization)
    assert down.value.code == "PROVIDER_UNAVAILABLE"


def make_tavily() -> TavilyProvider:
    return TavilyProvider(api_key="tvly-test", base_url="https://tavily.test", timeout_seconds=5)


@respx.mock
async def test_tavily_success_maps_and_filters_results():
    route = respx.post(TAVILY_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "results": [
                    {
                        "url": "https://acme.example/",
                        "title": "Acme",
                        "content": "x" * 900,
                        "score": 0.9,
                    },
                    {"url": "javascript:alert(1)", "title": "bad"},
                ]
            },
        )
    )
    results = await make_tavily().search(
        "Acme careers", max_results=3, include_domains=["acme.example"]
    )
    assert [r.url for r in results] == ["https://acme.example/"]
    assert len(results[0].snippet) == 500
    assert results[0].domain == "acme.example"
    request = route.calls.last.request
    assert request.headers["authorization"] == "Bearer tvly-test"
    body = json.loads(request.content)
    assert body["include_raw_content"] is False
    assert body["include_domains"] == ["acme.example"]


@pytest.mark.parametrize(
    ("response", "code"),
    [
        (httpx.Response(401), "PROVIDER_AUTH"),
        (httpx.Response(432), "PROVIDER_QUOTA_EXCEEDED"),
        (httpx.Response(500), "PROVIDER_UNAVAILABLE"),
        (httpx.Response(200, text="not json"), "PROVIDER_UNAVAILABLE"),
    ],
)
@respx.mock
async def test_tavily_errors(response, code):
    respx.post(TAVILY_URL).mock(return_value=response)
    with pytest.raises(ProviderError) as error:
        await make_tavily().search("q")
    assert error.value.code == code


@respx.mock
async def test_tavily_timeout_and_network():
    respx.post(TAVILY_URL).mock(side_effect=httpx.ConnectTimeout("t"))
    with pytest.raises(ProviderError) as timeout:
        await make_tavily().search("q")
    assert timeout.value.code == "PROVIDER_TIMEOUT"
    respx.post(TAVILY_URL).mock(side_effect=httpx.ConnectError("down"))
    with pytest.raises(ProviderError):
        await make_tavily().search("q")


async def test_fakes_are_deterministic():
    research = FakeResearchProvider()
    first = await research.search("Acme official website", max_results=1)
    assert [r.url for r in first] == ["https://www.acme.example/"]
    llm = FakeLLMProvider()
    with pytest.raises(LLMOutputError):
        await llm.generate_structured("other", "no context", dict)  # type: ignore[arg-type]


def test_factory_selects_providers(settings_env):
    assert factory.get_llm_provider().name == "fake"
    assert factory.get_research_provider().name == "fake"
    settings_env(
        LLM_PROVIDER="gemini", GEMINI_API_KEY="k", RESEARCH_PROVIDER="tavily", TAVILY_API_KEY="t"
    )
    assert factory.get_llm_provider().name == "gemini"
    assert factory.get_research_provider().name == "tavily"


def test_inline_schema_keeps_fields_named_title_and_drops_size_constraints():
    """Live finding: Gemini rejected schemas with a dropped 'title' field and with too many length constraints."""
    from src.models.llm.candidate_schemas import CandidateProfile
    from src.services.providers.llm_provider import inline_json_schema

    schema = inline_json_schema(CandidateProfile)
    experience = schema["properties"]["experience"]
    items = experience["items"] if "items" in experience else experience["anyOf"][0]["items"]
    assert "title" in items["properties"]
    assert "title" not in schema  # metadata title removed
    text = str(schema)
    for key in ("maxLength", "maxItems", "pattern", "$ref", "$defs"):
        assert key not in text


@respx.mock
async def test_tavily_extract_returns_plain_text_and_maps_errors():
    from src.services.providers.research_provider import TavilyProvider, markdown_to_text

    provider = TavilyProvider("k", "https://api.tavily.com", 5)
    route = respx.post("https://api.tavily.com/extract").mock(
        return_value=httpx.Response(
            200,
            json={
                "results": [
                    {"url": "u", "raw_content": "### Title\n[Acme](https://a) ![](x.png) **Bold**"}
                ]
            },
        )
    )
    assert await provider.extract("https://jobs.example.com/1") == "Title\nAcme  Bold"
    assert route.calls[0].request.headers["Authorization"] == "Bearer k"
    respx.post("https://api.tavily.com/extract").mock(
        return_value=httpx.Response(200, json={"results": [], "failed_results": [{"url": "u"}]})
    )
    assert await provider.extract("https://jobs.example.com/1") is None
    respx.post("https://api.tavily.com/extract").mock(return_value=httpx.Response(432))
    with pytest.raises(ProviderError) as error:
        await provider.extract("https://jobs.example.com/1")
    assert error.value.code == "PROVIDER_QUOTA_EXCEEDED"
    assert markdown_to_text("plain") == "plain"
