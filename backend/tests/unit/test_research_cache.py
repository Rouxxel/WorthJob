"""Research results are cached so repeated employers don't spend credits again (MCP plan M6)."""

import pytest

from src.services import research_service
from src.services.providers.research_provider import SearchResult

pytestmark = pytest.mark.unit


class CountingProvider:
    name = "counting"

    def __init__(self):
        self.calls = 0

    async def search(self, query, max_results=5, include_domains=None):  # noqa: ARG002
        self.calls += 1
        return [
            SearchResult(
                url="https://acme.com/about", title="About Acme", snippet=f"{query} result"
            )
        ]


async def test_second_identical_query_is_served_from_the_cache(monkeypatch):
    store = {}
    monkeypatch.setattr(research_service, "cache_get", store.get)
    monkeypatch.setattr(
        research_service, "cache_set", lambda key, value, ttl: store.__setitem__(key, value) or True
    )
    provider = CountingProvider()
    first = await research_service._safe_search(provider, "Acme careers", 5)  # pylint: disable=protected-access
    second = await research_service._safe_search(provider, "Acme careers", 5)  # pylint: disable=protected-access
    assert provider.calls == 1 and first == second
    assert all(key.startswith("research:v1:counting:") and "Acme" not in key for key in store)
    await research_service._safe_search(provider, "Other query", 5)  # pylint: disable=protected-access
    assert provider.calls == 2


async def test_without_redis_every_query_calls_the_provider():
    provider = CountingProvider()
    await research_service._safe_search(provider, "Acme careers", 5)  # pylint: disable=protected-access
    await research_service._safe_search(provider, "Acme careers", 5)  # pylint: disable=protected-access
    assert provider.calls == 2
