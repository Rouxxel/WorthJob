"""
#############################################################################
### Report models file
###
### @file report_models.py
### @author WorthJob team
### @date 2026
#############################################################################

The report contract (PRD §11, plan §4.3/§4.4), defined in full from Phase 2
so the extension can render it while the engines are built in Phases 3–8.

Every engine section carries an ``availability`` flag:

* ``available``        - real engine output
* ``limited``          - partial output (for example Fit without a CV)
* ``unavailable``      - could not be produced (missing data or provider failure)
* ``not_implemented``  - the engine does not exist yet (placeholder reports)

Incomplete engines must never be presented as real (PRD §22).
"""

# Native imports
import uuid
from datetime import datetime
from typing import Any, Literal, Optional

# Third-party imports
from pydantic import BaseModel, Field

Availability = Literal["available", "limited", "unavailable", "not_implemented", "locked"]
Confidence = Literal["low", "medium", "high"]
RecommendationLabel = Literal[
    "strong_opportunity",
    "worth_considering",
    "proceed_with_caution",
    "low_priority",
    "do_not_apply",
]


class Finding(BaseModel):
    """One engine finding (plan §4.3 AI output contract)."""

    id: str
    category: str
    signal: str
    statement: str
    type: Literal["verified_fact", "ai_interpretation", "community_opinion", "unknown"]
    direction: Literal["risk", "reassurance", "neutral"]
    severity: Literal["low", "medium", "high", "critical"]
    confidence: Confidence
    evidence_ids: list[str] = Field(default_factory=list)
    why_it_matters: Optional[str] = None


class EvidenceItem(BaseModel):
    """A source cited by findings."""

    id: str
    source_type: str
    url: str
    title: Optional[str] = None
    publisher: Optional[str] = None
    published_at: Optional[datetime] = None
    summary: Optional[str] = None
    reliability: Literal["official", "independent", "anecdotal"]


class JobOverview(BaseModel):
    """PRD §11.1."""

    title: Optional[str] = None
    company: Optional[str] = None
    location: Optional[str] = None
    employment_type: Optional[str] = None
    work_mode: Optional[str] = None
    salary: Optional[dict[str, Any]] = None
    original_url: str
    domain: str
    retrieval_method: str
    investigation_date: datetime


class RecommendationSection(BaseModel):
    """PRD §11.2 and §10."""

    availability: Availability
    label: Optional[RecommendationLabel] = None
    overall_score: Optional[float] = Field(default=None, ge=0, le=100)
    explanation: str
    key_positives: list[str] = Field(default_factory=list)
    key_concerns: list[str] = Field(default_factory=list)
    confidence: Optional[Confidence] = None


class TrustSection(BaseModel):
    """PRD §11.3 (risk scores: higher = more risk)."""

    availability: Availability
    trust_score: Optional[int] = Field(default=None, ge=0, le=100)
    scam_risk: Optional[int] = Field(default=None, ge=0, le=100)
    ghost_job_risk: Optional[int] = Field(default=None, ge=0, le=100)
    transparency: Optional[int] = Field(default=None, ge=0, le=100)
    confidence: Optional[Confidence] = None
    critical_flags: list[str] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    verification_steps: list[str] = Field(default_factory=list)


class FitSection(BaseModel):
    """PRD §11.4."""

    availability: Availability
    fit_score: Optional[int] = Field(default=None, ge=0, le=100)
    confidence: Optional[Confidence] = None
    matching_skills: list[str] = Field(default_factory=list)
    relevant_experience: list[str] = Field(default_factory=list)
    missing_or_unverified: list[str] = Field(default_factory=list)
    experience_gaps: list[str] = Field(default_factory=list)
    explanation: Optional[str] = None
    requirements: list[dict[str, Any]] = Field(
        default_factory=list,
        description="Per requirement: requirement, importance, state, evidence, note",
    )


class AlignmentSection(BaseModel):
    """PRD §11.5."""

    availability: Availability
    alignment_score: Optional[int] = Field(default=None, ge=0, le=100)
    confidence: Optional[Confidence] = None
    matches: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    dealbreakers: list[dict[str, Any]] = Field(default_factory=list)
    unknowns: list[str] = Field(default_factory=list)
    explanation: Optional[str] = None
    dimensions: list[dict[str, Any]] = Field(
        default_factory=list,
        description=(
            "Per dimension: dimension, label, status (match/conflict/unknown), detail, "
            "evidence_ids, weight"
        ),
    )


class ReportResponse(BaseModel):
    """GET /reports/{investigation_id}."""

    investigation_id: uuid.UUID
    status: Literal["completed"]
    is_placeholder: bool = Field(
        ..., description="True while the analysis engines are not implemented (Phase 2–4)."
    )
    created_at: datetime
    completed_at: Optional[datetime] = None
    job: JobOverview
    recommendation: RecommendationSection
    trust: TrustSection
    fit: FitSection
    alignment: AlignmentSection
    community: Optional[dict[str, Any]] = Field(
        default=None, description="Community Intelligence (P2); null in the MVP."
    )
    next_steps: list[str] = Field(default_factory=list)
    explainability: Optional[dict[str, Any]] = Field(
        default=None,
        description=(
            "PRD 10.4: attractive, unsuitable, risks, unknowns ({text, source, type, evidence}) "
            "and counts by finding type"
        ),
    )
    evidence: list[EvidenceItem] = Field(default_factory=list)
    disclosures: list[str] = Field(
        default_factory=list, description="What could not be retrieved or analysed."
    )
    engine_versions: dict[str, Any] = Field(default_factory=dict)
