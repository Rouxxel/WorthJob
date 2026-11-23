"""
#############################################################################
### OpenAI-compatible LLM provider file
###
### @file openai_compatible_provider.py
### @author WorthJob team
### @date 2026
#############################################################################

``LLMProvider`` for OpenAI-compatible chat-completions APIs (ADR-007), used for callers' own keys
(MCP plan phase M8, bring your own key).

* ``POST {base_url}/chat/completions`` with ``response_format: json_schema``; if the server
  rejects that, it retries in ``json_object`` mode. Output is validated (and repaired once) with
  the same rules as the Gemini provider.
* The key travels only in the ``Authorization`` header and is never logged or put in errors.
* Custom base URLs go through the SSRF guard (``GuardedTransport``: public addresses only).
"""

# Native imports
import json
from typing import Any, Optional

# Third-party imports
import httpx
from pydantic import ValidationError

# Other files imports
from src.services.providers.errors import LLMOutputError, ProviderError
from src.services.providers.gemini_provider import (
    REPAIR_INSTRUCTION,
    _error_locations,
    _parse,
    _short,
    _status_error,
)
from src.services.providers.llm_provider import T, inline_json_schema
from src.utils.custom_logger import log_handler

"""VARIABLES-----------------------------------------------------------"""
DEFAULT_BASE_URL = "https://api.openai.com/v1"


class OpenAICompatibleProvider:
    """
    Structured output through an OpenAI-compatible chat-completions endpoint.

    Parameters:
        api_key (str): The caller's key (in memory only).
        model (str): Model name, e.g. ``gpt-4o-mini``.
        base_url (str): API root (``https://…/v1``).
        timeout_seconds (float): Per-request timeout.
        transport (httpx.AsyncBaseTransport | None): Network transport (SSRF guard, tests).
    """

    name = "openai_compatible"

    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str = DEFAULT_BASE_URL,
        timeout_seconds: float = 60,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ):
        self.model = model
        self._api_key = api_key
        self._url = f"{base_url.rstrip('/')}/chat/completions"
        self._timeout = timeout_seconds
        self._transport = transport

    def __repr__(self) -> str:  # never show the key
        return f"OpenAICompatibleProvider(model={self.model!r})"

    async def generate_structured(self, prompt_id: str, prompt: str, schema: type[T]) -> T:
        """Run the prompt and return a validated schema instance."""
        messages = [{"role": "user", "content": prompt}]
        json_schema: Optional[dict[str, Any]] = inline_json_schema(schema)
        text, json_schema = await self._generate(messages, json_schema)
        try:
            return _parse(text, schema)
        except (ValueError, ValidationError) as first_error:
            log_handler.warning(
                "BYO-key output invalid for %s (%s); requesting a repair",
                prompt_id,
                _error_locations(first_error),
            )
            messages += [
                {"role": "assistant", "content": text[:20000]},
                {"role": "user", "content": REPAIR_INSTRUCTION.format(error=_short(first_error))},
            ]
            repaired, _ = await self._generate(messages, json_schema)
            try:
                return _parse(repaired, schema)
            except (ValueError, ValidationError) as second_error:
                raise LLMOutputError(
                    self.name, f"{prompt_id}: {_error_locations(second_error)}"
                ) from None

    async def _generate(
        self, messages: list[dict], json_schema: Optional[dict[str, Any]]
    ) -> tuple[str, Optional[dict[str, Any]]]:
        while True:
            response_format = (
                {"type": "json_schema", "json_schema": {"name": "result", "schema": json_schema}}
                if json_schema is not None
                else {"type": "json_object"}
            )
            body = {
                "model": self.model,
                "messages": messages,
                "temperature": 0.2,
                "response_format": response_format,
            }
            try:
                async with httpx.AsyncClient(
                    transport=self._transport, timeout=self._timeout, trust_env=False
                ) as client:
                    response = await client.post(
                        self._url,
                        json=body,
                        headers={"Authorization": f"Bearer {self._api_key}"},
                    )
            except httpx.TimeoutException:
                raise ProviderError("PROVIDER_TIMEOUT", self.name, "timeout") from None
            except httpx.HTTPError as exc:
                raise ProviderError("PROVIDER_UNAVAILABLE", self.name, type(exc).__name__) from None
            if response.status_code == 200:
                return _content(response, self.name), json_schema
            if response.status_code == 400 and json_schema is not None:
                json_schema = None  # server without json_schema support: plain JSON mode
                continue
            raise _status_error(response.status_code, self.name)


def _content(response: httpx.Response, provider: str) -> str:
    try:
        return str(response.json()["choices"][0]["message"]["content"] or "")
    except (KeyError, IndexError, TypeError, json.JSONDecodeError):
        raise LLMOutputError(provider, "unexpected response shape") from None
