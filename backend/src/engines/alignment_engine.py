"""
#############################################################################
### Personal Alignment Engine file
###
### @file alignment_engine.py
### @author WorthJob team
### @date 2026
#############################################################################

Deterministic Personal Alignment Engine (PRD §6.3, §7.2, §7.3, §11.5; plan
Phase 7, ADR-009).

Inputs: the normalized job, the **preferences snapshot** (with the user's career
goals) and the LLM's soft-dimension and dealbreaker signals. It never reads
another engine's output.

* **Hard dimensions in code:** salary (currency and period normalization, and
  **no currency conversion**: a different or unstated currency is ``unknown``),
  work mode, employment type, location and relocation.
* **Soft dimensions from the LLM:** only those the user answered. A ``match`` or
  ``conflict`` without valid evidence is downgraded to ``unknown``, so missing
  information is never inferred.
* **Score** = weighted share of matches over **known** dimensions only. Weights:
  salary/work mode/role intent 2, location/employment type 1.5, others 1, plus a
  boost from the user's value priorities (rank 1 +1.0 … rank 5 +0.2).
* **Confidence** = share of assessed dimensions that are known
  (≥ 0.7 high, ≥ 0.4 medium, otherwise low).
* **Dealbreakers:** ``triggered`` (evidence), ``possible``, ``clear`` or ``unknown``.
"""

# pylint: disable=line-too-long
# (user-facing dimension statements read better unbroken; see pyproject ruff ignores)

# Native imports
from dataclasses import asdict, dataclass, field
from typing import Any, Optional

# Other files imports
from src.models.llm.engine_schemas import AlignmentSignals

"""VARIABLES-----------------------------------------------------------"""
ALIGNMENT_ENGINE_VERSION = "alignment-1.0"
AD_EVIDENCE_ID = "ev_0"
LABELS = {
    "salary": "Salary",
    "work_mode": "Work mode",
    "employment_type": "Employment type",
    "location": "Location",
    "company_size": "Company size",
    "company_stage": "Company stage",
    "culture": "Culture",
    "management_style": "Management style",
    "team_structure": "Team structure",
    "hierarchy": "Hierarchy",
    "methodologies": "Ways of working",
    "working_hours": "Working hours",
    "overtime": "Overtime",
    "benefits": "Benefits",
    "career_development": "Career development",
    "role_intent": "Role vs. your goals",
}
DEALBREAKER_LABELS = {
    "unpaid_overtime": "Unpaid overtime",
    "salary_below_minimum": "Salary below your minimum",
    "unclear_responsibilities": "Unclear responsibilities",
    "poor_management": "Poor management",
    "high_turnover": "Excessive employee turnover",
    "unethical_practices": "Unethical business practices",
    "no_remote_flexibility": "No remote flexibility",
    "no_salary_transparency": "No salary transparency",
}
BASE_WEIGHT = {
    "salary": 2.0,
    "work_mode": 2.0,
    "role_intent": 2.0,
    "location": 1.5,
    "employment_type": 1.5,
}
VALUE_DIMENSIONS = {
    "work_life_balance": ("working_hours", "overtime"),
    "autonomy": ("management_style", "hierarchy"),
    "mentorship": ("management_style", "career_development"),
    "career_development": ("career_development",),
    "stability": ("company_stage",),
    "innovation": ("culture",),
    "low_bureaucracy": ("hierarchy",),
    "teamwork": ("team_structure",),
    "transparent_communication": ("culture",),
    "inclusion": ("culture",),
}
RANK_BOOST = (1.0, 0.8, 0.6, 0.4, 0.2)
# Preference field → soft dimension assessed by the LLM
SOFT_FROM_PREFERENCE = {
    "company_sizes": "company_size",
    "company_stages": "company_stage",
    "culture": "culture",
    "management_style": "management_style",
    "team_structure": "team_structure",
    "hierarchy": "hierarchy",
    "methodologies": "methodologies",
    "working_hours": "working_hours",
    "overtime": "overtime",
    "benefits": "benefits",
}
CODE_DEALBREAKERS = ("salary_below_minimum", "no_remote_flexibility", "no_salary_transparency")
TO_ANNUAL = {
    "annual": 1,
    "annual_gross": 1,
    "year": 1,
    "monthly": 12,
    "monthly_gross": 12,
    "month": 12,
    "hourly": 2080,
    "hour": 2080,
    "daily": 220,
    "day": 220,
}


