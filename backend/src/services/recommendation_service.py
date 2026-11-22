"""
#############################################################################
### Recommendation service file
###
### @file recommendation_service.py
### @author WorthJob team
### @date 2026
#############################################################################

The only component that combines the three engines (PRD §10, plan §4.4).
Pure and deterministic; weights and thresholds come from ``config_file.json``
(``scoring``).

1. **Overall score** = Trust 40 % + Fit 35 % + Alignment 25 %. Engines without a
   score (no CV, no preferences, nothing comparable) are left out, and the
   weights are renormalized across the rest.
2. **Label** from thresholds: Strong Opportunity ≥ 80 · Worth Considering ≥ 65 ·
   Proceed With Caution ≥ 50 · Low Priority below.
3. **Gates and caps**, in order:

   * **Safety gate:** any critical trust flag, or trust < 25 → **Do Not Apply**,
     whatever the other scores are.
   * A **triggered dealbreaker** caps the label at Low Priority.
   * A high-severity trust concern, or **low overall confidence**, caps it at
     Proceed With Caution.

4. **Confidence** = the lowest confidence of the engines used, lowered one
   level for each of Fit or Alignment that couldn't be used.
"""

# Native imports
from dataclasses import asdict, dataclass, field
from typing import Any, Optional

# Other files imports
from src.core_specs.configuration.config_loader import config_loader

"""VARIABLES-----------------------------------------------------------"""
RECOMMENDATION_VERSION = "recommendation-1.0"
LABEL_RANK = {
    "do_not_apply": 0,
    "low_priority": 1,
    "proceed_with_caution": 2,
    "worth_considering": 3,
    "strong_opportunity": 4,
}
LABEL_TEXT = {
    "do_not_apply": "Do Not Apply",
    "low_priority": "Low Priority",
    "proceed_with_caution": "Proceed With Caution",
    "worth_considering": "Worth Considering",
    "strong_opportunity": "Strong Opportunity",
}
CONFIDENCE_RANK = {"low": 0, "medium": 1, "high": 2}
CONFIDENCE_BY_RANK = {rank: name for name, rank in CONFIDENCE_RANK.items()}


@dataclass
class EngineSummary:
    """What the recommendation needs from one engine."""

    name: str
    score: Optional[int]
    confidence: Optional[str]
    status: str = "available"


@dataclass
class Recommendation:  # pylint: disable=too-many-instance-attributes
    """The combined recommendation."""

    label: str
    overall_score: Optional[float]
    confidence: str
    weights_used: dict[str, float]
    engines_used: list[str]
    gates: list[str] = field(default_factory=list)
    explanation: str = ""
    key_positives: list[str] = field(default_factory=list)
    key_concerns: list[str] = field(default_factory=list)
    version: str = RECOMMENDATION_VERSION

    def to_dict(self) -> dict[str, Any]:
        """JSON-ready dict."""
        return asdict(self)


def _cap(label: str, maximum: str) -> str:
    return label if LABEL_RANK[label] <= LABEL_RANK[maximum] else maximum


def _threshold_label(score: float) -> str:
    t = config_loader["scoring"]["label_thresholds"]
    if score >= t["strong_opportunity"]:
        return "strong_opportunity"
    if score >= t["worth_considering"]:
        return "worth_considering"
    if score >= t["proceed_with_caution"]:
        return "proceed_with_caution"
    return "low_priority"


