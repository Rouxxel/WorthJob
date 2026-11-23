"""
#############################################################################
### Job and investigation ORM file
###
### @file investigation_orm.py
### @author WorthJob team
### @date 2026
#############################################################################

Jobs (shared across users), investigations (per user, with immutable profile
and preference snapshots), the three engine assessments, and evidence
(PRD §15.4, plan §4.1 and §4.2).
"""

# Native imports
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Optional

# Third-party imports
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

# Other files imports
from src.resources.db.base import Base
from src.resources.db.orm.mixins import IdMixin, TimestampMixin, check_in

"""VARIABLES-----------------------------------------------------------"""
RETRIEVAL_METHODS = ("fetch", "manual", "apify", "extract")
INVESTIGATION_STATUSES = (
    "queued",
    "fetching",
    "extracting",
    "researching",
    "analyzing",
    "scoring",
    "completed",
    "needs_manual_input",
    "failed",
)
RECOMMENDATION_LABELS = (
    "strong_opportunity",
    "worth_considering",
    "proceed_with_caution",
    "low_priority",
    "do_not_apply",
)
CONFIDENCE_LEVELS = ("low", "medium", "high")
FIT_STATUSES = ("available", "limited", "unavailable")
EVIDENCE_SOURCE_TYPES = (
    "job_page",
    "official_site",
    "careers_page",
    "search_result",
    "community",
)
EVIDENCE_RELIABILITY = ("official", "independent", "anecdotal")

_JSONB_OBJECT = text("'{}'::jsonb")
_JSONB_ARRAY = text("'[]'::jsonb")


INVESTIGATION_SOURCES = ("extension", "api")
ANALYSIS_MODES = ("full", "evidence")


def _investigation_fk() -> Mapped[uuid.UUID]:
    return mapped_column(
        UUID(as_uuid=True), ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False
    )


def _score_check(column: str) -> CheckConstraint:
    return CheckConstraint(f"{column} IS NULL OR ({column} >= 0 AND {column} <= 100)", name=column)


