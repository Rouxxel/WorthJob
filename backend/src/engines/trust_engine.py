"""
#############################################################################
### Trust Engine file
###
### @file trust_engine.py
### @author WorthJob team
### @date 2026
#############################################################################

Deterministic Trust Engine (PRD §6.1, §10.2, §11.3; plan Phase 5, ADR-009).

Inputs are the investigation's extracted job, AI normalization, validated AI
findings and stored evidence. **The LLM only identifies signals; this module
calculates every score.** Formulas, weights and guardrails are documented in
``documentation/SCORING_METHODOLOGY.md`` and configured in ``config_file.json``
(``scoring``).

* ``scam_risk`` and ``ghost_job_risk``: 0–100, higher means more risk.
* ``transparency``: 0–100, higher is better.
* ``trust_score = w_s·(100 − scam) + w_g·(100 − ghost) + w_t·transparency``.

Guardrails (PRD §6.1, unit-tested):

1. Listing age alone can raise ghost risk to medium at most.
2. Missing from the careers page counts only if a careers page was found, and
   never as evidence of fraud (it's a ghost signal, not a scam signal).
3. Company existence raises transparency but does not lower ghost risk or
   confirm the vacancy.
4. Critical flags always cite evidence (``ev_0`` is the advertisement itself).
"""

# pylint: disable=line-too-long,too-many-positional-arguments
# (signal catalogue: long patterns and statements read better unbroken; see pyproject ruff ignores)

# Native imports
import re
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from typing import Any, Optional
from urllib.parse import urlsplit

# Other files imports
from src.core_specs.configuration.config_loader import config_loader

"""VARIABLES-----------------------------------------------------------"""
TRUST_ENGINE_VERSION = "trust-1.0"
AD_EVIDENCE_ID = "ev_0"
FREE_MAIL = (
    "gmail.com",
    "googlemail.com",
    "yahoo.com",
    "outlook.com",
    "hotmail.com",
    "live.com",
    "aol.com",
    "icloud.com",
    "proton.me",
    "protonmail.com",
    "gmx.com",
    "mail.ru",
)

# Deterministic ad-text detectors: (signal, category, severity, pattern, statement)
TEXT_SIGNALS: tuple[tuple[str, str, str, re.Pattern, str], ...] = (
    (
        "upfront_payment_request",
        "scam",
        "critical",
        re.compile(
            r"\b(registration|application|training|processing|onboarding|placement|starter[- ]kit|equipment)\s+(fee|deposit|cost|payment)s?\b"
            r"|\bpay\s+(a\s+|the\s+|an\s+)?(small\s+)?(fee|deposit)\b"
            r"|\b(pay|purchase|buy)\s+(for\s+)?(your\s+)?(own\s+)?(training|starter kit|equipment|materials)\b"
            r"|\b(gift\s?cards?|western union|moneygram)\b",
            re.IGNORECASE,
        ),
        "The advertisement asks candidates to pay money (a fee, deposit or purchase) to apply or start.",
    ),
    (
        "sensitive_data_request",
        "scam",
        "high",
        re.compile(
            r"\b(bank\s+(account|details)|social security( number)?|\bssn\b|passport\s+(copy|scan|number)|national\s+id\s+(copy|number)|credit\s+card)\b",
            re.IGNORECASE,
        ),
        "The advertisement asks for sensitive personal or financial data (bank, ID or card details).",
    ),
    (
        "messaging_app_only_contact",
        "scam",
        "high",
        re.compile(
            r"\b(contact|message|text|reach|apply)\b[^.\n]{0,60}\b(whatsapp|telegram|signal app|wechat)\b"
            r"|\b(whatsapp|telegram)\b[^.\n]{0,40}\b(only|to apply|for (an )?interview)\b",
            re.IGNORECASE,
        ),
        "Contact or applications are routed through a messaging app instead of an official channel.",
    ),
    (
        "no_interview_hiring",
        "scam",
        "medium",
        re.compile(
            r"\b(no interview(s)? (needed|required)?|hired (immediately|on the spot|instantly)|instant hire)\b",
            re.IGNORECASE,
        ),
        "The advertisement promises hiring without an interview or selection process.",
    ),
    (
        "unrealistic_pay",
        "scam",
        "medium",
        re.compile(
            r"\b(earn|make)\s+(up to\s+)?[$€£]\s?\d{3,}[\d,]*\s*(per|a|/)\s*(day|hour)\b"
            r"|\b(guaranteed|easy)\s+(income|money|earnings)\b",
            re.IGNORECASE,
        ),
        "The pay or promises look unrealistic for the role described.",
    ),
)
_EMAIL = re.compile(r"\b[A-Z0-9._%+-]+@([A-Z0-9.-]+\.[A-Z]{2,})\b", re.IGNORECASE)


