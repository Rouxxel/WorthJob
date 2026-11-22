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
import re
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

    async def extract(self, url: str) -> Optional[str]:
        """Readable text of one public page fetched by the provider, or None."""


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
        self._extract_url = f"{base_url.rstrip('/')}/extract"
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
        items = (await self._post(self._url, body)).get("results", [])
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

    async def _post(self, url: str, body: dict) -> dict:
        """POST to Tavily and map transport/HTTP errors to ProviderError."""
        try:
            async with httpx.AsyncClient(
                transport=self._transport, timeout=self._timeout, trust_env=False
            ) as client:
                response = await client.post(
                    url, json=body, headers={"Authorization": f"Bearer {self._api_key}"}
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
            return response.json()
        except ValueError:
            raise ProviderError("PROVIDER_UNAVAILABLE", self.name, "invalid_json") from None

    async def extract(self, url: str) -> Optional[str]:
        """
        Fetch one public page through Tavily Extract (retrieval fallback, plan G-120).

        Returns:
            str | None: Plain text (Markdown images and link targets removed), or None.
        """
        data = await self._post(self._extract_url, {"urls": [url], "extract_depth": "basic"})
        for item in data.get("results", []):
            raw = str(item.get("raw_content") or "")
            if raw:
                return markdown_to_text(raw)[:_EXTRACT_MAX]
        return None


_MD_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_MD_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_MD_HEADING = re.compile(r"^\s{0,3}#{1,6}\s*", re.M)
_MD_EMPHASIS = re.compile(r"(\*\*|__)(.+?)\1")
_EXTRACT_MAX = 200_000


def markdown_to_text(markdown: str) -> str:
    """Strip Markdown images, link targets, headings and bold markers (keeps the visible text)."""
    text = _MD_IMAGE.sub("", markdown)
    text = _MD_LINK.sub(r"\1", text)
    text = _MD_HEADING.sub("", text)
    return _MD_EMPHASIS.sub(r"\2", text)


class FakeResearchProvider:
    """Deterministic offline research: one official-site and one independent result per query."""

    name = "fake"

    async def extract(self, url: str) -> Optional[str]:  # pylint: disable=unused-argument
        """Offline: no remote extraction."""
        return None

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