class JobOrm(IdMixin, TimestampMixin, Base):
    """A job advertisement, shared by every user who investigates the same URL."""

    __tablename__ = "jobs"
    __table_args__ = (
        Index("uq_jobs_normalized_url", "normalized_url", unique=True),
        CheckConstraint(check_in("retrieval_method", RETRIEVAL_METHODS), name="retrieval_method"),
    )

    normalized_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    source_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    domain: Mapped[str] = mapped_column(String(255), nullable=False)
    title: Mapped[Optional[str]] = mapped_column(String(300))
    company: Mapped[Optional[str]] = mapped_column(String(300))
    location: Mapped[Optional[str]] = mapped_column(String(300))
    employment_type: Mapped[Optional[str]] = mapped_column(String(50))
    work_mode: Mapped[Optional[str]] = mapped_column(String(50))
    salary: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB)
    description_text: Mapped[Optional[str]] = mapped_column(Text)
    structured: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=_JSONB_OBJECT
    )
    retrieval_method: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default="fetch"
    )
    content_hash: Mapped[Optional[str]] = mapped_column(String(64))
    retrieved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class InvestigationOrm(IdMixin, TimestampMixin, Base):
    """One user's investigation of a job, with snapshots frozen at creation (PRD §5.3)."""

    __tablename__ = "investigations"
    __table_args__ = (
        CheckConstraint(check_in("status", INVESTIGATION_STATUSES), name="status"),
        CheckConstraint(
            "recommendation_label IS NULL OR "
            + check_in("recommendation_label", RECOMMENDATION_LABELS),
            name="recommendation_label",
        ),
        CheckConstraint(
            "confidence IS NULL OR " + check_in("confidence", CONFIDENCE_LEVELS), name="confidence"
        ),
        CheckConstraint("progress_pct >= 0 AND progress_pct <= 100", name="progress_pct"),
        _score_check("overall_score"),
        Index("ix_investigations_user_id_created_at", "user_id", "created_at"),
        Index("ix_investigations_job_id", "job_id"),
        Index("ix_investigations_status", "status"),
        CheckConstraint(check_in("source", INVESTIGATION_SOURCES), name="source"),
        CheckConstraint(check_in("analysis_mode", ANALYSIS_MODES), name="analysis_mode"),
        Index("ix_investigations_user_id_source_created_at", "user_id", "source", "created_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("jobs.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False, server_default="queued")
    # Where the investigation came from (extension, or the public API / MCP) and how it runs:
    # "full" (LLM engines) or "evidence" (no WorthJob LLM calls, ADR-0019)
    source: Mapped[str] = mapped_column(String(12), nullable=False, server_default="extension")
    api_key_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("api_keys.id", ondelete="SET NULL")
    )
    analysis_mode: Mapped[str] = mapped_column(String(12), nullable=False, server_default="full")
    stage: Mapped[Optional[str]] = mapped_column(String(30))
    progress_pct: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default=text("0")
    )
    error_code: Mapped[Optional[str]] = mapped_column(String(60))
    error_message_public: Mapped[Optional[str]] = mapped_column(String(500))
    # Job description pasted by this user (manual fallback, PRD §14); kept per investigation,
    # never written to the shared jobs row
    manual_job_description: Mapped[Optional[str]] = mapped_column(Text)
    # Job details as extracted for THIS investigation (fetched page or pasted text, Phase 3)
    extracted_job: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB)
    # AI normalization, evidence analysis, research coverage and degradations (Phase 4)
    analysis: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB)
    candidate_profile_snapshot: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB)
    preferences_snapshot: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB)
    recommendation_label: Mapped[Optional[str]] = mapped_column(String(30))
    overall_score: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2))
    confidence: Mapped[Optional[str]] = mapped_column(String(10))
    weights_used: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=_JSONB_OBJECT
    )
    engine_versions: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=_JSONB_OBJECT
    )
    prompt_versions: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=_JSONB_OBJECT
    )
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class RiskReportOrm(IdMixin, TimestampMixin, Base):
    """Trust Engine output (PRD §6.1). Risk scores: higher = more risk."""

    __tablename__ = "risk_reports"
    __table_args__ = (
        Index("uq_risk_reports_investigation_id", "investigation_id", unique=True),
        _score_check("scam_risk"),
        _score_check("ghost_job_risk"),
        _score_check("transparency"),
        _score_check("trust_score"),
        CheckConstraint(
            "confidence IS NULL OR " + check_in("confidence", CONFIDENCE_LEVELS), name="confidence"
        ),
    )

    investigation_id: Mapped[uuid.UUID] = _investigation_fk()
    scam_risk: Mapped[Optional[int]] = mapped_column(SmallInteger)
    ghost_job_risk: Mapped[Optional[int]] = mapped_column(SmallInteger)
    transparency: Mapped[Optional[int]] = mapped_column(SmallInteger)
    trust_score: Mapped[Optional[int]] = mapped_column(SmallInteger)
    confidence: Mapped[Optional[str]] = mapped_column(String(10))
    critical_flags: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, server_default=_JSONB_ARRAY
    )
    findings: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=_JSONB_ARRAY)
    verification_steps: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, server_default=_JSONB_ARRAY
    )


class FitAssessmentOrm(IdMixin, TimestampMixin, Base):
    """Candidate Fit Engine output (PRD §6.2)."""

    __tablename__ = "fit_assessments"
    __table_args__ = (
        Index("uq_fit_assessments_investigation_id", "investigation_id", unique=True),
        CheckConstraint(check_in("status", FIT_STATUSES), name="status"),
        _score_check("fit_score"),
        CheckConstraint(
            "confidence IS NULL OR " + check_in("confidence", CONFIDENCE_LEVELS), name="confidence"
        ),
    )

    investigation_id: Mapped[uuid.UUID] = _investigation_fk()
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="unavailable")
    fit_score: Mapped[Optional[int]] = mapped_column(SmallInteger)
    confidence: Mapped[Optional[str]] = mapped_column(String(10))
    matching_skills: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, server_default=_JSONB_ARRAY
    )
    missing_or_unverified: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, server_default=_JSONB_ARRAY
    )
    relevant_experience: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, server_default=_JSONB_ARRAY
    )
    experience_gaps: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, server_default=_JSONB_ARRAY
    )
    explanation: Mapped[Optional[str]] = mapped_column(Text)
    # Per-requirement mapping: requirement, importance, state, evidence (Phase 7)
    requirements: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, server_default=_JSONB_ARRAY
    )


