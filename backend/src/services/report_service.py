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
    FitSection,
    JobOverview,
    RecommendationSection,
    ReportResponse,
    TrustSection,
)
from src.resources.db.orm import InvestigationOrm, JobOrm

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
    if investigation.candidate_profile_snapshot is None:
        notes.append("No CV profile was available, so Candidate Fit will be limited.")
    if investigation.preferences_snapshot is None:
        notes.append("No career preferences were saved, so Personal Alignment will be limited.")
    return notes


def build_report(investigation: InvestigationOrm, job: JobOrm) -> ReportResponse:
    """
    Build the report for a completed investigation.

    Parameters:
        investigation (InvestigationOrm): Completed investigation.
        job (JobOrm): Its shared job.

    Returns:
        ReportResponse: The report contract.
    """
    extracted = investigation.extracted_job or {}
    source = extracted.get("source")

    def pick(field: str):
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
            salary=pick("salary"),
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
        disclosures=_disclosures(investigation, extracted),
        engine_versions=dict(investigation.engine_versions or {}),
    )
