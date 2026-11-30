"""
#############################################################################
### Research service file
###
### @file research_service.py
### @author WorthJob team
### @date 2026
#############################################################################

Independent research for an investigation (PRD §14 steps 6–7, §13.2).

* Builds a **bounded query plan** (``RESEARCH_MAX_QUERIES_PER_INVESTIGATION``)
  from the normalized job: official website, careers page, scam reports,
  duplicate postings, then model-suggested queries.
* Runs searches in parallel; a failing query is skipped, and a fully failing
  provider gives ``coverage = "none"`` (the pipeline continues, PRD §19).
* Results are deduplicated by URL and classified (``official_site`` /
  ``careers_page`` / ``job_page`` / ``search_result``, reliability ``official``
  or ``independent``), then stored as ``evidence`` rows with stable ids
  ``ev_<position>``. Only links and short snippets are kept.
* Only job/company data is sent to the provider; never CV or preferences.
"""

# Native imports
import asyncio
import hashlib
import uuid
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any, Optional
from urllib.parse import urlsplit

# Other files imports
from src.core_specs.configuration.config_loader import config_loader
from src.resources.cache.redis_service import cache_get, cache_set
from src.core_specs.configuration.settings import get_settings
from src.models.llm.analysis_schemas import JobNormalization
from src.resources.db.engine import get_sessionmaker
from src.resources.db.orm import EvidenceOrm
from src.services.providers.errors import ProviderError
from src.services.providers.research_provider import ResearchProvider, SearchResult
from src.utils.custom_logger import log_handler

"""VARIABLES-----------------------------------------------------------"""
MAX_EVIDENCE = 15
CAREER_HINTS = ("career", "careers", "jobs", "join-us", "work-with-us", "vacanc")


@dataclass
class ResearchOutcome:
    """Evidence stored for one investigation plus coverage information."""

    evidence: list[dict[str, Any]] = field(default_factory=list)
    queries: list[str] = field(default_factory=list)
    failed_queries: int = 0
    provider_error: Optional[str] = None

    @property
    def coverage(self) -> str:
        """``full``, ``partial`` or ``none``."""
        if not self.queries or self.failed_queries == len(self.queries):
            return "none"
        return "partial" if self.failed_queries else "full"


def _domain(url: Optional[str]) -> str:
    if not url:
        return ""
    host = (urlsplit(url if "//" in url else f"https://{url}").hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def build_query_plan(job: JobNormalization, max_queries: int) -> list[str]:
    """
    Deterministic, bounded list of searches.

    Parameters:
        job (JobNormalization): Normalized job.
        max_queries (int): Upper bound.

    Returns:
        list[str]: Unique queries, most important first.
    """
    queries: list[str] = []
    company, title = job.company, job.title
    if company:
        queries += [
            f"{company} official website",
            f"{company} careers {title or ''}".strip(),
            f"{company} recruitment scam",
        ]
    if title:
        queries.append(f'"{title}" job {company or ""}'.strip())
    queries += [q.query for q in job.research_queries]
    unique = list(dict.fromkeys(q.strip() for q in queries if q and q.strip()))
    return unique[:max_queries]


def classify(result: SearchResult, official_domain: str, job_domain: str) -> tuple[str, str]:
    """Return ``(source_type, reliability)`` for a search result."""
    domain = _domain(result.url)
    path = urlsplit(result.url).path.lower()
    is_official = bool(official_domain) and (
        domain == official_domain or domain.endswith("." + official_domain)
    )
    if is_official:
        if any(hint in domain or hint in path for hint in CAREER_HINTS):
            return "careers_page", "official"
        return "official_site", "official"
    if job_domain and (domain == job_domain or domain.endswith("." + job_domain)):
        return "job_page", "independent"
    return "search_result", "independent"


def _cache_key(provider: ResearchProvider, query: str, max_results: int) -> str:
    digest = hashlib.sha256(f"{query}|{max_results}".encode()).hexdigest()[:32]
    return f"research:v1:{getattr(provider, 'name', 'provider')}:{digest}"


async def _safe_search(
    provider: ResearchProvider, query: str, max_results: int
) -> Optional[list[SearchResult]]:
    """
    One research query. Public web results are cached (Redis, ``api.research_cache_hours``) so
    repeated employers don't spend research credits again; no personal data is in the key or value.
    """
    key = _cache_key(provider, query, max_results)
    cached = cache_get(key)
    if isinstance(cached, list):
        return [SearchResult(**item) for item in cached]
    try:
        results = await provider.search(query, max_results=max_results)
        cache_set(
            key,
            [asdict(item) for item in results],
            int(config_loader["api"]["research_cache_hours"]) * 3600,
        )
        return results
    except ProviderError as exc:
        log_handler.warning("Research query failed (%s %s)", exc.provider, exc.code)
        return None


async def research(
    investigation_id: uuid.UUID,
    job: JobNormalization,
    job_url: str,
    provider: ResearchProvider,
) -> ResearchOutcome:
    """
    Run the query plan and persist evidence.

    Parameters:
        investigation_id (uuid.UUID): Investigation receiving the evidence.
        job (JobNormalization): Normalized job.
        job_url (str): Advertisement URL (stored as evidence ``ev_0``).
        provider (ResearchProvider): Search provider.

    Returns:
        ResearchOutcome: Stored evidence (as dicts with ids) and coverage.
    """
    settings = get_settings()
    outcome = ResearchOutcome(
        queries=build_query_plan(job, settings.research_max_queries_per_investigation)
    )
    official_domain = _domain(job.company_website)
    job_domain = _domain(job_url)
    now = datetime.now(UTC)

    items: list[dict[str, Any]] = [
        {
            "source_type": "job_page",
            "url": job_url,
            "title": job.title,
            "summary": "The job advertisement itself.",
            "reliability": "independent",
        }
    ]
    results = await asyncio.gather(
        *(_safe_search(provider, q, settings.tavily_max_results_per_query) for q in outcome.queries)
    )
    seen = {job_url}
    for batch in results:
        if batch is None:
            outcome.failed_queries += 1
            continue
        for result in batch:
            if result.url in seen or len(items) >= MAX_EVIDENCE:
                continue
            seen.add(result.url)
            source_type, reliability = classify(result, official_domain, job_domain)
            items.append(
                {
                    "source_type": source_type,
                    "url": result.url,
                    "title": (result.title or "")[:500] or None,
                    "summary": result.snippet,
                    "reliability": reliability,
                    "published_at_raw": result.published_at,
                }
            )
    if outcome.coverage == "none" and outcome.queries:
        outcome.provider_error = "research_unavailable"

    async with get_sessionmaker()() as session:
        for position, item in enumerate(items):
            session.add(
                EvidenceOrm(
                    investigation_id=investigation_id,
                    source_type=item["source_type"],
                    url=item["url"],
                    title=item["title"],
                    summary=item["summary"],
                    reliability=item["reliability"],
                    retrieved_at=now,
                    position=position,
                )
            )
            item["id"] = f"ev_{position}"
        await session.commit()
    outcome.evidence = items
    return outcome
