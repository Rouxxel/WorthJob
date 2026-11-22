"""
#############################################################################
### LLM analysis schemas file
###
### @file analysis_schemas.py
### @author WorthJob team
### @date 2026
#############################################################################

Structured outputs requested from the LLM (plan §4.3, PRD §14 steps 5 and 8).

* ``JobNormalization`` (prompt ``job_normalization``): cleaned job fields,
  requirements, recruitment details, risk hypotheses and research queries.
* ``EvidenceAnalysis`` (prompt ``evidence_analysis``): findings grounded in
  evidence ids, plus identity/vacancy checks and unknowns.

Unknown information must be ``null`` / ``"unknown"``; the schemas have no
fields for protected characteristics.
"""

# Native imports
from typing import Literal, Optional

# Third-party imports
from pydantic import Field

# Other files imports
from src.models.llm.clamped import ClampedModel

Tri = Literal["yes", "no", "unknown"]


class Salary(ClampedModel):
    """Advertised compensation; null when not stated."""

    minimum: Optional[float] = None
    maximum: Optional[float] = None
    currency: Optional[str] = Field(default=None, max_length=10)
    period: Optional[Literal["annual", "monthly", "hourly", "daily", "unknown"]] = None


class Requirement(ClampedModel):
    """One requirement from the advertisement."""

    text: str = Field(..., max_length=300)
    importance: Literal["must", "nice", "unknown"] = "unknown"


class RiskHypothesis(ClampedModel):
    """A possible risk signal worth checking with independent research."""

    signal: str = Field(..., max_length=80, description="Short id, e.g. upfront_payment_request")
    statement: str = Field(..., max_length=300)


class ResearchQuery(ClampedModel):
    """A web search the research step should run."""

    purpose: Literal[
        "official_website",
        "careers_page",
        "scam_reports",
        "duplicate_postings",
        "employer_reputation",
        "other",
    ]
    query: str = Field(..., min_length=3, max_length=200)


class JobNormalization(ClampedModel):
    """Normalized job advertisement (prompt ``job_normalization``)."""

    title: Optional[str] = Field(default=None, max_length=200)
    company: Optional[str] = Field(default=None, max_length=200)
    company_website: Optional[str] = Field(default=None, max_length=300)
    location: Optional[str] = Field(default=None, max_length=200)
    work_mode: Literal["remote", "hybrid", "onsite", "unknown"] = "unknown"
    employment_type: Literal[
        "full_time", "part_time", "internship", "contract", "freelance", "unknown"
    ] = "unknown"
    seniority: Optional[str] = Field(default=None, max_length=60)
    salary: Optional[Salary] = None
    responsibilities: list[str] = Field(default_factory=list, max_length=25)
    requirements: list[Requirement] = Field(default_factory=list, max_length=40)
    recruitment_process: Optional[str] = Field(default=None, max_length=500)
    contact_channels: list[str] = Field(default_factory=list, max_length=10)
    risk_hypotheses: list[RiskHypothesis] = Field(default_factory=list, max_length=10)
    research_queries: list[ResearchQuery] = Field(default_factory=list, max_length=8)


class LlmFinding(ClampedModel):
    """A finding as produced by the model, before code-level validation (plan §4.3)."""

    category: Literal["scam", "ghost_job", "transparency", "fit", "alignment", "general"]
    signal: str = Field(..., max_length=80)
    statement: str = Field(..., max_length=400)
    type: Literal["verified_fact", "ai_interpretation", "community_opinion", "unknown"]
    direction: Literal["risk", "reassurance", "neutral"]
    severity: Literal["low", "medium", "high", "critical"]
    confidence: Literal["low", "medium", "high"]
    evidence_ids: list[str] = Field(default_factory=list, max_length=10)
    why_it_matters: Optional[str] = Field(default=None, max_length=300)


class EvidenceAnalysis(ClampedModel):
    """Evidence-based analysis (prompt ``evidence_analysis``)."""

    company_identity_confirmed: Tri = "unknown"
    official_website: Optional[str] = Field(default=None, max_length=300)
    vacancy_on_official_site: Literal["yes", "no", "unknown", "not_checked"] = "not_checked"
    findings: list[LlmFinding] = Field(default_factory=list, max_length=30)
    unknowns: list[str] = Field(default_factory=list, max_length=20)