@dataclass
class AlignmentAssessment:  # pylint: disable=too-many-instance-attributes
    """Alignment Engine output (stored in ``alignment_assessments``)."""

    status: str
    alignment_score: Optional[int] = None
    confidence: Optional[str] = None
    dimensions: list[dict[str, Any]] = field(default_factory=list)
    matches: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    unknowns: list[str] = field(default_factory=list)
    dealbreakers: list[dict[str, Any]] = field(default_factory=list)
    explanation: str = ""
    version: str = ALIGNMENT_ENGINE_VERSION

    def to_dict(self) -> dict[str, Any]:
        """JSON-ready dict."""
        return asdict(self)


def _dimension(dimension: str, status: str, detail: str, evidence_ids=None) -> dict[str, Any]:
    return {
        "dimension": dimension,
        "label": LABELS[dimension],
        "status": status,
        "detail": detail,
        "evidence_ids": list(evidence_ids or []),
    }


def _money(value: float, currency: str) -> str:
    return f"{value:,.0f} {currency}"


def _job_salary(normalized: dict, extracted: dict) -> Optional[dict[str, Any]]:
    """Return ``{amount, currency, period}`` (the top of the advertised range) or None."""
    salary = normalized.get("salary")
    if isinstance(salary, dict) and (salary.get("maximum") or salary.get("minimum")):
        return {
            "amount": salary.get("maximum") or salary.get("minimum"),
            "currency": salary.get("currency"),
            "period": salary.get("period") or "unknown",
        }
    salary = extracted.get("salary")
    if isinstance(salary, dict):
        amount = salary.get("max") or salary.get("value") or salary.get("min")
        if isinstance(amount, (int, float)) and amount > 0:
            return {
                "amount": amount,
                "currency": salary.get("currency"),
                "period": str(salary.get("unit") or "unknown").lower(),
            }
    return None


def _salary(pref: dict, job: Optional[dict]) -> tuple[dict, Optional[str]]:  # pylint: disable=too-many-return-statements
    """Salary dimension and, if any, the triggered salary dealbreaker id."""
    currency = pref.get("currency") or "EUR"
    period = pref.get("period") or "annual_gross"
    minimum, preferred = pref.get("minimum"), pref.get("preferred")
    if job is None:
        return _dimension("salary", "unknown", "The advertisement doesn't state a salary."), None
    if not job.get("currency"):
        return _dimension(
            "salary", "unknown", "The salary's currency isn't stated, so it can't be compared."
        ), None
    if str(job["currency"]).upper() != currency.upper():
        return _dimension(
            "salary",
            "unknown",
            f"The salary is in {job['currency']} and yours is in {currency}; WorthJob doesn't convert currencies.",
        ), None
    job_factor, pref_factor = TO_ANNUAL.get(job["period"]), TO_ANNUAL.get(period)
    if job_factor is None or pref_factor is None:
        return _dimension(
            "salary", "unknown", "The pay period isn't stated, so the salary can't be compared."
        ), None
    top = float(job["amount"]) * job_factor
    note = (
        " (assumes full-time hours)" if job["period"] in ("hourly", "hour", "daily", "day") else ""
    )
    if minimum is not None and top < float(minimum) * pref_factor:
        return _dimension(
            "salary",
            "conflict",
            f"The advertised maximum ({_money(top, currency)} per year{note}) is below your minimum "
            f"({_money(float(minimum) * pref_factor, currency)} per year).",
            [AD_EVIDENCE_ID],
        ), "salary_below_minimum"
    if preferred is not None and top < float(preferred) * pref_factor:
        return _dimension(
            "salary",
            "match",
            f"The salary reaches your minimum but not your preferred level ({_money(top, currency)} per year{note}).",
            [AD_EVIDENCE_ID],
        ), None
    return _dimension(
        "salary",
        "match",
        f"The salary ({_money(top, currency)} per year{note}) meets your expectations.",
        [AD_EVIDENCE_ID],
    ), None


