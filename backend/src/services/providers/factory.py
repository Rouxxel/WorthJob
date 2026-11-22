"""
#############################################################################
### Provider factory file
###
### @file factory.py
### @author WorthJob team
### @date 2026
#############################################################################

Builds the configured providers from settings (``LLM_PROVIDER``,
``RESEARCH_PROVIDER``). Tests and CI always get the fakes.
"""

# Other files imports
from src.core_specs.configuration.settings import get_settings
from src.services.providers.fake_llm_provider import FakeLLMProvider
from src.services.providers.gemini_provider import GeminiProvider
from src.services.providers.llm_provider import LLMProvider
from src.services.providers.research_provider import (
    FakeResearchProvider,
    ResearchProvider,
    TavilyProvider,
)


def get_llm_provider() -> LLMProvider:
    """Return the configured LLM provider."""
    settings = get_settings()
    if settings.llm_provider == "gemini":
        return GeminiProvider(
            api_key=settings.gemini_api_key.get_secret_value(),
            model=settings.gemini_model,
            base_url=settings.gemini_api_base_url,
            timeout_seconds=settings.gemini_timeout_seconds,
            max_retries=settings.gemini_max_retries,
        )
    return FakeLLMProvider()


def get_research_provider() -> ResearchProvider:
    """Return the configured research provider."""
    settings = get_settings()
    if settings.research_provider == "tavily":
        return TavilyProvider(
            api_key=settings.tavily_api_key.get_secret_value(),
            base_url=settings.tavily_api_base_url,
            timeout_seconds=settings.tavily_timeout_seconds,
        )
    return FakeResearchProvider()
