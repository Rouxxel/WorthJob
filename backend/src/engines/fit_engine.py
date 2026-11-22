"""
#############################################################################
### Candidate Fit Engine file
###
### @file fit_engine.py
### @author WorthJob team
### @date 2026
#############################################################################

Deterministic Candidate Fit Engine (PRD §6.2, §11.4; plan Phase 7, ADR-009).

Inputs: the job's normalized requirements, the **candidate profile snapshot**
(never the live profile) and the LLM's per-requirement classification
(``FitMapping``). This module computes every number. It never reads the output
of another engine.

Requirement states and their credit:

=====================  ======  ==========================================
state                  credit  meaning
=====================  ======  ==========================================
confirmed_by_cv        1.0     the CV-derived profile shows it
confirmed_by_user      0.9     only a skill the user added shows it
partially_met          0.5     related but weaker evidence
explicitly_lacking     0.0     the user said they don't have it (a gap)
not_mentioned          0.5     **unverified**, counted at 30 % weight
=====================  ======  ==========================================

Weights: must 3 · unknown 2 · nice 1. ``score = 100 · Σ(w·f·credit) / Σ(w·f)``,
where ``f = 0.3`` for ``not_mentioned``. Unverified requirements therefore
lower confidence much more than the score. Seniority: match +5, candidate
below −10, candidate above −5.

**A high fit score is not a prediction of hiring success.**
"""

# Native imports
from dataclasses import asdict, dataclass, field
from typing import Any, Optional

# Other files imports
from src.models.llm.engine_schemas import FitMapping

"""VARIABLES-----------------------------------------------------------"""
FIT_ENGINE_VERSION = "fit-1.0"
DISCLAIMER = "A high fit score is not a prediction of hiring success."
CREDIT = {
    "confirmed_by_cv": 1.0,
    "confirmed_by_user": 0.9,
    "partially_met": 0.5,
    "explicitly_lacking": 0.0,
    "not_mentioned": 0.5,
}
IMPORTANCE_WEIGHT = {"must": 3.0, "unknown": 2.0, "nice": 1.0}
UNVERIFIED_FACTOR = 0.3
SENIORITY_ADJUSTMENT = {"match": 5, "candidate_below": -10, "candidate_above": -5, "unknown": 0}


@dataclass
class FitAssessment:  # pylint: disable=too-many-instance-attributes
    """Fit Engine output (stored in ``fit_assessments``)."""

    status: str
    fit_score: Optional[int] = None
    confidence: Optional[str] = None
    requirements: list[dict[str, Any]] = field(default_factory=list)
    matching_skills: list[str] = field(default_factory=list)
    missing_or_unverified: list[str] = field(default_factory=list)
    relevant_experience: list[str] = field(default_factory=list)
    experience_gaps: list[str] = field(default_factory=list)
    explanation: str = ""
    version: str = FIT_ENGINE_VERSION

    def to_dict(self) -> dict[str, Any]:
        """JSON-ready dict."""
        return asdict(self)


def _words(text: str) -> str:
    return f" {' '.join(text.lower().replace('/', ' ').replace(',', ' ').split())} "


def _mentions(text: str, term: str) -> bool:
    term = " ".join(term.lower().split())
    return bool(term) and f" {term} " in _words(text)


def _is_manual_only(profile: dict[str, Any]) -> bool:
    """A profile without CV-derived content: only skills the user typed in."""
    cv_skills = [s for s in profile.get("skills") or [] if s.get("source") == "cv"]
    return not cv_skills and not profile.get("experience") and not profile.get("education")