def _location(prefs: dict, job_location: Optional[str], job_mode: str) -> Optional[dict]:  # pylint: disable=too-many-return-statements
    locations, relocation = prefs.get("locations") or [], prefs.get("relocation")
    if not locations and not relocation:
        return None
    if job_mode == "remote":
        return _dimension("location", "match", "The role is remote.", [AD_EVIDENCE_ID])
    if not job_location:
        return _dimension("location", "unknown", "The advertisement doesn't state a location.")
    if any(place.lower() in job_location.lower() for place in locations):
        return _dimension(
            "location",
            "match",
            f"{job_location} is one of your preferred locations.",
            [AD_EVIDENCE_ID],
        )
    if relocation == "yes":
        return _dimension(
            "location",
            "match",
            f"{job_location} would mean relocating, which you're open to.",
            [AD_EVIDENCE_ID],
        )
    if relocation == "no":
        return _dimension(
            "location",
            "conflict",
            f"{job_location} isn't in your preferred locations and you don't want to relocate.",
            [AD_EVIDENCE_ID],
        )
    return _dimension(
        "location",
        "unknown",
        f"{job_location} would mean relocating; you said maybe.",
        [AD_EVIDENCE_ID],
    )


def without_any(preferences: dict) -> dict:
    """
    Treat the questionnaire's exclusive "Any" option as no preference.

    Parameters:
        preferences: Questionnaire answers.

    Returns:
        A copy where "any" is removed from lists, single answers of "any" become None, and
        relocation "any" (doesn't mind) becomes "yes".
    """
    out = {}
    for key, value in preferences.items():
        if isinstance(value, list):
            out[key] = [v for v in value if v != "any"]
        elif value == "any":
            out[key] = "yes" if key == "relocation" else None
        else:
            out[key] = value
    return out


def dimensions_to_assess(preferences: dict, career_intent: str) -> list[str]:
    """Soft dimensions the LLM should judge (only those the user answered)."""
    preferences = without_any(preferences)
    out = []
    for key, dimension in SOFT_FROM_PREFERENCE.items():
        value = preferences.get(key)
        if value and value != ["no_preference"] and value != "no_preference":
            out.append(dimension)
    if {"career_development", "mentorship"} & set(preferences.get("values") or []):
        out.append("career_development")
    if career_intent.strip():
        out.append("role_intent")
    return list(dict.fromkeys(out))


def llm_dealbreakers(preferences: dict) -> list[str]:
    """Selected dealbreakers that need the LLM's judgement."""
    return [d for d in preferences.get("dealbreakers") or [] if d not in CODE_DEALBREAKERS]


def _weights(preferences: dict) -> dict[str, float]:
    weights: dict[str, float] = {}
    for rank, value in enumerate((preferences.get("values") or [])[:5]):
        for dimension in VALUE_DIMENSIONS.get(value, ()):
            weights[dimension] = weights.get(dimension, 0.0) + RANK_BOOST[rank]
    return weights


