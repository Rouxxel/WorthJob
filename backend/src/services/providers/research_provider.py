"""
#############################################################################
### Research providers file
###
### @file research_provider.py
### @author WorthJob team
### @date 2026
#############################################################################

Independent web research (PRD §13.2, ADR-007).

* ``ResearchProvider`` protocol: ``search(query, max_results, include_domains)``.
* ``TavilyProvider``: Tavily REST ``POST /search`` over ``httpx`` (Bearer key,
  explicit timeout, no SDK; ADR-016).
* ``FakeResearchProvider``: deterministic offline results.

Only job and company information is ever sent to research providers; CV and
preference data never are (plan §4.5 data minimization).
"""

# Native imports
from dataclasses import dataclass
from typing import Optional, Protocol
from urllib.parse import urlsplit

# Third-party imports
import httpx

# Other files imports
from src.services.providers.errors import ProviderError

_SUMMARY_MAX = 500


@dataclass(frozen=True)
class SearchResult:
    """One search result (summary truncated; no bulk page content is kept)."""

    url: str
    title: Optional[str]
    snippet: str
    published_at: Optional[str] = None
    score: Optional[float] = None

    @property
    def domain(self) -> str:
        """Lower-case host of the result URL."""
        return (urlsplit(self.url).hostname or "").lower()


class ResearchProvider(Protocol):
    """Web research interface."""

    name: str

    async def search(
        self, query: str, max_results: int = 5, include_domains: Optional[list[str]] = None
    ) -> list[SearchResult]:
        """Run a web search and return results."""


class TavilyProvider:
    """
    Tavily search.

    Parameters:
        api_key (str): Tavily key (backend environment only).
        base_url (str): API base URL.
        timeout_seconds (float): Request timeout.
        transport (httpx.AsyncBaseTransport | None): Injectable for tests.
    """

    name = "tavily"

    def __init__(
        self,
        api_key: str,
        base_url: str,
        timeout_seconds: float,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ):
        self._api_key = api_key
        self._url = f"{base_url.rstrip('/')}/search"
        self._timeout = timeout_seconds
        self._transport = transport

    async def search(
        self, query: str, max_results: int = 5, include_domains: Optional[list[str]] = None
    ) -> list[SearchResult]:
        """Search the web (basic depth, no raw page content)."""
        body = {
            "query": query[:400],
            "max_results": max_results,
            "search_depth": "basic",
            "include_answer": False,
            "include_raw_content": False,
        }
        if include_domains:
            body["include_domains"] = include_domains[:5]
        try:
            async with httpx.AsyncClient(
                transport=self._transport, timeout=self._timeout, trust_env=False
            ) as client:
                response = await client.post(
                    self._url, json=body, headers={"Authorization": f"Bearer {self._api_key}"}
                )
        except httpx.TimeoutException:
            raise ProviderError("PROVIDER_TIMEOUT", self.name, "timeout") from None
        except httpx.HTTPError as exc:
            raise ProviderError("PROVIDER_UNAVAILABLE", self.name, type(exc).__name__) from None
        if response.status_code in (401, 403):
            raise ProviderError("PROVIDER_AUTH", self.name, f"http_{response.status_code}")
        if response.status_code in (429, 432, 433):
            raise ProviderError(
                "PROVIDER_QUOTA_EXCEEDED", self.name, f"http_{response.status_code}"
            )
        if response.status_code != 200:
            raise ProviderError("PROVIDER_UNAVAILABLE", self.name, f"http_{response.status_code}")
        try:
            items = response.json().get("results", [])
        except ValueError:
            raise ProviderError("PROVIDER_UNAVAILABLE", self.name, "invalid_json") from None
        results = []
        for item in items:
            url = str(item.get("url") or "")
            if not url.startswith(("http://", "https://")):
                continue
            results.append(
                SearchResult(
                    url=url[:2048],
                    title=(item.get("title") or None),
                    snippet=str(item.get("content") or "")[:_SUMMARY_MAX],
                    published_at=item.get("published_date"),
                    score=item.get("score"),
                )
            )
        return results


class FakeResearchProvider:
    """Deterministic offline research: one official-site and one independent result per query."""

    name = "fake"

    def __init__(self):
        self.queries: list[str] = []

    async def search(
        self, query: str, max_results: int = 5, include_domains: Optional[list[str]] = None
    ) -> list[SearchResult]:
        """Return synthetic results under reserved example domains."""
        self.queries.append(query)
        slug = "".join(ch for ch in query.lower().split(" ")[0] if ch.isalnum()) or "company"
        results = [
            SearchResult(
                url=f"https://www.{slug}.example/",
                title=f"{query.split(' ')[0]} — official site",
                snippet=f"Official website for {query.split(' ')[0]}.",
            ),
            SearchResult(
                url=f"https://news.example.org/{slug}",
                title=f"Coverage of {query.split(' ')[0]}",
                snippet=f"Independent article mentioning {query.split(' ')[0]}.",
            ),
        ]
        return results[:max_results]
