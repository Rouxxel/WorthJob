"""
#############################################################################
### Provider errors file
###
### @file errors.py
### @author WorthJob team
### @date 2026
#############################################################################

Errors raised by AI and research providers. The pipeline treats every
provider error as a *degradation* (continue with less evidence and lower
confidence, PRD §19), never as a reason to invent data.

Messages never contain API keys, prompts or job/CV content.
"""


class ProviderError(Exception):
    """
    A provider call failed.

    Parameters:
        code (str): One of ``PROVIDER_TIMEOUT``, ``PROVIDER_UNAVAILABLE``,
            ``PROVIDER_QUOTA_EXCEEDED``, ``PROVIDER_AUTH``, ``PROVIDER_BAD_REQUEST``,
            ``LLM_OUTPUT_INVALID``, ``PROVIDER_NOT_CONFIGURED``.
        provider (str): ``gemini``, ``tavily`` or a fake.
        detail (str): Short, safe description for logs.
    """

    def __init__(self, code: str, provider: str, detail: str = ""):
        super().__init__(f"{provider}: {code} {detail}".strip())
        self.code = code
        self.provider = provider
        self.detail = detail


class LLMOutputError(ProviderError):
    """The model's output was not valid JSON for the requested schema (after one repair)."""

    def __init__(self, provider: str, detail: str = ""):
        super().__init__("LLM_OUTPUT_INVALID", provider, detail)


RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})
