"""
#############################################################################
### Gemini provider file
###
### @file gemini_provider.py
### @author WorthJob team
### @date 2026
#############################################################################

Google Gemini via its REST API (``models/{model}:generateContent``), using
``httpx`` directly instead of an SDK (ADR-016): one small, fully mockable
client with explicit timeouts and no hidden retries.

* JSON output: ``responseMimeType=application/json`` plus an inlined
  ``responseJsonSchema``. If the API rejects the schema (HTTP 400), the call
  is retried once in plain JSON mode; Pydantic validation is authoritative.
* Retries with jittered exponential backoff on 429/5xx/timeouts
  (``GEMINI_MAX_RETRIES``). A 429 that persists becomes ``PROVIDER_QUOTA_EXCEEDED``.
* Invalid JSON: one *repair* request quoting the validation error, then
  ``LLMOutputError``.
* The API key travels in the ``x-goog-api-key`` header (never in URLs or logs).
* Low temperature for stable, evidence-bound outputs.
"""

# Native imports
import asyncio
import json
import random
from collections.abc import Awaitable, Callable
from typing import Any, Optional

# Third-party imports
import httpx
from pydantic import BaseModel, ValidationError

# Other files imports
from src.services.providers.errors import RETRYABLE_STATUS, LLMOutputError, ProviderError
from src.services.providers.llm_provider import T, inline_json_schema
from src.utils.custom_logger import log_handler

"""VARIABLES-----------------------------------------------------------"""
REPAIR_INSTRUCTION = (
    "Your previous answer was not valid JSON for the required schema. "
    "Validation error: {error}. Return ONLY the corrected JSON object, with no prose."
)
Sleep = Callable[[float], Awaitable[None]]


class GeminiProvider:
    """
    Structured generation with Gemini.

    Parameters:
        api_key (str): Gemini API key (backend environment only).
        model (str): Model id, for example ``gemini-2.5-flash``.
        base_url (str): API base URL.
        timeout_seconds (float): Per-request timeout.
        max_retries (int): Retries for 429/5xx/timeouts.
        transport (httpx.AsyncBaseTransport | None): Injectable for tests.
        sleep (Sleep): Backoff sleep (injectable for tests).
    """

    name = "gemini"

    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str,
        timeout_seconds: float,
        max_retries: int,
        transport: Optional[httpx.AsyncBaseTransport] = None,
        sleep: Sleep = asyncio.sleep,
    ):
        self.model = model
        self._api_key = api_key
        self._url = f"{base_url.rstrip('/')}/models/{model}:generateContent"
        self._timeout = timeout_seconds
        self._max_retries = max_retries
        self._transport = transport
        self._sleep = sleep

    async def generate_structured(self, prompt_id: str, prompt: str, schema: type[T]) -> T:
        """Run the prompt and return a validated schema instance (see module docstring)."""
        json_schema: Optional[dict[str, Any]] = inline_json_schema(schema)
        contents = [{"role": "user", "parts": [{"text": prompt}]}]
        text, json_schema = await self._generate(contents, json_schema)
        try:
            return _parse(text, schema)
        except (ValueError, ValidationError) as first_error:
            log_handler.warning(
                "Gemini output invalid for %s (%s); requesting a repair",
                prompt_id,
                _error_locations(first_error),
            )
            contents += [
                {"role": "model", "parts": [{"text": text[:20000]}]},
                {
                    "role": "user",
                    "parts": [{"text": REPAIR_INSTRUCTION.format(error=_short(first_error))}],
                },
            ]
            repaired, _ = await self._generate(contents, json_schema)
            try:
                return _parse(repaired, schema)
            except (ValueError, ValidationError) as second_error:
                log_handler.warning(
                    "Gemini repair still invalid for %s (%s)",
                    prompt_id,
                    _error_locations(second_error),
                )
                raise LLMOutputError(
                    self.name, f"{prompt_id}: {_error_locations(second_error)}"
                ) from None

    async def _generate(
        self, contents: list[dict], json_schema: Optional[dict[str, Any]]
    ) -> tuple[str, Optional[dict[str, Any]]]:
        """POST with retries. Returns the text and the schema actually used."""
        attempt = 0
        while True:
            body = {
                "contents": contents,
                "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"},
            }
            if json_schema is not None:
                body["generationConfig"]["responseJsonSchema"] = json_schema
            try:
                async with httpx.AsyncClient(
                    transport=self._transport, timeout=self._timeout, trust_env=False
                ) as client:
                    response = await client.post(
                        self._url,
                        json=body,
                        headers={
                            "x-goog-api-key": self._api_key,
                            "content-type": "application/json",
                        },
                    )
            except httpx.TimeoutException:
                status = None
                error = ProviderError("PROVIDER_TIMEOUT", self.name, "timeout")
            except httpx.HTTPError as exc:
                status = None
                error = ProviderError("PROVIDER_UNAVAILABLE", self.name, type(exc).__name__)
            else:
                status = response.status_code
                if status == 200:
                    return _extract_text(response), json_schema
                if status == 400 and json_schema is not None and "schema" in response.text.lower():
                    log_handler.warning(
                        "Gemini rejected the response schema; retrying in JSON mode"
                    )
                    json_schema = None
                    continue
                error = _status_error(status, self.name)
            if (status is None or status in RETRYABLE_STATUS) and attempt < self._max_retries:
                attempt += 1
                await self._sleep(min(8.0, 2 ** (attempt - 1)) * (0.5 + random.random()))  # noqa: S311
                continue
            raise error


def _status_error(status: int, provider: str) -> ProviderError:
    if status == 429:
        return ProviderError("PROVIDER_QUOTA_EXCEEDED", provider, "http_429")
    if status in (401, 403):
        return ProviderError("PROVIDER_AUTH", provider, f"http_{status}")
    if status in (400, 404, 422):
        return ProviderError("PROVIDER_BAD_REQUEST", provider, f"http_{status}")
    return ProviderError("PROVIDER_UNAVAILABLE", provider, f"http_{status}")


def _extract_text(response: httpx.Response) -> str:
    try:
        data = response.json()
        usage = data.get("usageMetadata") or {}
        if usage:
            log_handler.info(
                "Gemini usage: prompt %s tokens, output %s tokens",
                usage.get("promptTokenCount"),
                usage.get("candidatesTokenCount"),
            )
        candidate = data["candidates"][0]
        return "".join(part.get("text", "") for part in candidate["content"]["parts"])
    except (ValueError, KeyError, IndexError, TypeError):
        raise LLMOutputError(
            "gemini", "no candidate text (possibly blocked by safety filters)"
        ) from None


def _parse(text: str, schema: type[BaseModel]) -> BaseModel:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        cleaned = cleaned[cleaned.find("{") :] if "{" in cleaned else cleaned
    return schema.model_validate(json.loads(cleaned))


def _short(error: Exception) -> str:
    return str(error).replace("\n", " ")[:300]


def _error_locations(error: Exception) -> str:
    """
    Field paths and error types of a validation error, without any values.

    Model output can contain CV text, so only locations such as
    ``experience.0.end:string_type`` are logged, never ``input_value``.
    """
    if isinstance(error, ValidationError):
        parts = [
            f"{'.'.join(str(p) for p in e.get('loc', ())) or '<root>'}:{e.get('type')}"
            for e in error.errors()[:8]
        ]
        return ", ".join(parts) + (" …" if error.error_count() > 8 else "")
    return "invalid JSON"