def assess_alignment(  # pylint: disable=too-many-locals,too-many-branches,too-many-statements
    *,
    normalized: dict[str, Any],
    extracted: dict[str, Any],
    preferences_snapshot: Optional[dict[str, Any]],
    career_direction: Optional[str],
    signals: Optional[AlignmentSignals],
    evidence_ids: set[str],
) -> AlignmentAssessment:
    """
    Compute the alignment assessment.

    Parameters:
        normalized (dict): ``analysis.normalized_job``.
        extracted (dict): ``investigations.extracted_job`` (salary fallback).
        preferences_snapshot (dict | None): ``{version, data, career_goals}``.
        career_direction (str | None): From the candidate profile snapshot, if any.
        signals (AlignmentSignals | None): LLM output (None when unavailable).
        evidence_ids (set[str]): Valid evidence ids for this investigation.

    Returns:
        AlignmentAssessment: Status, score, confidence, dimensions and dealbreakers.
    """
    if not preferences_snapshot or not preferences_snapshot.get("data"):
        return AlignmentAssessment(
            status="unavailable",
            explanation="Answer the preferences questionnaire to see how well this job matches what you want.",
        )
    prefs = without_any(preferences_snapshot["data"])
    dims: list[dict[str, Any]] = []
    triggered_code: set[str] = set()

    job_mode = normalized.get("work_mode") or "unknown"
    if job_mode == "unknown" and extracted.get("work_mode") in ("remote", "hybrid", "onsite"):
        job_mode = extracted["work_mode"]
    job_salary = _job_salary(normalized, extracted)

    if isinstance(prefs.get("salary"), dict) and (
        prefs["salary"].get("minimum") or prefs["salary"].get("preferred")
    ):
        dim, triggered = _salary(prefs["salary"], job_salary)
        dims.append(dim)
        if triggered:
            triggered_code.add(triggered)
    if prefs.get("work_modes"):
        if job_mode == "unknown":
            dims.append(
                _dimension(
                    "work_mode",
                    "unknown",
                    "The advertisement doesn't say whether the role is remote, hybrid or onsite.",
                )
            )
        elif job_mode in prefs["work_modes"]:
            dims.append(
                _dimension(
                    "work_mode",
                    "match",
                    f"The role is {job_mode}, which you accept.",
                    [AD_EVIDENCE_ID],
                )
            )
        else:
            dims.append(
                _dimension(
                    "work_mode",
                    "conflict",
                    f"The role is {job_mode}; you prefer {', '.join(prefs['work_modes'])}.",
                    [AD_EVIDENCE_ID],
                )
            )
    if prefs.get("employment_types"):
        job_type = normalized.get("employment_type") or "unknown"
        if job_type == "unknown":
            dims.append(
                _dimension("employment_type", "unknown", "The employment type isn't stated.")
            )
        elif job_type in prefs["employment_types"]:
            dims.append(
                _dimension(
                    "employment_type",
                    "match",
                    f"The role is {job_type.replace('_', '-')}, as you want.",
                    [AD_EVIDENCE_ID],
                )
            )
        else:
            dims.append(
                _dimension(
                    "employment_type",
                    "conflict",
                    f"The role is {job_type.replace('_', '-')}, which isn't one of your choices.",
                    [AD_EVIDENCE_ID],
                )
            )
    location = _location(prefs, normalized.get("location") or extracted.get("location"), job_mode)
    if location:
        dims.append(location)

    intent = " ".join(filter(None, [career_direction, preferences_snapshot.get("career_goals")]))
    by_dimension = {s.dimension: s for s in (signals.dimensions if signals else [])}
    for dimension in dimensions_to_assess(prefs, intent):
        signal = by_dimension.get(dimension)
        valid = [e for e in (signal.evidence_ids if signal else []) if e in evidence_ids]
        if signal is None:
            dims.append(_dimension(dimension, "unknown", "Not enough information to judge."))
        elif signal.status != "unknown" and not valid:
            dims.append(
                _dimension(
                    dimension, "unknown", "No evidence was found for this; it isn't inferred."
                )
            )
        else:
            dims.append(_dimension(dimension, signal.status, signal.detail, valid))

    # Dealbreakers
    selected = prefs.get("dealbreakers") or []
    llm_breakers = {d.id: d for d in (signals.dealbreakers if signals else [])}
    dealbreakers = []
    for dealbreaker in selected:
        entry = {
            "id": dealbreaker,
            "label": DEALBREAKER_LABELS.get(dealbreaker, dealbreaker),
            "evidence_ids": [],
        }
        if dealbreaker == "salary_below_minimum":
            if "salary_below_minimum" in triggered_code:
                entry.update(
                    status="triggered",
                    detail="The advertised salary is below your minimum.",
                    evidence_ids=[AD_EVIDENCE_ID],
                )
            elif job_salary is None:
                entry.update(status="unknown", detail="No salary is stated.")
            else:
                entry.update(
                    status="clear", detail="The advertised salary isn't below your minimum."
                )
        elif dealbreaker == "no_salary_transparency":
            if job_salary is None:
                entry.update(
                    status="triggered",
                    detail="The advertisement doesn't state a salary.",
                    evidence_ids=[AD_EVIDENCE_ID],
                )
            else:
                entry.update(status="clear", detail="A salary is stated.")
        elif dealbreaker == "no_remote_flexibility":
            accepts_onsite = "onsite" in (prefs.get("work_modes") or [])
            if job_mode == "unknown":
                entry.update(status="unknown", detail="The work mode isn't stated.")
            elif job_mode == "onsite" and not accepts_onsite:
                entry.update(
                    status="triggered",
                    detail="The role is onsite only.",
                    evidence_ids=[AD_EVIDENCE_ID],
                )
            else:
                entry.update(status="clear", detail=f"The role is {job_mode}.")
        else:
            signal = llm_breakers.get(dealbreaker)
            valid = [e for e in (signal.evidence_ids if signal else []) if e in evidence_ids]
            if signal is None:
                if dealbreaker == "unclear_responsibilities" and not normalized.get(
                    "responsibilities"
                ):
                    entry.update(
                        status="possible",
                        detail="The advertisement lists few or no concrete responsibilities.",
                    )
                else:
                    entry.update(status="unknown", detail="No information.")
            elif signal.status == "triggered" and not valid:
                entry.update(status="possible", detail=signal.detail)
            else:
                entry.update(status=signal.status, detail=signal.detail, evidence_ids=valid)
        dealbreakers.append(entry)

    # Score over known dimensions only
    boosts = _weights(prefs)
    known = [d for d in dims if d["status"] != "unknown"]
    for d in dims:
        d["weight"] = round(
            BASE_WEIGHT.get(d["dimension"], 1.0) + boosts.get(d["dimension"], 0.0), 2
        )
    total = sum(d["weight"] for d in known)
    score = (
        round(100 * sum(d["weight"] for d in known if d["status"] == "match") / total)
        if total
        else None
    )
    share = len(known) / len(dims) if dims else 0.0
    confidence = ("high" if share >= 0.7 else "medium" if share >= 0.4 else "low") if dims else None

    matches = [f"{d['label']}: {d['detail']}" for d in dims if d["status"] == "match"]
    conflicts = [f"{d['label']}: {d['detail']}" for d in dims if d["status"] == "conflict"]
    unknowns = [f"{d['label']}: {d['detail']}" for d in dims if d["status"] == "unknown"]
    triggered = [d["label"] for d in dealbreakers if d["status"] == "triggered"]
    if not dims:
        explanation = (
            "Your answered preferences don't cover anything this advertisement can be compared on."
        )
    elif score is None:
        explanation = "None of your preferences could be checked against this advertisement; they're all unknown."
    else:
        explanation = (
            f"{len(matches)} of {len(known)} checked preferences match"
            f" ({len(dims) - len(known)} unknown, not counted)."
        )
    if triggered:
        explanation += f" Dealbreaker triggered: {', '.join(triggered)}."

    return AlignmentAssessment(
        status="available" if score is not None else "limited",
        alignment_score=score,
        confidence=confidence,
        dimensions=dims,
        matches=matches,
        conflicts=conflicts,
        unknowns=unknowns,
        dealbreakers=dealbreakers,
        explanation=explanation,
    )
