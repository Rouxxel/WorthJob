"""Unit tests for the recommendation service, narrative validation, next steps and explainability."""

from types import SimpleNamespace

import pytest

from src.services import narrative_service
from src.services.narrative_service import Narrative, build_items, validate_narrative
from src.services.recommendation_service import EngineSummary, recommend
from src.services.report_service import explainability, next_steps

pytestmark = pytest.mark.unit


def rec(
    trust=80,
    fit=80,
    alignment=80,
    conf=("high", "high", "high"),
    critical=(),
    high=False,
    dealbreakers=(),
):
    return recommend(
        trust=EngineSummary("trust", trust, conf[0]),
        fit=EngineSummary("fit", fit, conf[1]),
        alignment=EngineSummary("alignment", alignment, conf[2]),
        critical_flags=list(critical),
        high_trust_concern=high,
        triggered_dealbreakers=list(dealbreakers),
        positives=["Official website found."],
        concerns=["No salary stated."],
    )


# --- Decision table ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("kwargs", "label", "gates"),
    [
        ({"trust": 90, "fit": 90, "alignment": 90}, "strong_opportunity", []),
        ({"trust": 80, "fit": 80, "alignment": 80}, "strong_opportunity", []),  # boundary 80
        ({"trust": 80, "fit": 79, "alignment": 79}, "worth_considering", []),  # 79.4
        ({"trust": 65, "fit": 65, "alignment": 65}, "worth_considering", []),  # boundary 65
        ({"trust": 64, "fit": 64, "alignment": 64}, "proceed_with_caution", []),
        ({"trust": 50, "fit": 50, "alignment": 50}, "proceed_with_caution", []),  # boundary 50
        ({"trust": 49, "fit": 49, "alignment": 49}, "low_priority", []),
        # safety gate: excellent fit and alignment can't outweigh a critical scam flag
        (
            {"trust": 60, "fit": 100, "alignment": 100, "critical": ["Asks for a training fee."]},
            "do_not_apply",
            ["safety_gate_critical_flag"],
        ),
        ({"trust": 20, "fit": 100, "alignment": 100}, "do_not_apply", ["safety_gate_low_trust"]),
        (
            {"trust": 95, "fit": 95, "alignment": 95, "dealbreakers": ["Unpaid overtime"]},
            "low_priority",
            ["dealbreaker_cap"],
        ),
        (
            {"trust": 95, "fit": 95, "alignment": 95, "high": True},
            "proceed_with_caution",
            ["trust_concern_cap"],
        ),
        (
            {"trust": 95, "fit": 95, "alignment": 95, "conf": ("low", "high", "high")},
            "proceed_with_caution",
            ["low_confidence_cap"],
        ),
        (
            {"trust": 40, "fit": 40, "alignment": 40, "dealbreakers": ["x"]},
            "low_priority",
            [],
        ),  # already below the cap
    ],
)
def test_decision_table(kwargs, label, gates):
    result = rec(**kwargs)
    assert result.label == label
    assert result.gates == gates


def test_critical_flag_explanation_and_concerns():
    result = rec(
        trust=70, fit=95, alignment=95, critical=["The advertisement asks candidates to pay money."]
    )
    assert "critical warning sign overrides every other score" in result.explanation
    assert result.key_concerns[0] == "The advertisement asks candidates to pay money."


def test_weighted_score_and_reweighting_without_cv():
    full = rec(trust=80, fit=60, alignment=40)
    assert full.overall_score == pytest.approx(0.4 * 80 + 0.35 * 60 + 0.25 * 40)
    assert full.weights_used == {"trust": 0.4, "fit": 0.35, "alignment": 0.25}
    no_cv = recommend(
        trust=EngineSummary("trust", 80, "high"),
        fit=EngineSummary("fit", None, None, "unavailable"),
        alignment=EngineSummary("alignment", 40, "high"),
        critical_flags=[],
        high_trust_concern=False,
        triggered_dealbreakers=[],
    )
    assert no_cv.weights_used == {"trust": round(0.4 / 0.65, 4), "alignment": round(0.25 / 0.65, 4)}
    assert no_cv.overall_score == pytest.approx(
        round(80 * 0.4 / 0.65 + 40 * 0.25 / 0.65, 1), abs=0.1
    )
    assert no_cv.confidence == "medium"  # lowered one level
    assert no_cv.engines_used == ["trust", "alignment"]
    assert "Not included: Candidate Fit" in no_cv.explanation


def test_trust_only_confidence_drops_two_levels_and_caps():
    result = recommend(
        trust=EngineSummary("trust", 95, "high"),
        fit=EngineSummary("fit", None, None),
        alignment=EngineSummary("alignment", None, None),
        critical_flags=[],
        high_trust_concern=False,
        triggered_dealbreakers=[],
    )
    assert result.confidence == "low"
    assert result.label == "proceed_with_caution"
    assert "low_confidence_cap" in result.gates


# --- Narrative validation ----------------------------------------------------------------------


