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
from src.core_specs.configuration.config_loader import config_loader

# Other files imports
from src.models.report_models import (
    AlignmentSection,
    EvidenceItem,
    Finding,
    FitSection,
    JobOverview,
    RecommendationSection,
    ReportResponse,
    TrustSection,
)
from src.resources.db.orm import (
    AlignmentAssessmentOrm,
    EvidenceOrm,
    FitAssessmentOrm,
    InvestigationOrm,
    JobOrm,
    RiskReportOrm,
)

"""VARIABLES-----------------------------------------------------------"""
PLACEHOLDER_EXPLANATION = (
    "WorthJob hasn't evaluated this job yet: the Trust, Candidate Fit and Personal Alignment "
    "engines are still being built. The job details below were read from the advertisement."
)


def is_placeholder(investigation: InvestigationOrm) -> bool:
    """True when the investigation was produced by the stub engines."""
    return str((investigation.engine_versions or {}).get("pipeline", "")).startswith("stub")


def _disclosures(investigation: InvestigationOrm, extracted: dict[str, Any]) -> list[str]:
    if is_placeholder(investigation):
        notes = [
            "Placeholder report: the Trust, Candidate Fit and Personal Alignment engines are not "
            "implemented yet, so no scores or recommendation are shown."
        ]
    else:
        notes = [
            "The recommendation combines Trust (40%), Candidate Fit (35%) and Personal Alignment "
            "(25%); a critical trust warning always overrides the other scores."
        ]
    source = extracted.get("source")
    if source == "manual":
        notes.append(
            "Job details come from the description you pasted; the page itself was not read."
        )
    elif source == "page":
        notes.append(
            "Job details were read from the page open in your browser ('Analyze this page'); "
            "WorthJob didn't fetch the page itself."
        )
    elif source == "extract":
        notes.append(
            "This site blocks direct reading, so the advertisement text was retrieved through the "
            "research provider (Tavily Extract). Check important details on the original page."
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


TRUST_ONLY_EXPLANATION = (
    "Trust-only assessment: this label is based on scam risk, ghost-job risk and employer "
    "transparency. Candidate Fit and Personal Alignment are shown separately below and will be "
    "combined into the overall recommendation in a later update."
)


def _lock(section, feature: str, investigation: InvestigationOrm):
    """Mark an engine section as locked when the user's plan didn't include it."""
    features = (investigation.engine_versions or {}).get("features")
    if features is not None and feature not in features:
        section.availability = "locked"
        section.explanation = (
            "Included in the Plus and Pro plans. Upgrade in Settings to see this for new reports."
        )
    return section


def _fit_section(fit: FitAssessmentOrm | None) -> FitSection:
    if fit is None:
        return FitSection(availability="not_implemented")
    return FitSection(
        availability=fit.status,
        fit_score=fit.fit_score,
        confidence=fit.confidence,
        matching_skills=list(fit.matching_skills or []),
        relevant_experience=list(fit.relevant_experience or []),
        missing_or_unverified=list(fit.missing_or_unverified or []),
        experience_gaps=list(fit.experience_gaps or []),
        explanation=fit.explanation,
        requirements=list(fit.requirements or []),
    )


def _alignment_section(alignment: AlignmentAssessmentOrm | None) -> AlignmentSection:
    if alignment is None:
        return AlignmentSection(availability="not_implemented")
    return AlignmentSection(
        availability=alignment.status,
        alignment_score=alignment.alignment_score,
        confidence=alignment.confidence,
        matches=list(alignment.matches or []),
        conflicts=list(alignment.conflicts or []),
        unknowns=list(alignment.unknowns or []),
        dealbreakers=list(alignment.dealbreakers or []),
        explanation=alignment.explanation,
        dimensions=list(alignment.dimensions or []),
    )


def _trust_section(risk: RiskReportOrm | None) -> TrustSection:
    if risk is None:
        return TrustSection(availability="not_implemented")
    return TrustSection(
        availability="available",
        trust_score=risk.trust_score,
        scam_risk=risk.scam_risk,
        ghost_job_risk=risk.ghost_job_risk,
        transparency=risk.transparency,
        confidence=risk.confidence,
        critical_flags=[flag.get("statement", "") for flag in risk.critical_flags or []],
        findings=[
            Finding.model_validate({k: v for k, v in f.items() if k in Finding.model_fields})
            for f in risk.findings or []
        ],
        verification_steps=list(risk.verification_steps or []),
    )


def _recommendation(
    investigation: InvestigationOrm, risk: RiskReportOrm | None
) -> RecommendationSection:
    if risk is None or not investigation.recommendation_label:
        return RecommendationSection(
            availability="not_implemented", explanation=PLACEHOLDER_EXPLANATION
        )
    stored = (getattr(investigation, "analysis", None) or {}).get("recommendation")
    if not stored:  # trust-only reports created before Phase 8
        concerns = [f["statement"] for f in risk.findings or [] if f.get("direction") == "risk"][:5]
        positives = [
            f["statement"] for f in risk.findings or [] if f.get("direction") == "reassurance"
        ][:5]
        return RecommendationSection(
            availability="limited",
            label=investigation.recommendation_label,
            overall_score=float(investigation.overall_score)
            if investigation.overall_score is not None
            else None,
            explanation=TRUST_ONLY_EXPLANATION,
            key_positives=positives,
            key_concerns=concerns,
            confidence=investigation.confidence,
        )
    complete = set(stored.get("engines_used", [])) == {"trust", "fit", "alignment"}
    return RecommendationSection(
        availability="available" if complete else "limited",
        label=stored["label"],
        overall_score=stored.get("overall_score"),
        explanation=stored.get("narrative") or stored.get("explanation", ""),
        key_positives=stored.get("key_positives", []),
        key_concerns=stored.get("key_concerns", []),
        confidence=stored.get("confidence"),
    )


def next_steps(risk, fit, alignment, limit: int) -> list[str]:
    """
    Suggested next steps, built only from actual verification steps, possible or
    unknown dealbreakers, unknown key preferences and unverified must-haves (PRD §11.7).
    """
    steps = list((risk.verification_steps or []) if risk else [])
    if alignment:
        for d in alignment.dealbreakers or []:
            if d.get("status") in ("possible", "unknown"):
                steps.append(
                    f"Ask the employer about {d.get('label', d.get('id', '')).lower()} before applying."
                )
        for d in alignment.dimensions or []:
            if d.get("status") == "unknown" and d.get("dimension") in (
                "salary",
                "work_mode",
                "location",
                "employment_type",
            ):
                steps.append(
                    f"Ask about the {d.get('label', '').lower()}: the advertisement doesn't make it clear."
                )
    if fit:
        unverified = [
            r["requirement"]
            for r in fit.requirements or []
            if r.get("importance") == "must" and r.get("state") == "not_mentioned"
        ]
        if unverified:
            steps.append(
                f"If you have {', '.join(unverified[:3])}, add it to your profile; it's currently unverified."
            )
    return list(dict.fromkeys(steps))[:limit]


def explainability(risk, fit, alignment) -> dict:
    """PRD §10.4: attractive vs unsuitable aspects, risks, unknowns, and counts by finding type."""

    def item(text, source, type_="ai_interpretation", evidence_ids=None):
        return {
            "text": text,
            "source": source,
            "type": type_,
            "evidence_ids": list(evidence_ids or []),
        }

    attractive, unsuitable, risks, unknowns = [], [], [], []
    counts = {"verified_fact": 0, "ai_interpretation": 0, "community_opinion": 0, "unknown": 0}
    for f in (risk.findings or []) if risk else []:
        counts[f.get("type", "unknown")] = counts.get(f.get("type", "unknown"), 0) + 1
        entry = item(f["statement"], "trust", f.get("type"), f.get("evidence_ids"))
        if f.get("type") == "unknown":
            unknowns.append(entry)
        elif f.get("direction") == "risk":
            risks.append(entry)
        elif f.get("direction") == "reassurance":
            attractive.append(entry)
    for r in (fit.requirements or []) if fit else []:
        if r.get("state") in ("confirmed_by_cv", "confirmed_by_user"):
            attractive.append(item(f"You have: {r['requirement']}", "fit", "verified_fact"))
        elif r.get("state") in ("explicitly_lacking", "partially_met"):
            unsuitable.append(item(f"Gap: {r['requirement']}", "fit", "verified_fact"))
        elif r.get("state") == "not_mentioned":
            unknowns.append(item(f"Unverified requirement: {r['requirement']}", "fit", "unknown"))
    for d in (alignment.dimensions or []) if alignment else []:
        text = f"{d.get('label')}: {d.get('detail')}"
        if d.get("status") == "match":
            attractive.append(item(text, "alignment", evidence_ids=d.get("evidence_ids")))
        elif d.get("status") == "conflict":
            unsuitable.append(item(text, "alignment", evidence_ids=d.get("evidence_ids")))
        else:
            unknowns.append(item(text, "alignment", "unknown"))
    return {
        "attractive": attractive,
        "unsuitable": unsuitable,
        "risks": risks,
        "unknowns": unknowns,
        "counts_by_type": counts,
    }


def build_report(
    investigation: InvestigationOrm,
    job: JobOrm,
    evidence: list[EvidenceOrm] | None = None,
    risk: RiskReportOrm | None = None,
    fit: FitAssessmentOrm | None = None,
    alignment: AlignmentAssessmentOrm | None = None,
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
        recommendation=_recommendation(investigation, risk),
        trust=_trust_section(risk),
        fit=_lock(_fit_section(fit), "fit", investigation),
        alignment=_lock(_alignment_section(alignment), "alignment", investigation),
        evidence=_evidence_items(evidence or []),
        next_steps=next_steps(risk, fit, alignment, config_loader["scoring"]["max_next_steps"]),
        explainability=explainability(risk, fit, alignment) if risk else None,
        disclosures=_disclosures(investigation, extracted),
        engine_versions=dict(investigation.engine_versions or {}),
    )
