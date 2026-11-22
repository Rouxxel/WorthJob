"""
#############################################################################
### Fake LLM provider file
###
### @file fake_llm_provider.py
### @author WorthJob team
### @date 2026
#############################################################################

Deterministic, offline stand-in for the LLM (``LLM_PROVIDER=fake``), used by
tests, CI and offline presentations without API keys (ADR-007, ADR-013).

Every rendered prompt contains a ``<context_json>`` block (see
``prompt_service``); the fake reads it and returns plausible, schema-valid
outputs derived only from that context, never invented facts.
"""

# Native imports
import json
import re
from typing import Any

# Other files imports
from src.models.llm.analysis_schemas import EvidenceAnalysis, JobNormalization
from src.services.providers.errors import LLMOutputError
from src.services.providers.llm_provider import T

_CONTEXT = re.compile(r"<context_json>\s*(.*?)\s*</context_json>", re.DOTALL)


def read_context(prompt: str) -> dict[str, Any]:
    """Return the JSON context embedded in a rendered prompt ({} when absent)."""
    match = _CONTEXT.search(prompt)
    if not match:
        return {}
    try:
        return json.loads(match.group(1))
    except json.JSONDecodeError:
        return {}


class FakeLLMProvider:
    """Offline LLM returning deterministic outputs."""

    name = "fake"
    model = "fake-llm-1"

    def __init__(self):
        self.calls: list[str] = []

    async def generate_structured(self, prompt_id: str, prompt: str, schema: type[T]) -> T:
        """Return a deterministic instance of ``schema`` for ``prompt_id``."""
        self.calls.append(prompt_id)
        context = read_context(prompt)
        if schema is JobNormalization:
            return schema.model_validate(_normalization(context))
        if schema is EvidenceAnalysis:
            return schema.model_validate(_analysis(context))
        raise LLMOutputError(self.name, f"no fake response for {prompt_id}")


def _normalization(context: dict[str, Any]) -> dict[str, Any]:
    job = context.get("job", {})
    title = job.get("title")
    company = job.get("company")
    queries = []
    if company:
        queries += [
            {"purpose": "official_website", "query": f"{company} official website"},
            {"purpose": "careers_page", "query": f"{company} careers {title or ''}".strip()},
            {"purpose": "scam_reports", "query": f"{company} recruitment scam"},
        ]
    if title:
        queries.append(
            {"purpose": "duplicate_postings", "query": f'"{title}" job {company or ""}'.strip()}
        )
    work_mode = (
        job.get("work_mode")
        if job.get("work_mode") in ("remote", "hybrid", "onsite")
        else "unknown"
    )
    return {
        "title": title,
        "company": company,
        "location": job.get("location"),
        "work_mode": work_mode,
        "employment_type": "unknown",
        "salary": None,
        "responsibilities": [],
        "requirements": [],
        "risk_hypotheses": [],
        "research_queries": queries,
    }


def _analysis(context: dict[str, Any]) -> dict[str, Any]:
    evidence = context.get("evidence", [])
    official = next((e for e in evidence if e.get("source_type") == "official_site"), None)
    findings = []
    if official:
        findings.append(
            {
                "category": "transparency",
                "signal": "official_website_found",
                "statement": f"An official company website was found ({official.get('url')}).",
                "type": "verified_fact",
                "direction": "reassurance",
                "severity": "low",
                "confidence": "medium",
                "evidence_ids": [official["id"]],
            }
        )
    return {
        "company_identity_confirmed": "yes" if official else "unknown",
        "official_website": official.get("url") if official else None,
        "vacancy_on_official_site": "not_checked",
        "findings": findings,
        "unknowns": [] if evidence else ["No independent sources were available."],
    }
