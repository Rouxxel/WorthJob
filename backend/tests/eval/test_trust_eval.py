"""
Trust Engine evaluation harness (plan Phase 5).

Runs every labelled fixture in ``trust_fixtures.json`` through the engine
(fake providers only: deterministic extraction, synthetic evidence) and checks
the expected bands, labels, critical flags and confidence. Prints an
agreement summary; every fixture must agree.

Run: ``pytest -m eval -s`` (also part of CI and ``scripts/ci_local``).
"""

import json
from datetime import date
from pathlib import Path

import pytest

from src.engines.trust_engine import assess_trust, band, interim_label

pytestmark = pytest.mark.eval

DATA = json.loads((Path(__file__).parent / "trust_fixtures.json").read_text(encoding="utf-8"))
TODAY = date.fromisoformat(DATA["today"])


def _evidence(fixture):
    research = fixture["research"]
    domain = (fixture["normalized"].get("company_website") or "https://company.example").split(
        "//"
    )[-1]
    items = [
        {
            "id": "ev_0",
            "source_type": "job_page",
            "url": f"https://jobs.board.example/{fixture['id']}",
        }
    ]
    if research.get("official"):
        items.append(
            {
                "id": f"ev_{len(items)}",
                "source_type": "official_site",
                "url": f"https://www.{domain}/",
            }
        )
    if research.get("careers"):
        items.append(
            {
                "id": f"ev_{len(items)}",
                "source_type": "careers_page",
                "url": f"https://{domain}/careers",
            }
        )
    return items


def evaluate(fixture):
    """Run one fixture and return (result, list of mismatches)."""
    result = assess_trust(
        extracted={
            "source": "fetched",
            "description_text": fixture["text"],
            **fixture.get("extracted", {}),
        },
        normalized={"work_mode": "unknown", **fixture["normalized"]},
        evidence_analysis={"available": True, **fixture.get("analysis", {})},
        evidence=_evidence(fixture),
        research_coverage=fixture["research"]["coverage"],
        today=TODAY,
    )
    expected = fixture["expected"]
    actual = {
        "scam": band(result.scam_risk),
        "ghost": band(result.ghost_job_risk),
        "transparency": band(result.transparency),  # same bands on the transparency score itself
        "label": interim_label(result),
        "critical": bool(result.critical_flags),
        "confidence": result.confidence,
    }
    mismatches = []
    for key in ("scam", "ghost", "transparency"):
        if actual[key] not in expected[key]:
            mismatches.append(f"{key}={actual[key]} (expected {expected[key]})")
    if actual["label"] not in expected["labels"]:
        mismatches.append(f"label={actual['label']} (expected {expected['labels']})")
    if actual["critical"] != expected["critical"]:
        mismatches.append(f"critical={actual['critical']}")
    if "confidence" in expected and actual["confidence"] not in expected["confidence"]:
        mismatches.append(f"confidence={actual['confidence']} (expected {expected['confidence']})")
    for flag in result.critical_flags:
        if not flag["evidence_ids"]:
            mismatches.append(f"critical flag {flag['signal']} has no evidence")
    return result, actual, mismatches


def test_fixture_set_is_large_and_balanced():
    kinds = [f["kind"] for f in DATA["fixtures"]]
    assert len(kinds) >= 10
    assert {"legit", "scam", "ghost", "sparse"} <= set(kinds)


@pytest.mark.parametrize("fixture", DATA["fixtures"], ids=[f["id"] for f in DATA["fixtures"]])
def test_fixture_matches_expected_bands(fixture):
    _result, actual, mismatches = evaluate(fixture)
    assert not mismatches, f"{fixture['id']}: {'; '.join(mismatches)} -> {actual}"


def test_agreement_summary(capsys):
    rows = [(f["id"], evaluate(f)) for f in DATA["fixtures"]]
    agreed = sum(1 for _, (_, _, mismatches) in rows if not mismatches)
    with capsys.disabled():
        print(f"\nTrust eval agreement: {agreed}/{len(rows)}")
        for fixture_id, (result, actual, mismatches) in rows:
            status = "ok " if not mismatches else "BAD"
            scores = (
                f"scam={result.scam_risk:3} ghost={result.ghost_job_risk:3} "
                f"transp={result.transparency:3} trust={result.trust_score:3}"
            )
            print(
                f"  {status} {fixture_id:28} {scores} {actual['label']:22} {actual['confidence']}"
            )
    assert agreed == len(rows)


def evaluate_evidence_mode(fixture):
    """Same fixture with no LLM evidence analysis (public API / MCP evidence mode, ADR-0019)."""
    return assess_trust(
        extracted={
            "source": "fetched",
            "description_text": fixture["text"],
            **fixture.get("extracted", {}),
        },
        normalized={"work_mode": "unknown", **fixture["normalized"]},
        evidence_analysis={},
        evidence=_evidence(fixture),
        research_coverage=fixture["research"]["coverage"],
        today=TODAY,
    )


def test_evidence_mode_never_raises_false_critical_flags(capsys):
    """Deterministic-only Trust may miss LLM-detected signals, but must not invent critical ones."""
    rows = [(f, evaluate_evidence_mode(f)) for f in DATA["fixtures"]]
    expected_critical = [f["id"] for f, _ in rows if f["expected"]["critical"]]
    caught = [f["id"] for f, r in rows if f["expected"]["critical"] and r.critical_flags]
    false_critical = [
        f["id"] for f, r in rows if r.critical_flags and not f["expected"]["critical"]
    ]
    with capsys.disabled():
        print(f"\nEvidence mode: critical caught {len(caught)}/{len(expected_critical)} {caught}")
    assert not false_critical, false_critical
    for _, result in rows:
        assert all(flag["evidence_ids"] for flag in result.critical_flags)
