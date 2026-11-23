"""
#############################################################################
### Evidence report service file
###
### @file evidence_report_service.py
### @author WorthJob team
### @date 2026
#############################################################################

Maps a stored investigation to the public ``EvidenceReportV1`` contract (ADR-0022), and finds
a reusable recent result for the same job (cached results cost 0 MCP units, ADR-0021).
"""

# Native imports
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Optional
from urllib.parse import urlparse

# Third-party imports
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.core_specs.configuration.config_loader import config_loader
from src.models.public_models import (
    CriticalFlag,
    EvidenceReportV1,
    EvidenceSource,
    JobDetails,
    PublicError,
    QualityScore,
    RecommendationV1,
    RiskScore,
    TrustFinding,
    TrustResult,
)
from src.resources.db.orm import EvidenceOrm, InvestigationOrm, JobOrm, RiskReportOrm

"""VARIABLES-----------------------------------------------------------"""
SNIPPET_LIMIT = 300
_STATUS = {"completed": "completed", "failed": "failed", "needs_manual_input": "needs_input"}

"""METHODS-----------------------------------------------------------"""


def risk_band(score: int) -> str:
    """low (<35), moderate (35–64), high (>=65); same thresholds as the extension."""
    return "high" if score >= 65 else "moderate" if score >= 35 else "low"


def quality_band(score: int) -> str:
    """limited (<35), moderate (35–64), good (>=65)."""
    return "good" if score >= 65 else "moderate" if score >= 35 else "limited"


