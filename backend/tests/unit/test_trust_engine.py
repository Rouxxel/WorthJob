"""Unit tests for the Trust Engine: signals, guardrails, scores, flags, confidence and labels."""

from datetime import date

import pytest

from src.engines import trust_engine
from src.engines.trust_engine import assess_trust, band, interim_label

pytestmark = pytest.mark.unit

TODAY = date(2026, 11, 22)
LONG_TEXT = "We build reliable data pipelines for analytics teams. " * 20


def run(
    text=LONG_TEXT,
    *,
    extracted=None,
    normalized=None,
    analysis=None,
    evidence=None,
    coverage="full",
):
    ex = {"source": "fetched", "description_text": text, **(extracted or {})}
    norm = {
        "title": "Data Engineer",
        "company": "Acme",
        "work_mode": "unknown",
        **(normalized or {}),
    }
    ev = (
        evidence
        if evidence is not None
        else [{"id": "ev_0", "source_type": "job_page", "url": "https://jobs.example.com/1"}]
    )
    return assess_trust(
        extracted=ex,
        normalized=norm,
        evidence_analysis={"available": True, **(analysis or {})},
        evidence=ev,
        research_coverage=coverage,
        today=TODAY,
    )


def signals(result):
    return {f["signal"] for f in result.findings}


OFFICIAL = [
    {"id": "ev_0", "source_type": "job_page", "url": "https://jobs.example.com/1"},
    {"id": "ev_1", "source_type": "official_site", "url": "https://www.acme.example/"},
    {"id": "ev_2", "source_type": "careers_page", "url": "https://acme.example/careers"},
]


@pytest.mark.parametrize(
    ("text", "signal", "severity"),
    [
        (
            "A registration fee of $50 is required before training.",
            "upfront_payment_request",
            "critical",
        ),
        ("You must pay a small deposit for your laptop.", "upfront_payment_request", "critical"),
        ("Buy your own starter kit to begin.", "upfront_payment_request", "critical"),
        ("Pay with gift cards.", "upfront_payment_request", "critical"),
        ("Send your bank account details and passport copy.", "sensitive_data_request", "high"),
        ("Contact us on WhatsApp to apply.", "messaging_app_only_contact", "high"),
        ("No interview required, hired immediately!", "no_interview_hiring", "medium"),
        ("Earn up to $500 per day from home.", "unrealistic_pay", "medium"),
        ("Send your CV to hiring.acme@gmail.com", "personal_email_contact", "high"),
    ],
)
def test_text_signals(text, signal, severity):
    result = run(text + " " + LONG_TEXT)
    finding = next(f for f in result.findings if f["signal"] == signal)
    assert finding["severity"] == severity
    assert finding["evidence_ids"] == ["ev_0"]
    assert finding["type"] == "verified_fact"


def test_clean_ad_has_no_scam_signals():
    result = run(
        evidence=OFFICIAL,
        analysis={"vacancy_on_official_site": "yes", "company_identity_confirmed": "yes"},
    )
    assert not {s for s in signals(result) if s in {t[0] for t in trust_engine.TEXT_SIGNALS}}
    assert result.scam_risk == 5
    assert band(result.scam_risk) == "low"
    assert result.critical_flags == []


def test_upfront_fee_creates_critical_flag_with_evidence_and_do_not_apply():
    result = run("Applicants must pay a training fee of 99 EUR. " + LONG_TEXT, evidence=OFFICIAL)
    assert result.critical_flags == [
        {
            "signal": "upfront_payment_request",
            "statement": next(
                f["statement"] for f in result.findings if f["signal"] == "upfront_payment_request"
            ),
            "evidence_ids": ["ev_0"],
        }
    ]
    assert interim_label(result) == "do_not_apply"
    assert any("Don't pay any fee" in step for step in result.verification_steps)


def test_ai_critical_without_evidence_does_not_flag():
    finding = {
        "category": "scam",
        "signal": "impersonation",
        "statement": "x",
        "type": "ai_interpretation",
        "direction": "risk",
        "severity": "critical",
        "confidence": "medium",
        "evidence_ids": [],
    }
    result = run(analysis={"findings": [finding]})
    assert result.critical_flags == []
    assert result.scam_risk >= 40  # still counted as risk


def test_guardrail_listing_age_alone_caps_ghost_at_medium():
    result = run(extracted={"date_posted": "2026-01-01"})
    assert "listing_age" in signals(result)
    assert result.ghost_job_risk <= 50
    assert band(result.ghost_job_risk) != "high"


def test_expired_listing_raises_ghost_beyond_age_cap():
    result = run(extracted={"date_posted": "2026-01-01", "valid_through": "2026-03-01"})
    assert {"listing_age", "listing_expired"} <= signals(result)
    assert result.ghost_job_risk >= 65


def test_conflicting_dates():
    result = run(extracted={"date_posted": "2026-11-01", "valid_through": "2026-10-01"})
    assert "conflicting_dates" in signals(result)


def test_guardrail_missing_from_careers_counts_only_when_careers_page_found():
    without_careers = run(evidence=OFFICIAL[:2], analysis={"vacancy_on_official_site": "no"})
    with_careers = run(evidence=OFFICIAL, analysis={"vacancy_on_official_site": "no"})
    assert "missing_from_careers_page" not in signals(without_careers)
    assert "missing_from_careers_page" in signals(with_careers)
    assert with_careers.ghost_job_risk > without_careers.ghost_job_risk
    # never evidence of fraud
    assert with_careers.scam_risk == without_careers.scam_risk
    finding = next(f for f in with_careers.findings if f["signal"] == "missing_from_careers_page")
    assert finding["category"] == "ghost_job"
    assert finding["evidence_ids"] == ["ev_2"]


