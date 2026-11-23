"""
#############################################################################
### Bring-your-own-key service file
###
### @file byok_service.py
### @author WorthJob team
### @date 2026
#############################################################################

Callers' own LLM keys for full-mode public API / MCP investigations (MCP plan phase M8).

* The key arrives in the ``X-LLM-Api-Key`` header (never in bodies or tool arguments) and is kept
  **only in this process's memory** for the investigation, then dropped. It's never stored in the
  database, logged, or put in errors.
* Because the key never leaves memory, full-mode investigations run in the API process
  (``RUN_MODE=all``). If the process restarts, the investigation fails as ``LLM_KEY_UNAVAILABLE``
  and the caller retries.
* Custom ``base_url`` values must be ``https`` and pass the SSRF guard (public addresses only,
  checked again on every connection).
"""

# Native imports
import time
import uuid
from dataclasses import dataclass, field
from typing import Literal, Optional

# Other files imports
from src.core_specs.configuration.settings import get_settings
from src.services.providers.gemini_provider import GeminiProvider
from src.services.providers.openai_compatible_provider import (
    DEFAULT_BASE_URL,
    OpenAICompatibleProvider,
)
from src.services.retrieval.url_guard import GuardedTransport, UrlBlockedError, check_url_shape
from src.utils.errors import AppError

"""VARIABLES-----------------------------------------------------------"""
KEY_TTL_SECONDS = 15 * 60
DEFAULT_MODELS = {"openai_compatible": "gpt-4o-mini"}
Provider = Literal["gemini", "openai_compatible"]


@dataclass(frozen=True)
class LLMConfig:
    """A caller's LLM settings for one investigation (repr never shows the key)."""

    provider: Provider
    model: Optional[str]
    base_url: Optional[str]
    api_key: str = field(repr=False)


_keys: dict[uuid.UUID, tuple[float, LLMConfig]] = {}

"""METHODS-----------------------------------------------------------"""


def validate(
    provider: Provider, api_key: Optional[str], model: Optional[str], base_url: Optional[str]
) -> LLMConfig:
    """
    Check a caller's LLM settings before an investigation is created.

    Raises:
        AppError: 400 ``LLM_KEY_REQUIRED`` / ``LLM_BASE_URL_BLOCKED`` / ``LLM_SETTINGS_INVALID``.
    """
    key = (api_key or "").strip()
    if not key:
        raise AppError(
            400,
            "LLM_KEY_REQUIRED",
            "Full mode uses your own LLM key: send it in the X-LLM-Api-Key header.",
        )
    if len(key) > 500 or any(ch.isspace() for ch in key):
        raise AppError(400, "LLM_SETTINGS_INVALID", "The LLM key isn't in a valid format.")
    if model is not None and not 0 < len(model) <= 100:
        raise AppError(400, "LLM_SETTINGS_INVALID", "The model name isn't valid.")
    if base_url is not None:
        if provider != "openai_compatible":
            raise AppError(400, "LLM_SETTINGS_INVALID", "base_url is only for openai_compatible.")
        try:
            parts = check_url_shape(base_url)
        except UrlBlockedError:
            parts = None
        if parts is None or parts.scheme != "https":
            raise AppError(
                400,
                "LLM_BASE_URL_BLOCKED",
                "base_url must be a public https address.",
            )
    return LLMConfig(provider=provider, model=model, base_url=base_url, api_key=key)


def hold(investigation_id: uuid.UUID, config: LLMConfig) -> None:
    """Keep the key in memory for this investigation (expires after ``KEY_TTL_SECONDS``)."""
    now = time.monotonic()
    for stale in [i for i, (t, _) in _keys.items() if now - t > KEY_TTL_SECONDS]:
        _keys.pop(stale, None)
    _keys[investigation_id] = (now, config)


def take(investigation_id: uuid.UUID) -> Optional[LLMConfig]:
    """Remove and return the investigation's key (None if it isn't in this process)."""
    entry = _keys.pop(investigation_id, None)
    return entry[1] if entry else None


def provider_for(config: LLMConfig):
    """Build an ``LLMProvider`` for the caller's settings."""
    settings = get_settings()
    if config.provider == "gemini":
        return GeminiProvider(
            api_key=config.api_key,
            model=config.model or settings.gemini_model,
            base_url=settings.gemini_api_base_url,
            timeout_seconds=settings.gemini_timeout_seconds,
            max_retries=1,
        )
    return OpenAICompatibleProvider(
        api_key=config.api_key,
        model=config.model or DEFAULT_MODELS["openai_compatible"],
        base_url=config.base_url or DEFAULT_BASE_URL,
        timeout_seconds=settings.gemini_timeout_seconds,
        transport=GuardedTransport() if config.base_url else None,
    )