def recommend(  # pylint: disable=too-many-arguments,too-many-locals
    *,
    trust: EngineSummary,
    fit: EngineSummary,
    alignment: EngineSummary,
    critical_flags: list[str],
    high_trust_concern: bool,
    triggered_dealbreakers: list[str],
    positives: Optional[list[str]] = None,
    concerns: Optional[list[str]] = None,
    excluded: Optional[set[str]] = None,
) -> Recommendation:
    """
    Combine the engines into one label.

    Parameters:
        trust, fit, alignment (EngineSummary): Scores and confidence (score None = unusable).
        critical_flags (list[str]): Evidence-backed critical trust statements.
        high_trust_concern (bool): Any high or critical trust risk finding.
        triggered_dealbreakers (list[str]): Labels of triggered dealbreakers.
        positives, concerns (list[str] | None): Candidate statements for key positives/concerns.

    Returns:
        Recommendation: Label, score, confidence, weights, gates and explanation.
    """
    cfg = config_loader["scoring"]
    base = cfg["recommendation_weights"]
    engines = [e for e in (trust, fit, alignment) if e.score is not None]
    total = sum(base[e.name] for e in engines)
    weights = {e.name: round(base[e.name] / total, 4) for e in engines} if total else {}
    overall = round(sum(weights[e.name] * e.score for e in engines), 1) if engines else None

    excluded = excluded or set()
    # Engines left out by the user's plan aren't missing data: no confidence penalty
    missing = [e.name for e in (fit, alignment) if e.score is None and e.name not in excluded]
    levels = [CONFIDENCE_RANK.get(e.confidence or "low", 0) for e in engines] or [0]
    confidence = CONFIDENCE_BY_RANK[max(0, min(levels) - len(missing))]

    gates: list[str] = []
    label = _threshold_label(overall) if overall is not None else "proceed_with_caution"
    if critical_flags:
        label = "do_not_apply"
        gates.append("safety_gate_critical_flag")
    elif (
        trust.score is not None
        and trust.score < cfg["label_thresholds"]["do_not_apply_below_trust"]
    ):
        label = "do_not_apply"
        gates.append("safety_gate_low_trust")
    else:
        if triggered_dealbreakers and LABEL_RANK[label] > LABEL_RANK["low_priority"]:
            label = _cap(label, "low_priority")
            gates.append("dealbreaker_cap")
        if high_trust_concern and LABEL_RANK[label] > LABEL_RANK["proceed_with_caution"]:
            label = _cap(label, "proceed_with_caution")
            gates.append("trust_concern_cap")
        if confidence == "low" and LABEL_RANK[label] > LABEL_RANK["proceed_with_caution"]:
            label = _cap(label, "proceed_with_caution")
            gates.append("low_confidence_cap")

    names = {"trust": "Trust", "fit": "Fit", "alignment": "Alignment"}
    parts = [f"{names[e.name]} {e.score}" for e in engines]
    explanation = (
        f"{LABEL_TEXT[label]}: overall {overall:.0f}/100 ({', '.join(parts)})."
        if overall is not None
        else f"{LABEL_TEXT[label]}."
    )
    reasons = {
        "safety_gate_critical_flag": "A critical warning sign overrides every other score: "
        + " ".join(critical_flags[:2]),
        "safety_gate_low_trust": "Trust is too low to recommend applying, whatever else scores.",
        "dealbreaker_cap": f"Dealbreaker triggered: {', '.join(triggered_dealbreakers)}.",
        "trust_concern_cap": "A serious trust concern limits the recommendation.",
        "low_confidence_cap": "There's too little evidence to recommend more strongly.",
    }
    explanation = " ".join([explanation] + [reasons[g] for g in gates])
    if excluded:
        explanation += (
            " Based on Trust only (Free plan): Candidate Fit and Personal Alignment"
            " are included in Plus and Pro."
        )
    if missing:
        explanation += (
            " Not included: "
            + " and ".join(
                {
                    "fit": "Candidate Fit (no usable CV profile)",
                    "alignment": "Personal Alignment (no usable preferences)",
                }[m]
                for m in missing
            )
            + "; the weights were rebalanced and confidence lowered."
        )

    return Recommendation(
        label=label,
        overall_score=overall,
        confidence=confidence,
        weights_used=weights,
        engines_used=[e.name for e in engines],
        gates=gates,
        explanation=explanation,
        key_positives=list(dict.fromkeys(positives or []))[:5],
        key_concerns=list(dict.fromkeys((critical_flags or []) + (concerns or [])))[:5],
    )