def test_guardrail_company_existence_raises_transparency_not_vacancy():
    unknown = run(evidence=OFFICIAL[:1])
    exists = run(evidence=OFFICIAL[:2], analysis={"company_identity_confirmed": "yes"})
    assert exists.transparency > unknown.transparency
    assert exists.ghost_job_risk == unknown.ghost_job_risk
    assert "vacancy_not_confirmed" in signals(exists)
    official = next(f for f in exists.findings if f["signal"] == "official_website_found")
    assert "not that this vacancy is genuine" in official["why_it_matters"]


def test_vacancy_confirmed_lowers_ghost_and_raises_transparency():
    confirmed = run(evidence=OFFICIAL, analysis={"vacancy_on_official_site": "yes"})
    unconfirmed = run(evidence=OFFICIAL)
    assert confirmed.ghost_job_risk < unconfirmed.ghost_job_risk
    assert confirmed.transparency > unconfirmed.transparency


def test_transparency_components():
    full = run(
        evidence=OFFICIAL,
        normalized={
            "salary": {"minimum": 50000, "currency": "EUR"},
            "location": "Berlin",
            "work_mode": "hybrid",
            "recruitment_process": "Two interviews",
        },
        analysis={"vacancy_on_official_site": "yes"},
    )
    assert full.transparency == 100
    sparse = run("Short ad.", normalized={"company": None}, evidence=OFFICIAL[:1])
    assert sparse.transparency == 0
    assert {"salary_not_disclosed", "official_website_not_found"} <= signals(sparse)


def test_contact_domain_mismatch():
    result = run(
        "Email jobs@acme-careers.example.net " + LONG_TEXT,
        normalized={"company_website": "https://acme.example"},
    )
    assert "contact_domain_mismatch" in signals(result)
    same = run(
        "Email jobs@acme.example " + LONG_TEXT,
        normalized={"company_website": "https://acme.example"},
    )
    assert "contact_domain_mismatch" not in signals(same)


def test_trust_formula_uses_configured_weights():
    result = run(evidence=OFFICIAL)
    w = result.weights
    expected = round(
        w["scam"] * (100 - result.scam_risk)
        + w["ghost"] * (100 - result.ghost_job_risk)
        + w["transparency"] * result.transparency
    )
    assert result.trust_score == expected


@pytest.mark.parametrize(
    ("kwargs", "confidence"),
    [
        ({"evidence": OFFICIAL, "coverage": "full"}, "high"),
        ({"coverage": "partial"}, "medium"),
        ({"coverage": "none", "extracted": {"source": "manual"}}, "low"),
    ],
)
def test_confidence_reflects_coverage(kwargs, confidence):
    assert run(**kwargs).confidence == confidence


def test_verification_steps_are_specific():
    result = run(evidence=OFFICIAL, extracted={"date_posted": "2026-09-01"})
    steps = " ".join(result.verification_steps)
    assert "acme.example's careers page" in steps
    assert "posted 82 days ago" in steps
    assert "salary range" in steps
    assert "official website" in " ".join(run(evidence=OFFICIAL[:1]).verification_steps)


@pytest.mark.parametrize(
    ("score", "high", "label"),
    [
        (90, False, "strong_opportunity"),
        (70, False, "worth_considering"),
        (55, False, "proceed_with_caution"),
        (40, False, "low_priority"),
        (20, False, "do_not_apply"),
        (90, True, "proceed_with_caution"),
    ],
)
def test_interim_label_thresholds(score, high, label):
    assessment = trust_engine.TrustAssessment(
        scam_risk=0,
        ghost_job_risk=0,
        transparency=0,
        trust_score=score,
        confidence="high",
        has_high_concern=high,
    )
    assert interim_label(assessment) == label


def test_low_confidence_caps_label():
    assessment = trust_engine.TrustAssessment(
        scam_risk=0, ghost_job_risk=0, transparency=0, trust_score=90, confidence="low"
    )
    assert interim_label(assessment) == "proceed_with_caution"


def test_band_helper():
    assert band(10) == "low" and band(40) == "medium" and band(80) == "high"
    assert band(90, higher_is_worse=False) == "low"


def test_ai_reassurance_and_transparency_findings_adjust_scores():
    base = run()
    adjusted = run(
        analysis={
            "findings": [
                {
                    "category": "scam",
                    "signal": "verified_recruiter",
                    "statement": "s",
                    "type": "verified_fact",
                    "direction": "reassurance",
                    "severity": "medium",
                    "confidence": "high",
                    "evidence_ids": ["ev_0"],
                },
                {
                    "category": "transparency",
                    "signal": "vague_company",
                    "statement": "s",
                    "type": "ai_interpretation",
                    "direction": "risk",
                    "severity": "high",
                    "confidence": "medium",
                    "evidence_ids": [],
                },
                {
                    "category": "ghost_job",
                    "signal": "reposted",
                    "statement": "s",
                    "type": "ai_interpretation",
                    "direction": "risk",
                    "severity": "medium",
                    "confidence": "medium",
                    "evidence_ids": [],
                },
            ]
        }
    )
    assert adjusted.scam_risk < base.scam_risk
    assert adjusted.transparency <= base.transparency
    assert adjusted.ghost_job_risk > base.ghost_job_risk


def test_dates_are_parsed_leniently():
    assert trust_engine._parse_date("2026-10-01T09:00:00Z") == date(2026, 10, 1)  # pylint: disable=protected-access
    assert trust_engine._parse_date("not a date") is None  # pylint: disable=protected-access
    assert trust_engine._parse_date(None) is None  # pylint: disable=protected-access
