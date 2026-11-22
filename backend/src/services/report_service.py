"""
#############################################################################
### Report service file
###
### @file report_service.py
### @author WorthJob team
### @date 2026
#############################################################################

Assembles the report (PRD §11) from an investigation and its job.

Phase 2: only placeholder reports exist. They are explicit about it
(``is_placeholder``, ``availability = "not_implemented"`` everywhere, and a
disclosure), so incomplete engines are never presented as real (PRD §22).
Phases 5–8 fill the sections from the stored engine outputs.
"""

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
    "WorthJob hasn't analysed this job yet: the analysis engines are still being built. "
    "This placeholder confirms that your link was received and the investigation ran end to end."
)


def is_placeholder(investigation: InvestigationOrm) -> bool:
    """True when the investigation was produced by the stub pipeline."""
    return str((investigation.engine_versions or {}).get("pipeline", "")).startswith("stub")


def build_report(investigation: InvestigationOrm, job: JobOrm) -> ReportResponse:
    """
    Build the report for a completed investigation.

    Parameters:
        investigation (InvestigationOrm): Completed investigation.
        job (JobOrm): Its job.

    Returns:
        ReportResponse: The report contract.
    """
    disclosures = [
        "Placeholder report: the Trust, Candidate Fit and Personal Alignment engines are not "
        "implemented yet, so no scores or recommendation are shown.",
        "The job page has not been retrieved yet (job retrieval arrives in a later update).",
    ]
    if investigation.manual_job_description:
        disclosures.append(
            "Your pasted job description was saved and will be used once analysis is available."
        )
    if investigation.candidate_profile_snapshot is None:
        disclosures.append("No CV profile was available, so Candidate Fit will be limited.")
    if investigation.preferences_snapshot is None:
        disclosures.append(
            "No career preferences were saved, so Personal Alignment will be limited."
        )

    return ReportResponse(
        investigation_id=investigation.id,
        status="completed",
        is_placeholder=is_placeholder(investigation),
        created_at=investigation.created_at,
        completed_at=investigation.completed_at,
        job=JobOverview(
            title=job.title,
            company=job.company,
            location=job.location,
            employment_type=job.employment_type,
            work_mode=job.work_mode,
            salary=job.salary,
            original_url=job.source_url,
            domain=job.domain,
            retrieval_method="manual"
            if investigation.manual_job_description
            else job.retrieval_method,
            investigation_date=investigation.created_at,
        ),
        recommendation=RecommendationSection(
            availability="not_implemented", explanation=PLACEHOLDER_EXPLANATION
        ),
        trust=TrustSection(availability="not_implemented"),
        fit=FitSection(availability="not_implemented"),
        alignment=AlignmentSection(availability="not_implemented"),
        disclosures=disclosures,
        engine_versions=dict(investigation.engine_versions or {}),
    )