def assess_fit(  # pylint: disable=too-many-locals
    *,
    job_requirements: list[dict[str, Any]],
    candidate_snapshot: Optional[dict[str, Any]],
    mapping: Optional[FitMapping],
) -> FitAssessment:
    """
    Compute the fit assessment.

    Parameters:
        job_requirements (list[dict]): ``[{text, importance}]`` from the normalized job.
        candidate_snapshot (dict | None): ``{version, data}`` frozen at analysis time.
        mapping (FitMapping | None): LLM classification (None when unavailable).

    Returns:
        FitAssessment: status, score, confidence and explanations.
    """
    if not candidate_snapshot or not candidate_snapshot.get("data"):
        return FitAssessment(
            status="unavailable",
            explanation="Upload a CV or add your skills to see how well you fit this role. "
            + DISCLAIMER,
        )
    profile = candidate_snapshot["data"]
    manual_only = _is_manual_only(profile)
    if not job_requirements:
        return FitAssessment(
            status="limited",
            explanation=(
                "The advertisement doesn't list clear requirements, so fit can't be scored. "
                + DISCLAIMER
            ),
        )
    if mapping is None:
        return FitAssessment(
            status="limited",
            explanation="The fit analysis was unavailable for this job, so fit can't be scored. "
            + DISCLAIMER,
        )

    by_text = {m.requirement.strip().lower(): m for m in mapping.requirements}
    lacking = profile.get("explicitly_lacking_skills") or []
    user_skills = {
        s["name"].lower() for s in profile.get("skills") or [] if s.get("source") == "user"
    }
    rows = []
    for requirement in job_requirements:
        text = requirement.get("text", "").strip()
        importance = requirement.get("importance") or "unknown"
        mapped = by_text.get(text.lower())
        state = mapped.state if mapped else "not_mentioned"
        evidence = mapped.evidence if mapped else None
        # The user's own statements win over the model: "don't have" is a gap,
        # and a user-only skill can't be "confirmed by CV"
        if any(_mentions(text, name) for name in lacking):
            state, evidence = "explicitly_lacking", "you said you don't have this"
        elif (
            state == "confirmed_by_cv"
            and evidence
            and evidence.lower().removeprefix("skills: ") in user_skills
        ):
            state = "confirmed_by_user"
        rows.append(
            {
                "requirement": text,
                "importance": importance,
                "state": state,
                "evidence": evidence,
                "note": mapped.note if mapped else None,
            }
        )

    numerator = denominator = 0.0
    for row in rows:
        weight = IMPORTANCE_WEIGHT.get(row["importance"], 2.0)
        factor = UNVERIFIED_FACTOR if row["state"] == "not_mentioned" else 1.0
        numerator += weight * factor * CREDIT[row["state"]]
        denominator += weight * factor
    score = round(100 * numerator / denominator) + SENIORITY_ADJUSTMENT[mapping.seniority_match]
    score = max(0, min(100, score))

    verified_share = sum(1 for r in rows if r["state"] != "not_mentioned") / len(rows)
    confidence = "high" if verified_share >= 0.7 else "medium" if verified_share >= 0.4 else "low"
    if manual_only and confidence == "high":
        confidence = "medium"

    matched = [
        r["requirement"] for r in rows if r["state"] in ("confirmed_by_cv", "confirmed_by_user")
    ]
    unverified = [r["requirement"] for r in rows if r["state"] == "not_mentioned"]
    gaps = [r["requirement"] for r in rows if r["state"] in ("explicitly_lacking", "partially_met")]
    must_gaps = [
        r for r in rows if r["importance"] == "must" and r["state"] == "explicitly_lacking"
    ]
    parts = [f"You match {len(matched)} of {len(rows)} requirements"]
    if unverified:
        parts.append(
            f"{len(unverified)} couldn't be verified from your profile (not counted as missing)"
        )
    if must_gaps:
        parts.append(f"{len(must_gaps)} required skill(s) you said you don't have")
    seniority_text = {
        "match": "Your seniority matches the role.",
        "candidate_below": "The role looks more senior than your profile.",
        "candidate_above": "You may be more senior than this role needs.",
        "unknown": "",
    }[mapping.seniority_match]
    explanation = (
        "; ".join(parts) + ". " + (seniority_text + " " if seniority_text else "") + DISCLAIMER
    )

    return FitAssessment(
        status="limited" if manual_only else "available",
        fit_score=score,
        confidence=confidence,
        requirements=rows,
        matching_skills=matched,
        missing_or_unverified=unverified,
        relevant_experience=list(mapping.relevant_experience)[:5],
        experience_gaps=gaps,
        explanation=explanation,
    )
