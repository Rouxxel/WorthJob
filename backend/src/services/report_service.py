"""
#############################################################################
### Report service file
###
### @file report_service.py
### @author WorthJob team
### @date 2026
#############################################################################

Assembles the report (PRD §11) from an investigation and its job.

* The job overview comes from the investigation's own ``extracted_job``
  (fetched page or pasted text, Phase 3), falling back to the shared job row.
* Engine sections stay ``not_implemented`` until Phases 5–8, and placeholder
  reports say so explicitly (``is_placeholder``, disclosures), so incomplete
  engines are never presented as real (PRD §22).
"""

# Native imports
from typing import Any

# Other files imports
from src.models.report_models import (
    AlignmentSection,
    EvidenceItem,
    FitSection,
    JobOverview,
    RecommendationSection,
    ReportResponse,
    TrustSection,
)
from src.resources.db.orm import EvidenceOrm, InvestigationOrm, JobOrm

"""VARIABLES-----------------------------------------------------------"""
PLACEHOLDER_EXPLANATION = (
    "WorthJob hasn't evaluated this job yet: the Trust, Candidate Fit and Personal Alignment "
    "engines are still being built. The job details below were read from the advertisement."
)


def is_placeholder(investigation: InvestigationOrm) -> bool:
    """True when the investigation was produced by the stub engines."""
    return str((investigation.engine_versions or {}).get("pipeline", "")).startswith("stub")


def _disclosures(investigation: InvestigationOrm, extracted: dict[str, Any]) -> list[str]:
    notes = [
        "Placeholder report: the Trust, Candidate Fit and Personal Alignment engines are not "
        "implemented yet, so no scores or recommendation are shown."
    ]
    source = extracted.get("source")
    if source == "manual":
        notes.append(
            "Job details come from the description you pasted; the page itself was not read."
        )
    elif source == "fetched":
        warnings = extracted.get("warnings") or []
        if "no_structured_job_data" in warnings:
            notes.append(
                "The page had no structured job data, so details were read from the page text "
                "and may be incomplete."
            )
    else:
        notes.append("The job page was not retrieved.")
    analysis = getattr(investigation, "analysis", None) or {}
    degradations = analysis.get("degradations") or []
    if any(d.startswith("normalization:") for d in degradations):
        notes.append(
            "AI normalization was unavailable, so job details come from automatic parsing only."
        )
    if "research:unavailable" in degradations:
        notes.append(
            "Independent research was unavailable, so nothing could be verified "
            "against other sources."
        )
    elif (analysis.get("research") or {}).get("coverage") == "partial":
        notes.append("Some research queries failed, so independent evidence is incomplete.")
    if any(d.startswith("evidence_analysis:") for d in degradations):
        notes.append("The evidence-based AI analysis was unavailable.")
    if investigation.candidate_profile_snapshot is None:
        notes.append("No CV profile was available, so Candidate Fit will be limited.")
    if investigation.preferences_snapshot is None:
        notes.append("No career preferences were saved, so Personal Alignment will be limited.")
    return notes


def _evidence_items(evidence: list[EvidenceOrm]) -> list[EvidenceItem]:
    return [
        EvidenceItem(
            id=f"ev_{row.position}",
            source_type=row.source_type,
            url=row.url,
            title=row.title,
            publisher=row.publisher,
            published_at=row.published_at,
            summary=row.summary,
            reliability=row.reliability,
        )
        for row in sorted(evidence, key=lambda item: item.position)
    ]


def build_report(
    investigation: InvestigationOrm, job: JobOrm, evidence: list[EvidenceOrm] | None = None
) -> ReportResponse:
    """
    Build the report for a completed investigation.

    Parameters:
        investigation (InvestigationOrm): Completed investigation.
        job (JobOrm): Its shared job.
        evidence (list[EvidenceOrm] | None): Evidence stored for the investigation.

    Returns:
        ReportResponse: The report contract.
    """
    extracted = investigation.extracted_job or {}
    normalized = (getattr(investigation, "analysis", None) or {}).get("normalized_job") or {}
    source = extracted.get("source")

    def pick(field: str):
        value = normalized.get(field)
        if value not in (None, "", "unknown"):
            return value
        return extracted.get(field) if extracted else getattr(job, field)

    return ReportResponse(
        investigation_id=investigation.id,
        status="completed",
        is_placeholder=is_placeholder(investigation),
        created_at=investigation.created_at,
        completed_at=investigation.completed_at,
        job=JobOverview(
            title=pick("title"),
            company=pick("company"),
            location=pick("location"),
            employment_type=pick("employment_type"),
            work_mode=pick("work_mode"),
            salary=pick("salary") if isinstance(pick("salary"), dict) else None,
            original_url=job.source_url,
            domain=job.domain,
            retrieval_method="manual" if source == "manual" else job.retrieval_method,
            investigation_date=investigation.created_at,
        ),
        recommendation=RecommendationSection(
            availability="not_implemented", explanation=PLACEHOLDER_EXPLANATION
        ),
        trust=TrustSection(availability="not_implemented"),
        fit=FitSection(availability="not_implemented"),
        alignment=AlignmentSection(availability="not_implemented"),
        evidence=_evidence_items(evidence or []),
        disclosures=_disclosures(investigation, extracted),
        engine_versions=dict(investigation.engine_versions or {}),
    )