def _snippet(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    text = " ".join(text.split())
    return text if len(text) <= SNIPPET_LIMIT else text[: SNIPPET_LIMIT - 1].rstrip() + "…"


def _domain(url: Optional[str]) -> Optional[str]:
    if not url:
        return None
    host = urlparse(url if "://" in url else f"https://{url}").hostname or ""
    return host.removeprefix("www.") or None


def _job(investigation: InvestigationOrm, job: JobOrm) -> Optional[JobDetails]:
    extracted: dict[str, Any] = investigation.extracted_job or {}
    normalized: dict[str, Any] = (investigation.analysis or {}).get("normalized_job") or {}
    if not extracted.get("source") and not normalized:
        return None
    return JobDetails(
        title=normalized.get("title") or extracted.get("title") or job.title,
        company=normalized.get("company") or extracted.get("company") or job.company,
        location=normalized.get("location") or extracted.get("location") or job.location,
        work_mode=normalized.get("work_mode") or extracted.get("work_mode") or "unknown",
        employment_type=extracted.get("employment_type"),
        salary=extracted.get("salary"),
        posted_at=extracted.get("date_posted"),
        valid_through=extracted.get("valid_through"),
        official_domain=_domain(normalized.get("company_website") or extracted.get("company_url")),
        source_url=job.source_url,
    )


def _trust(investigation: InvestigationOrm, risk: RiskReportOrm) -> TrustResult:
    basis = "deterministic" if investigation.analysis_mode == "evidence" else "llm"
    return TrustResult(
        basis=basis,
        trust_score=QualityScore(score=risk.trust_score, band=quality_band(risk.trust_score)),
        scam_risk=RiskScore(score=risk.scam_risk, band=risk_band(risk.scam_risk)),
        ghost_job_risk=RiskScore(score=risk.ghost_job_risk, band=risk_band(risk.ghost_job_risk)),
        transparency=QualityScore(score=risk.transparency, band=quality_band(risk.transparency)),
        confidence=risk.confidence or "low",
        critical_flags=[
            CriticalFlag(code=f["signal"], summary=f["statement"], evidence_ids=f["evidence_ids"])
            for f in risk.critical_flags or []
        ],
        findings=[
            TrustFinding(
                id=f["id"],
                category=f["category"],
                epistemic_type=f["type"],
                direction=f.get("direction", "risk"),
                severity=f.get("severity", "medium"),
                summary=f["statement"],
                evidence_ids=f.get("evidence_ids") or [],
            )
            for f in risk.findings or []
        ],
    )


def _recommendation(investigation: InvestigationOrm) -> Optional[RecommendationV1]:
    if investigation.analysis_mode == "evidence" or not investigation.recommendation_label:
        return None
    record = (investigation.analysis or {}).get("recommendation") or {}
    return RecommendationV1(
        label=investigation.recommendation_label,
        explanation=record.get("explanation"),
        key_concerns=[str(c) for c in (record.get("key_concerns") or [])][:5],
    )


def build_evidence_report(
    investigation: InvestigationOrm,
    job: JobOrm,
    evidence: list[EvidenceOrm],
    risk: Optional[RiskReportOrm],
) -> EvidenceReportV1:
    """
    Map an investigation to ``EvidenceReportV1``.

    Parameters:
        investigation (InvestigationOrm): Any status.
        job (JobOrm): Its job.
        evidence (list[EvidenceOrm]): Stored evidence.
        risk (RiskReportOrm | None): Trust result (completed investigations).

    Returns:
        EvidenceReportV1: The public result.
    """
    status = _STATUS.get(
        investigation.status, "queued" if investigation.status == "queued" else "running"
    )
    findings = (risk.findings if risk else None) or []
    error = None
    if status in ("failed", "needs_input") and investigation.error_code:
        error = PublicError(
            code=investigation.error_code,
            message=investigation.error_message_public or "The investigation couldn't finish.",
        )
    return EvidenceReportV1(
        investigation_id=investigation.id,
        status=status,
        mode="evidence" if investigation.analysis_mode == "evidence" else "full",
        created_at=investigation.created_at,
        completed_at=investigation.completed_at,
        job=_job(investigation, job),
        trust=_trust(investigation, risk) if risk and status == "completed" else None,
        evidence=[
            EvidenceSource(
                id=f"ev_{row.position}",
                source_type=row.source_type,
                url=row.url,
                title=row.title,
                publisher=row.publisher,
                published_at=row.published_at,
                reliability=row.reliability,
                snippet=_snippet(row.summary),
            )
            for row in sorted(evidence, key=lambda item: item.position)
        ],
        unknowns=[f["statement"] for f in findings if f.get("type") == "unknown"],
        verification_steps=list((risk.verification_steps if risk else None) or []),
        degradations=list((investigation.analysis or {}).get("degradations") or []),
        error=error,
        recommendation=_recommendation(investigation) if status == "completed" else None,
    )


async def load_evidence_report(
    session: AsyncSession, investigation: InvestigationOrm
) -> EvidenceReportV1:
    """Load the job, evidence and Trust result of an investigation and map it."""
    job = await session.get(JobOrm, investigation.job_id)
    evidence = list(
        (
            await session.execute(
                select(EvidenceOrm).where(EvidenceOrm.investigation_id == investigation.id)
            )
        ).scalars()
    )
    risk = await session.scalar(
        select(RiskReportOrm).where(RiskReportOrm.investigation_id == investigation.id)
    )
    return build_evidence_report(investigation, job, evidence, risk)


async def find_reusable(
    session: AsyncSession, user_id: uuid.UUID, job_id: uuid.UUID, now: Optional[datetime] = None
) -> Optional[InvestigationOrm]:
    """
    A completed evidence-mode API investigation of the same job by the same user, recent enough
    to reuse (``api.cache_hours``). Reusing it costs 0 MCP units.
    """
    now = now or datetime.now(UTC)
    since = now - timedelta(hours=int(config_loader["api"]["cache_hours"]))
    return await session.scalar(
        select(InvestigationOrm)
        .where(
            InvestigationOrm.user_id == user_id,
            InvestigationOrm.job_id == job_id,
            InvestigationOrm.source == "api",
            InvestigationOrm.analysis_mode == "evidence",
            InvestigationOrm.status == "completed",
            InvestigationOrm.deleted_at.is_(None),
            InvestigationOrm.created_at >= since,
        )
        .order_by(InvestigationOrm.created_at.desc())
        .limit(1)
    )