class AlignmentAssessmentOrm(IdMixin, TimestampMixin, Base):
    """Personal Alignment Engine output (PRD §6.3)."""

    __tablename__ = "alignment_assessments"
    __table_args__ = (
        Index("uq_alignment_assessments_investigation_id", "investigation_id", unique=True),
        CheckConstraint(check_in("status", FIT_STATUSES), name="status"),
        _score_check("alignment_score"),
        CheckConstraint(
            "confidence IS NULL OR " + check_in("confidence", CONFIDENCE_LEVELS), name="confidence"
        ),
    )

    investigation_id: Mapped[uuid.UUID] = _investigation_fk()
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="unavailable")
    alignment_score: Mapped[Optional[int]] = mapped_column(SmallInteger)
    confidence: Mapped[Optional[str]] = mapped_column(String(10))
    matches: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=_JSONB_ARRAY)
    conflicts: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=_JSONB_ARRAY)
    unknowns: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=_JSONB_ARRAY)
    dealbreakers: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, server_default=_JSONB_ARRAY
    )
    explanation: Mapped[Optional[str]] = mapped_column(Text)
    # Per-dimension results: dimension, label, status, detail, evidence_ids (Phase 7)
    dimensions: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, server_default=_JSONB_ARRAY
    )


class EvidenceOrm(IdMixin, TimestampMixin, Base):
    """A source supporting findings: link plus a concise summary, never bulk content."""

    __tablename__ = "evidence"
    __table_args__ = (
        Index("ix_evidence_investigation_id", "investigation_id"),
        CheckConstraint(check_in("source_type", EVIDENCE_SOURCE_TYPES), name="source_type"),
        CheckConstraint(check_in("reliability", EVIDENCE_RELIABILITY), name="reliability"),
    )

    investigation_id: Mapped[uuid.UUID] = _investigation_fk()
    source_type: Mapped[str] = mapped_column(String(20), nullable=False)
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    title: Mapped[Optional[str]] = mapped_column(String(500))
    publisher: Mapped[Optional[str]] = mapped_column(String(255))
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    retrieved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    summary: Mapped[Optional[str]] = mapped_column(Text)
    reliability: Mapped[str] = mapped_column(String(20), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))


class InvestigationFeedbackOrm(IdMixin, TimestampMixin, Base):
    """User feedback on a report (PRD §18): one row per user and investigation."""

    __tablename__ = "investigation_feedback"
    __table_args__ = (
        Index(
            "uq_investigation_feedback_investigation_user",
            "investigation_id",
            "user_id",
            unique=True,
        ),
    )

    investigation_id: Mapped[uuid.UUID] = _investigation_fk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    useful: Mapped[bool] = mapped_column(Boolean, nullable=False)
    changed_decision: Mapped[Optional[bool]] = mapped_column(Boolean)
    inaccurate_finding: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    finding_id: Mapped[Optional[str]] = mapped_column(String(80))
    comment: Mapped[Optional[str]] = mapped_column(String(500))


JOB_STATUSES = ("queued", "running", "done", "failed")


class InvestigationJobOrm(TimestampMixin, Base):
    """
    Durable work queue entry for one investigation (ADR-0023). Workers claim rows with
    ``SELECT … FOR UPDATE SKIP LOCKED``; stale ``running`` rows are re-queued.
    """

    __tablename__ = "investigation_jobs"
    __table_args__ = (
        CheckConstraint(check_in("status", JOB_STATUSES), name="status"),
        Index("ix_investigation_jobs_status_run_after", "status", "run_after"),
    )

    investigation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("investigations.id", ondelete="CASCADE"),
        primary_key=True,
    )
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="queued")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    run_after: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    locked_by: Mapped[Optional[str]] = mapped_column(String(120))
    locked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    last_error_code: Mapped[Optional[str]] = mapped_column(String(60))