@dataclass
class TrustAssessment:  # pylint: disable=too-many-instance-attributes
    """Trust Engine output (stored in ``risk_reports``)."""

    scam_risk: int
    ghost_job_risk: int
    transparency: int
    trust_score: int
    confidence: str
    critical_flags: list[dict[str, Any]] = field(default_factory=list)
    findings: list[dict[str, Any]] = field(default_factory=list)
    verification_steps: list[str] = field(default_factory=list)
    has_high_concern: bool = False
    weights: dict[str, float] = field(default_factory=dict)
    version: str = TRUST_ENGINE_VERSION

    def to_dict(self) -> dict[str, Any]:
        """JSON-ready dict."""
        return asdict(self)


def band(score: int, higher_is_worse: bool = True) -> str:
    """``low`` / ``medium`` / ``high`` band for a 0–100 score."""
    bands = config_loader["scoring"]["risk_bands"]
    value = score if higher_is_worse else 100 - score
    if value >= bands["high"]:
        return "high"
    return "medium" if value >= bands["medium"] else "low"


def _domain(url: Optional[str]) -> str:
    if not url:
        return ""
    host = (urlsplit(url if "//" in url else f"https://{url}").hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def _parse_date(value: Any) -> Optional[date]:
    if not value:
        return None
    text = str(value).strip()[:25]
    for candidate in (text, text[:10]):
        try:
            parsed = datetime.fromisoformat(candidate.replace("Z", "+00:00"))
            return parsed.date()
        except ValueError:
            continue
    return None


def _finding(
    signal,
    category,
    statement,
    *,
    type_="verified_fact",
    direction="risk",
    severity="medium",
    confidence="high",
    evidence_ids=None,
    why=None,
) -> dict[str, Any]:
    return {
        "id": f"t_{signal}",
        "category": category,
        "signal": signal,
        "statement": statement,
        "type": type_,
        "direction": direction,
        "severity": severity,
        "confidence": confidence,
        "evidence_ids": list(evidence_ids or []),
        "why_it_matters": why,
    }


def _text_signals(text: str, official_domain: str) -> list[dict[str, Any]]:
    findings = []
    for signal, category, severity, pattern, statement in TEXT_SIGNALS:
        if pattern.search(text):
            findings.append(
                _finding(
                    signal, category, statement, severity=severity, evidence_ids=[AD_EVIDENCE_ID]
                )
            )
    domains = {match.group(1).lower() for match in _EMAIL.finditer(text)}
    free = sorted(d for d in domains if d in FREE_MAIL)
    if free:
        findings.append(
            _finding(
                "personal_email_contact",
                "scam",
                f"The contact email uses a free personal mail service ({', '.join(free)}) instead of a company domain.",
                severity="high",
                evidence_ids=[AD_EVIDENCE_ID],
            )
        )
    elif (
        official_domain
        and domains
        and all(not (d == official_domain or d.endswith("." + official_domain)) for d in domains)
    ):
        findings.append(
            _finding(
                "contact_domain_mismatch",
                "scam",
                f"The contact email domain ({', '.join(sorted(domains))}) doesn't match the company's website ({official_domain}).",
                severity="medium",
                confidence="medium",
                evidence_ids=[AD_EVIDENCE_ID],
            )
        )
    return findings


def assess_trust(  # pylint: disable=too-many-locals,too-many-branches,too-many-statements
    *,
    extracted: dict[str, Any],
    normalized: dict[str, Any],
    evidence_analysis: dict[str, Any],
    evidence: list[dict[str, Any]],
    research_coverage: str,
    today: Optional[date] = None,
) -> TrustAssessment:
    """
    Compute the trust assessment.

    Parameters:
        extracted (dict): ``investigations.extracted_job``.
        normalized (dict): ``analysis.normalized_job``.
        evidence_analysis (dict): ``analysis.evidence_analysis`` (validated findings).
        evidence (list[dict]): Stored evidence with ``id``, ``source_type``, ``url``.
        research_coverage (str): ``full`` / ``partial`` / ``none``.
        today (date | None): Injectable clock for tests.

    Returns:
        TrustAssessment: Scores, confidence, flags, findings and verification steps.
    """
    cfg = config_loader["scoring"]
    points = cfg["finding_points"]
    today = today or datetime.now(UTC).date()
    text = f"{extracted.get('description_text') or ''}\n{' '.join(normalized.get('contact_channels') or [])}"
    by_type = {item.get("source_type") for item in evidence}
    official_items = [
        item for item in evidence if item.get("source_type") in ("official_site", "careers_page")
    ]
    careers_found = "careers_page" in by_type
    official_domain = _domain(normalized.get("company_website")) or (
        _domain(official_items[0]["url"]) if official_items else ""
    )
    identity = evidence_analysis.get("company_identity_confirmed", "unknown")
    vacancy = evidence_analysis.get("vacancy_on_official_site", "not_checked")
    ai_findings = [dict(f) for f in evidence_analysis.get("findings") or []]

    findings = _text_signals(text, official_domain)
    seen = {f["signal"] for f in findings}
    findings += [f for f in ai_findings if f.get("signal") not in seen]

    # --- Scam risk -------------------------------------------------------------------
    scam = 10 if research_coverage == "none" else 5
    for f in findings:
        if f["category"] == "scam" and f["direction"] == "risk":
            scam += points[f["severity"]]
        elif f["category"] == "scam" and f["direction"] == "reassurance":
            scam -= points[f["severity"]] // 2
    scam = max(0, min(100, scam))

    # --- Ghost-job risk ----------------------------------------------------------------
    ghost_other = 10
    age_points = 0
    posted, valid_through = (
        _parse_date(extracted.get("date_posted")),
        _parse_date(extracted.get("valid_through")),
    )
    if posted:
        age = (today - posted).days
        if age >= cfg["listing_age_days"]["old"]:
            age_points = 30
        elif age >= cfg["listing_age_days"]["stale"]:
            age_points = 15
        if age_points:
            findings.append(
                _finding(
                    "listing_age",
                    "ghost_job",
                    f"The listing was posted {age} days ago ({posted.isoformat()}).",
                    severity="medium" if age_points >= 30 else "low",
                    evidence_ids=[AD_EVIDENCE_ID],
                    why="Old listings are more often filled, paused or kept open without active hiring.",
                )
            )
    if valid_through and valid_through < today:
        ghost_other += 35
        findings.append(
            _finding(
                "listing_expired",
                "ghost_job",
                f"The listing's closing date ({valid_through.isoformat()}) has already passed.",
                severity="high",
                evidence_ids=[AD_EVIDENCE_ID],
            )
        )
    if posted and valid_through and valid_through < posted:
        ghost_other += 15
        findings.append(
            _finding(
                "conflicting_dates",
                "ghost_job",
                "The closing date is earlier than the posting date.",
                severity="medium",
                evidence_ids=[AD_EVIDENCE_ID],
            )
        )
    if vacancy == "no" and careers_found:
        ghost_other += 20
        careers_ids = [item["id"] for item in evidence if item.get("source_type") == "careers_page"]
        findings.append(
            _finding(
                "missing_from_careers_page",
                "ghost_job",
                "The vacancy wasn't found on the company's careers page.",
                type_="ai_interpretation",
                severity="medium",
                confidence="medium",
                evidence_ids=careers_ids,
                why="This can mean the role is filled or not actively recruited; it isn't evidence of fraud.",
            )
        )
    elif vacancy == "yes":
        ghost_other -= 15
    for f in ai_findings:
        if f["category"] == "ghost_job" and f["direction"] == "risk":
            ghost_other += points[f["severity"]]
    # Guardrail 1: age alone can raise ghost risk to medium at most
    ghost = ghost_other + age_points
    if ghost_other <= 10:
        ghost = min(ghost, cfg["listing_age_max_ghost"])
    ghost = max(0, min(100, ghost))

    # --- Transparency ----------------------------------------------------------------
    official_found = bool(official_items) or identity == "yes"
    salary = normalized.get("salary") or extracted.get("salary")
    checks = [
        (bool(normalized.get("company") or extracted.get("company")), 10),
        (official_found, 15),
        (
            len(normalized.get("responsibilities") or []) >= 3
            or len(extracted.get("description_text") or "") >= 800,
            15,
        ),
        (bool(salary), 15),
        (bool(normalized.get("location") or extracted.get("location")), 10),
        (
            (normalized.get("work_mode") or "unknown") != "unknown"
            or bool(extracted.get("work_mode")),
            10,
        ),
        (bool(normalized.get("recruitment_process")), 10),
        (vacancy == "yes", 15),
    ]
    transparency = sum(weight for ok, weight in checks if ok)
    for f in ai_findings:
        if f["category"] == "transparency" and f["direction"] == "risk":
            transparency -= points[f["severity"]] // 2
    transparency = max(0, min(100, transparency))
    if official_found:
        findings.append(
            _finding(
                "official_website_found",
                "transparency",
                f"An official company website was found{f' ({official_domain})' if official_domain else ''}.",
                direction="reassurance",
                severity="low",
                evidence_ids=[item["id"] for item in official_items][:3] or [],
                type_="verified_fact" if official_items else "ai_interpretation",
                why="This confirms the company exists, not that this vacancy is genuine.",
            )
        )

    # --- Unknowns ----------------------------------------------------------------------
    if not salary:
        findings.append(
            _finding(
                "salary_not_disclosed",
                "transparency",
                "No salary or pay range is stated.",
                type_="unknown",
                direction="neutral",
                severity="low",
                confidence="high",
            )
        )
    if vacancy in ("unknown", "not_checked"):
        findings.append(
            _finding(
                "vacancy_not_confirmed",
                "ghost_job",
                "The vacancy couldn't be confirmed on an official company source.",
                type_="unknown",
                direction="neutral",
                severity="low",
                confidence="high",
            )
        )
    if not official_found:
        findings.append(
            _finding(
                "official_website_not_found",
                "transparency",
                "No official company website could be identified.",
                type_="unknown",
                direction="neutral",
                severity="medium",
                confidence="medium",
            )
        )

    # --- Trust score, flags, confidence ----------------------------------------------------
    weights = cfg["trust_weights"]
    trust = round(
        weights["scam"] * (100 - scam)
        + weights["ghost"] * (100 - ghost)
        + weights["transparency"] * transparency
    )
    critical = [
        {"signal": f["signal"], "statement": f["statement"], "evidence_ids": f["evidence_ids"]}
        for f in findings
        if f["severity"] == "critical"
        and f["direction"] == "risk"
        and f["evidence_ids"]
        and f["confidence"] != "low"
    ]
    has_high = any(
        f["severity"] in ("high", "critical") and f["direction"] == "risk" for f in findings
    )

    coverage_points = (1 if extracted.get("source") == "fetched" else 0) + {
        "full": 1,
        "partial": 0.5,
    }.get(research_coverage, 0)
    coverage_points += (1 if official_items else 0) + (
        1 if evidence_analysis.get("available") else 0
    )
    confidence = "high" if coverage_points >= 3 else "medium" if coverage_points >= 1.5 else "low"

    return TrustAssessment(
        scam_risk=scam,
        ghost_job_risk=ghost,
        transparency=transparency,
        trust_score=max(0, min(100, trust)),
        confidence=confidence,
        critical_flags=critical,
        findings=findings,
        verification_steps=_verification_steps(
            findings, official_domain, careers_found, vacancy, posted, today
        ),
        has_high_concern=has_high,
        weights=dict(weights),
    )


def _verification_steps(
    findings, official_domain, careers_found, vacancy, posted, today
) -> list[str]:
    signals = {f["signal"] for f in findings}
    steps = []
    if "upfront_payment_request" in signals:
        steps.append(
            "Don't pay any fee or deposit: legitimate employers don't charge candidates to apply or start."
        )
    if signals & {"sensitive_data_request"}:
        steps.append(
            "Don't share bank, ID or card details before you have a signed offer from a verified employer."
        )
    if signals & {
        "personal_email_contact",
        "messaging_app_only_contact",
        "contact_domain_mismatch",
    }:
        target = f" ({official_domain})" if official_domain else ""
        steps.append(
            f"Contact the employer only through channels listed on its official website{target}."
        )
    if not official_domain:
        steps.append(
            "Find the company's official website and check that it matches the recruiter's details."
        )
    elif vacancy != "yes":
        where = (
            f"{official_domain}'s careers page"
            if careers_found
            else f"the careers section of {official_domain}"
        )
        steps.append(f"Confirm this vacancy on {where}.")
    if posted and (today - posted).days >= config_loader["scoring"]["listing_age_days"]["stale"]:
        steps.append(
            f"Ask the employer whether the role is still open (posted {(today - posted).days} days ago)."
        )
    if "salary_not_disclosed" in signals:
        steps.append("Ask for the salary range before investing time in the process.")
    return steps


def interim_label(assessment: TrustAssessment) -> str:
    """
    Trust-only recommendation label (until the Phase 8 Recommendation Engine).

    The safety gate applies: any critical flag, or trust below the configured
    floor, gives ``do_not_apply``. A high-severity concern caps the label at
    ``proceed_with_caution``.
    """
    t = config_loader["scoring"]["label_thresholds"]
    if assessment.critical_flags or assessment.trust_score < t["do_not_apply_below_trust"]:
        return "do_not_apply"
    score = assessment.trust_score
    label = (
        "strong_opportunity"
        if score >= t["strong_opportunity"]
        else "worth_considering"
        if score >= t["worth_considering"]
        else "proceed_with_caution"
        if score >= t["proceed_with_caution"]
        else "low_priority"
    )
    # A high-severity concern, or too little evidence to judge (low confidence), caps the label:
    # absence of risk signals is not proof of safety
    if (assessment.has_high_concern or assessment.confidence == "low") and label in (
        "strong_opportunity",
        "worth_considering",
    ):
        return "proceed_with_caution"
    return label