ITEMS = build_items(
    {"positives": ["Salary 60,000 EUR stated."], "concerns": ["Posted 82 days ago."]}
)


@pytest.mark.parametrize(
    ("sentences", "valid"),
    [
        ([{"text": "The salary of 60,000 EUR is stated.", "item_ids": ["i1"]}], True),
        ([{"text": "It was posted 82 days ago.", "item_ids": ["i2"]}], True),
        ([{"text": "The salary is 75,000 EUR.", "item_ids": ["i1"]}], False),  # new number
        (
            [{"text": "Posted 82 days ago.", "item_ids": ["i1"]}],
            False,
        ),  # number from an uncited item
        ([{"text": "Great company culture.", "item_ids": []}], False),  # no citation
        ([{"text": "Fine.", "item_ids": ["i9"]}], False),  # unknown id
        ([], False),
        ([{"text": "x", "item_ids": ["i1"]}] * 7, False),  # too long
    ],
)
def test_narrative_validation(sentences, valid):
    result = validate_narrative(
        Narrative.model_validate({"sentences": sentences}),
        ITEMS,
        "Worth Considering: overall 70/100.",
    )
    assert (result is not None) is valid


async def test_narrative_is_disabled_by_default_and_validated_when_enabled(monkeypatch):
    from src.services.providers.fake_llm_provider import FakeLLMProvider

    # Patch the dict the service actually holds (other tests may reload the config module)
    config_loader = narrative_service.config_loader

    sections = {"positives": ["Official website found."], "concerns": ["No salary stated."]}
    assert (
        await narrative_service.narrate(FakeLLMProvider(), "Worth Considering", "t", sections, "")
        is None
    )
    monkeypatch.setitem(config_loader["scoring"], "narrative_enabled", True)
    text = await narrative_service.narrate(
        FakeLLMProvider(), "Worth Considering", "t", sections, ""
    )
    assert text == "Official website found. No salary stated."


# --- Next steps and explainability ------------------------------------------------------------------


def _engines():
    risk = SimpleNamespace(
        verification_steps=["Confirm this vacancy on acme.example's careers page."],
        findings=[
            {
                "statement": "Official site found.",
                "type": "verified_fact",
                "direction": "reassurance",
                "evidence_ids": ["ev_1"],
            },
            {
                "statement": "Asks for a fee.",
                "type": "verified_fact",
                "direction": "risk",
                "evidence_ids": ["ev_0"],
            },
            {
                "statement": "No salary stated.",
                "type": "unknown",
                "direction": "neutral",
                "evidence_ids": [],
            },
        ],
    )
    fit = SimpleNamespace(
        requirements=[
            {"requirement": "Python", "importance": "must", "state": "confirmed_by_cv"},
            {"requirement": "Spark", "importance": "must", "state": "not_mentioned"},
            {"requirement": "Kubernetes", "importance": "must", "state": "explicitly_lacking"},
        ]
    )
    alignment = SimpleNamespace(
        dimensions=[
            {
                "dimension": "work_mode",
                "label": "Work mode",
                "status": "match",
                "detail": "Remote.",
                "evidence_ids": ["ev_0"],
            },
            {
                "dimension": "salary",
                "label": "Salary",
                "status": "unknown",
                "detail": "Not stated.",
                "evidence_ids": [],
            },
            {
                "dimension": "culture",
                "label": "Culture",
                "status": "conflict",
                "detail": "Fast-paced.",
                "evidence_ids": ["ev_2"],
            },
        ],
        dealbreakers=[
            {"id": "unpaid_overtime", "label": "Unpaid overtime", "status": "possible"},
            {"id": "salary_below_minimum", "label": "Salary below your minimum", "status": "clear"},
        ],
    )
    return risk, fit, alignment


def test_next_steps_come_only_from_real_unknowns():
    steps = next_steps(*_engines(), limit=8)
    assert steps == [
        "Confirm this vacancy on acme.example's careers page.",
        "Ask the employer about unpaid overtime before applying.",
        "Ask about the salary: the advertisement doesn't make it clear.",
        "If you have Spark, add it to your profile; it's currently unverified.",
    ]
    assert next_steps(None, None, None, 8) == []
    assert len(next_steps(*_engines(), limit=2)) == 2


def test_explainability_block():
    block = explainability(*_engines())
    assert [i["text"] for i in block["attractive"]] == [
        "Official site found.",
        "You have: Python",
        "Work mode: Remote.",
    ]
    assert [i["text"] for i in block["unsuitable"]] == ["Gap: Kubernetes", "Culture: Fast-paced."]
    assert [i["text"] for i in block["risks"]] == ["Asks for a fee."]
    assert {i["text"] for i in block["unknowns"]} == {
        "No salary stated.",
        "Unverified requirement: Spark",
        "Salary: Not stated.",
    }
    assert block["counts_by_type"] == {
        "verified_fact": 2,
        "ai_interpretation": 0,
        "community_opinion": 0,
        "unknown": 1,
    }
    assert block["risks"][0]["evidence_ids"] == ["ev_0"]
