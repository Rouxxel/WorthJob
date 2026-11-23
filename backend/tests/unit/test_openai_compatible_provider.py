"""OpenAI-compatible provider for callers' own keys (MCP plan phase M8)."""

import json

import httpx
import pytest
from pydantic import BaseModel

from src.services.providers.errors import ProviderError
from src.services.providers.openai_compatible_provider import OpenAICompatibleProvider

pytestmark = pytest.mark.unit

KEY = "fake-llm-key-for-tests"


class Answer(BaseModel):
    verdict: str
    score: int


def provider(handler):
    return OpenAICompatibleProvider(
        api_key=KEY, model="m-1", transport=httpx.MockTransport(handler)
    )


def reply(content):
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


async def test_structured_output_with_bearer_key_and_json_schema():
    seen = []

    def handler(request):
        seen.append(request)
        return reply(json.dumps({"verdict": "ok", "score": 7}))

    result = await provider(handler).generate_structured("p", "prompt", Answer)
    assert result == Answer(verdict="ok", score=7)
    assert seen[0].headers["authorization"] == f"Bearer {KEY}"
    body = json.loads(seen[0].content)
    assert body["response_format"]["type"] == "json_schema" and body["model"] == "m-1"
    assert KEY not in repr(provider(handler))


async def test_falls_back_to_json_object_and_repairs_once():
    calls = []

    def handler(request):
        calls.append(json.loads(request.content)["response_format"]["type"])
        if len(calls) == 1:
            return httpx.Response(400, json={"error": "json_schema unsupported"})
        if len(calls) == 2:
            return reply('{"verdict": "ok"}')  # missing score -> repair
        return reply('{"verdict": "ok", "score": 3}')

    assert (await provider(handler).generate_structured("p", "prompt", Answer)).score == 3
    assert calls == ["json_schema", "json_object", "json_object"]


@pytest.mark.parametrize(
    ("status", "code"),
    [(401, "PROVIDER_AUTH"), (429, "PROVIDER_QUOTA_EXCEEDED"), (500, "PROVIDER_UNAVAILABLE")],
)
async def test_errors_never_include_the_key(status, code):
    with pytest.raises(ProviderError) as error:
        await provider(lambda request: httpx.Response(status, text=KEY)).generate_structured(
            "p", "x", Answer
        )
    assert error.value.code == code and KEY not in str(error.value)
