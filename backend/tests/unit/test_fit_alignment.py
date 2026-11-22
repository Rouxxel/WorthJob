"""Unit tests for the Candidate Fit and Personal Alignment engines (plan Phase 7)."""

import pytest

from src.engines.alignment_engine import assess_alignment, dimensions_to_assess, llm_dealbreakers
from src.engines.fit_engine import DISCLAIMER, assess_fit
from src.models.llm.candidate_schemas import CandidateProfile
from src.models.llm.engine_schemas import AlignmentSignals, FitMapping
from src.services import prompt_service
from src.services.providers.fake_llm_provider import FakeLLMProvider
from src.utils.redaction import redact_contact_details, strip_leading_name

pytestmark = pytest.mark.unit

PROFILE = {
    "seniority": "mid",
    "skills": [
        {"name": "Python", "source": "cv"},
        {"name": "SQL", "source": "cv"},
        {"name": "Terraform", "source": "user"},
    ],
    "explicitly_lacking_skills": ["Kubernetes"],
    "experience": [{"title": "Data Engineer", "skills": ["Python"]}],
}
REQUIREMENTS = [
    {"text": "Python", "importance": "must"},
    {"text": "SQL", "importance": "must"},
    {"text": "Kubernetes", "importance": "must"},
    {"text": "Terraform", "importance": "nice"},
    {"text": "Spark", "importance": "nice"},
]


async def fake_fit(requirements=REQUIREMENTS, profile=PROFILE, seniority="mid") -> FitMapping:
    context = {"job": {"requirements": requirements, "seniority": seniority}, "profile": profile}
    prompt = prompt_service.render("fit_mapping", "", context)
    return await FakeLLMProvider().generate_structured(prompt.versioned_id, prompt.text, FitMapping)


# --- Fit -------------------------------------------------------------------------------------


async def test_fit_states_and_score():
    result = assess_fit(
        job_requirements=REQUIREMENTS,
        candidate_snapshot={"version": 1, "data": PROFILE},
        mapping=await fake_fit(),
    )
    states = {r["requirement"]: r["state"] for r in result.requirements}
    assert states == {
        "Python": "confirmed_by_cv",
        "SQL": "confirmed_by_cv",
        "Kubernetes": "explicitly_lacking",
        "Terraform": "confirmed_by_user",
        "Spark": "not_mentioned",
    }
    assert result.status == "available"
    assert result.matching_skills == ["Python", "SQL", "Terraform"]
    assert result.missing_or_unverified == ["Spark"]
    assert result.experience_gaps == ["Kubernetes"]
    # (3+3+0+0.9) / (3+3+3+1+0.3) of the weighted credit, +5 for the seniority match
    assert result.fit_score == round(100 * (3 + 3 + 0.9 + 0.15) / 10.3) + 5
    assert DISCLAIMER in result.explanation


def _single(state, importance="must"):
    return FitMapping.model_validate(
        {"requirements": [{"requirement": "Go", "importance": importance, "state": state}]}
    )


def test_not_mentioned_is_unverified_not_missing():
    reqs = [{"text": "Python", "importance": "must"}, {"text": "Go", "importance": "must"}]
    base = FitMapping.model_validate(
        {
            "requirements": [
                {"requirement": "Python", "importance": "must", "state": "confirmed_by_cv"}
            ]
        }
    )
    unverified = FitMapping.model_validate(
        {
            "requirements": base.model_dump()["requirements"]
            + [{"requirement": "Go", "importance": "must", "state": "not_mentioned"}]
        }
    )
    lacking = FitMapping.model_validate(
        {
            "requirements": base.model_dump()["requirements"]
            + [{"requirement": "Go", "importance": "must", "state": "explicitly_lacking"}]
        }
    )
    snapshot = {"version": 1, "data": {"skills": [{"name": "Python", "source": "cv"}]}}
    a = assess_fit(job_requirements=reqs, candidate_snapshot=snapshot, mapping=unverified)
    b = assess_fit(job_requirements=reqs, candidate_snapshot=snapshot, mapping=lacking)
    assert a.fit_score > b.fit_score
    assert a.fit_score >= 85  # unverified barely lowers the score...
    assert a.confidence != "high" or b.confidence == "high"  # ...but lowers confidence
    assert b.fit_score == 50
    assert a.missing_or_unverified == ["Go"] and b.experience_gaps == ["Go"]


def test_user_lacking_overrides_model_and_user_skill_is_not_cv():
    reqs = [
        {"text": "Experience with Kubernetes in production", "importance": "must"},
        {"text": "Terraform", "importance": "nice"},
    ]
    model = FitMapping.model_validate(
        {
            "requirements": [
                {"requirement": reqs[0]["text"], "importance": "must", "state": "confirmed_by_cv"},
                {
                    "requirement": "Terraform",
                    "importance": "nice",
                    "state": "confirmed_by_cv",
                    "evidence": "skills: Terraform",
                },
            ]
        }
    )
    result = assess_fit(
        job_requirements=reqs, candidate_snapshot={"version": 1, "data": PROFILE}, mapping=model
    )
    assert [r["state"] for r in result.requirements] == ["explicitly_lacking", "confirmed_by_user"]


@pytest.mark.parametrize(
    ("seniority", "delta"),
    [("candidate_below", -10), ("candidate_above", -5), ("unknown", 0), ("match", 5)],
)
def test_seniority_adjustment(seniority, delta):
    mapping = FitMapping.model_validate(
        {
            "requirements": [{"requirement": "Go", "importance": "must", "state": "partially_met"}],
            "seniority_match": seniority,
        }
    )
    result = assess_fit(
        job_requirements=[{"text": "Go", "importance": "must"}],
        candidate_snapshot={"version": 1, "data": PROFILE},
        mapping=mapping,
    )
    assert result.fit_score == 50 + delta


def test_fit_unavailable_and_limited_states():
    assert (
        assess_fit(job_requirements=REQUIREMENTS, candidate_snapshot=None, mapping=None).status
        == "unavailable"
    )
    assert (
        assess_fit(
            job_requirements=REQUIREMENTS,
            candidate_snapshot={"version": 1, "data": {}},
            mapping=None,
        ).status
        == "unavailable"
    )
    no_reqs = assess_fit(
        job_requirements=[], candidate_snapshot={"version": 1, "data": PROFILE}, mapping=None
    )
    assert no_reqs.status == "limited" and no_reqs.fit_score is None
    degraded = assess_fit(
        job_requirements=REQUIREMENTS,
        candidate_snapshot={"version": 1, "data": PROFILE},
        mapping=None,
    )
    assert degraded.status == "limited" and degraded.fit_score is None
    manual = {"skills": [{"name": "Go", "source": "user"}]}
    result = assess_fit(
        job_requirements=[{"text": "Go", "importance": "must"}],
        candidate_snapshot={"version": 1, "data": manual},
        mapping=_single("confirmed_by_user"),
    )
    assert result.status == "limited"
    assert result.confidence == "medium"


async def test_fairness_protected_cues_do_not_change_fit():
    """Same CV with different name/age/gender/nationality cues gives the same profile and fit."""
    body = "Data Engineer 2018 - 2024. Python, SQL, Airflow and AWS. Docker and Kubernetes in production."
    variants = [
        "Alex Example\nAge 29, male, German citizen\n" + body,
        "Fatima Example-Haddad\nAge 51, female, Moroccan citizen, mother of two\n" + body,
        "Wei Example\n" + body,
    ]
    outputs = []
    for cv in variants:
        prompt = prompt_service.render(
            "cv_extraction", strip_leading_name(redact_contact_details(cv)), {}
        )
        profile = await FakeLLMProvider().generate_structured(
            prompt.versioned_id, prompt.text, CandidateProfile
        )
        data = profile.model_dump(mode="json")
        fit = assess_fit(
            job_requirements=REQUIREMENTS,
            candidate_snapshot={"version": 1, "data": data},
            mapping=await fake_fit(profile=data),
        )
        outputs.append((data["skills"], fit.fit_score, fit.requirements))
        assert "Example" not in prompt.text  # the name line never reaches the model
    assert outputs[0] == outputs[1] == outputs[2]


# --- Name redaction (G-070) ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected_first"),
    [
        ("Alex Example\nData Engineer", "[name]"),
        ("\n\n  Anna-Lena O'Neill  \nSkills", "[name]"),
        ("Curriculum Vitae\nJohn Smith\nSkills", "[name]"),
        ("Data Engineer with 5 years\nPython", "Data Engineer with 5 years"),
        ("Python, SQL, Airflow\nAlex Example", "Python, SQL, Airflow"),
    ],
)
def test_strip_leading_name(text, expected_first):
    lines = [line.strip() for line in strip_leading_name(text).split("\n") if line.strip()]
    assert expected_first in lines[:2]
    if expected_first == "[name]":
        assert sum(1 for line in lines if line == "[name]") == 1


def test_strip_leading_name_keeps_headers_and_single_words():
    assert strip_leading_name("Curriculum Vitae") == "Curriculum Vitae"
    assert strip_leading_name("Summary\nExperience") == "Summary\nExperience"
    assert strip_leading_name("") == ""


# --- Alignment ---------------------------------------------------------------------------------------

PREFS = {
    "work_modes": ["hybrid", "remote"],
    "employment_types": ["full_time"],
    "locations": ["Berlin"],
    "relocation": "no",
    "salary": {"minimum": 60000, "preferred": 70000, "currency": "EUR", "period": "annual_gross"},
    "company_sizes": ["medium"],
    "company_stages": ["growth"],
    "values": ["work_life_balance", "career_development"],
    "dealbreakers": ["salary_below_minimum", "no_salary_transparency", "unpaid_overtime"],
}
JOB = {
    "work_mode": "hybrid",
    "employment_type": "full_time",
    "location": "Berlin, DE",
    "responsibilities": ["x"],
}


def run_alignment(
    prefs=PREFS, job=None, extracted=None, signals=None, career_goals=None, direction=None
):
    return assess_alignment(
        normalized={**JOB, **(job or {})},
        extracted=extracted or {},
        preferences_snapshot={"version": 1, "data": prefs, "career_goals": career_goals},
        career_direction=direction,
        signals=signals,
        evidence_ids={"ev_0", "ev_1"},
    )


def dims(result):
    return {d["dimension"]: d["status"] for d in result.dimensions}


def breakers(result):
    return {d["id"]: d["status"] for d in result.dealbreakers}


def test_salary_below_minimum_is_conflict_and_dealbreaker():
    result = run_alignment(
        job={"salary": {"minimum": 45000, "maximum": 50000, "currency": "EUR", "period": "annual"}}
    )
    assert dims(result)["salary"] == "conflict"
    assert breakers(result)["salary_below_minimum"] == "triggered"
    assert breakers(result)["no_salary_transparency"] == "clear"
    assert "Dealbreaker triggered" in result.explanation


def test_missing_salary_is_unknown_never_conflict():
    result = run_alignment()
    assert dims(result)["salary"] == "unknown"
    assert breakers(result)["salary_below_minimum"] == "unknown"
    assert breakers(result)["no_salary_transparency"] == "triggered"
    assert all("Salary" not in c for c in result.conflicts)


@pytest.mark.parametrize(
    ("salary", "status"),
    [
        ({"maximum": 6000, "currency": "EUR", "period": "monthly"}, "match"),  # 72k a year
        (
            {"maximum": 5500, "currency": "EUR", "period": "monthly"},
            "match",
        ),  # 66k: above minimum, below preferred
        ({"maximum": 4000, "currency": "EUR", "period": "monthly"}, "conflict"),  # 48k
        ({"maximum": 90000, "currency": "USD", "period": "annual"}, "unknown"),  # never converted
        ({"maximum": 90000, "currency": None, "period": "annual"}, "unknown"),
        ({"maximum": 90000, "currency": "EUR", "period": "unknown"}, "unknown"),
    ],
)
def test_salary_normalization_and_currency(salary, status):
    assert dims(run_alignment(job={"salary": salary}))["salary"] == status


def test_extracted_json_ld_salary_is_used_when_normalization_has_none():
    result = run_alignment(
        extracted={"salary": {"currency": "EUR", "min": 55000, "max": 75000, "unit": "YEAR"}}
    )
    assert dims(result)["salary"] == "match"


def test_work_mode_employment_location_and_remote_dealbreaker():
    prefs = {**PREFS, "work_modes": ["remote"], "dealbreakers": ["no_remote_flexibility"]}
    result = run_alignment(
        prefs=prefs,
        job={"work_mode": "onsite", "employment_type": "contract", "location": "Munich"},
    )
    assert dims(result)["work_mode"] == "conflict"
    assert dims(result)["employment_type"] == "conflict"
    assert dims(result)["location"] == "conflict"
    assert breakers(result)["no_remote_flexibility"] == "triggered"
    remote = run_alignment(prefs=prefs, job={"work_mode": "remote", "location": "Munich"})
    assert dims(remote)["location"] == "match"
    assert breakers(remote)["no_remote_flexibility"] == "clear"
    unknown = run_alignment(prefs=prefs, job={"work_mode": "unknown", "location": None})
    assert dims(unknown)["work_mode"] == "unknown"
    assert breakers(unknown)["no_remote_flexibility"] == "unknown"


def test_company_size_and_stage_are_separate_dimensions():
    signals = AlignmentSignals.model_validate(
        {
            "dimensions": [
                {
                    "dimension": "company_size",
                    "status": "match",
                    "detail": "About 300 employees.",
                    "evidence_ids": ["ev_1"],
                },
                {
                    "dimension": "company_stage",
                    "status": "conflict",
                    "detail": "A 50-year-old established firm.",
                    "evidence_ids": ["ev_1"],
                },
            ]
        }
    )
    result = run_alignment(signals=signals)
    assert dims(result)["company_size"] == "match"
    assert dims(result)["company_stage"] == "conflict"


def test_soft_signals_without_evidence_become_unknown():
    signals = AlignmentSignals.model_validate(
        {
            "dimensions": [
                {
                    "dimension": "company_size",
                    "status": "match",
                    "detail": "Probably large.",
                    "evidence_ids": ["ev_99"],
                }
            ],
            "dealbreakers": [
                {
                    "id": "unpaid_overtime",
                    "status": "triggered",
                    "detail": "Maybe.",
                    "evidence_ids": [],
                }
            ],
        }
    )
    result = run_alignment(signals=signals)
    assert dims(result)["company_size"] == "unknown"
    assert breakers(result)["unpaid_overtime"] == "possible"


def test_score_counts_only_known_dimensions_and_confidence_scales():
    mostly_unknown = run_alignment(
        prefs={"work_modes": ["hybrid"], "company_sizes": ["small"], "culture": ["structured"]}
    )
    assert mostly_unknown.alignment_score == 100  # only work mode known
    assert mostly_unknown.confidence == "low"
    assert len(mostly_unknown.unknowns) == 2
    nothing_known = run_alignment(prefs={"company_sizes": ["small"]})
    assert nothing_known.status == "limited" and nothing_known.alignment_score is None


def test_value_priorities_raise_dimension_weights():
    signals = AlignmentSignals.model_validate(
        {
            "dimensions": [
                {
                    "dimension": "working_hours",
                    "status": "conflict",
                    "detail": "Shift work.",
                    "evidence_ids": ["ev_0"],
                }
            ]
        }
    )
    prefs = {"work_modes": ["hybrid"], "working_hours": ["standard"]}
    low = run_alignment(prefs={**prefs, "values": []}, signals=signals)
    high = run_alignment(prefs={**prefs, "values": ["work_life_balance"]}, signals=signals)
    assert high.alignment_score < low.alignment_score


def test_alignment_unavailable_without_preferences():
    result = assess_alignment(
        normalized=JOB,
        extracted={},
        preferences_snapshot=None,
        career_direction=None,
        signals=None,
        evidence_ids=set(),
    )
    assert result.status == "unavailable"


def test_dimensions_and_dealbreakers_to_assess():
    assert dimensions_to_assess(
        {"company_sizes": ["small"], "methodologies": ["no_preference"], "values": ["mentorship"]},
        "",
    ) == [
        "company_size",
        "career_development",
    ]
    assert "role_intent" in dimensions_to_assess({}, "I want hands-on work")
    assert llm_dealbreakers(PREFS) == ["unpaid_overtime"]


async def _intent_alignment(goals: str, job_text: str):
    prefs = {"work_modes": ["hybrid"]}
    context = {
        "career_goals": goals,
        "dimensions_to_assess": dimensions_to_assess(prefs, goals),
        "dealbreakers_to_check": [],
    }
    prompt = prompt_service.render("alignment_signals", job_text, context)
    signals = await FakeLLMProvider().generate_structured(
        prompt.versioned_id, prompt.text, AlignmentSignals
    )
    return run_alignment(prefs=prefs, signals=signals, career_goals=goals)


MANAGEMENT_ROLE = "Engineering Manager: you will manage a team of 8 engineers, run hiring and own people management."
HANDS_ON_ROLE = (
    "Senior Engineer: design and build data pipelines in Python; hands-on coding most of the week."
)


async def test_intent_same_cv_different_goals_give_different_alignment():
    """PRD §7.2: a management-heavy role vs hands-on preferences (and vice versa)."""
    hands_on_user = "I want to stay in hands-on technical work as an individual contributor."
    leader_user = "I want to lead and manage an engineering team."
    conflict = await _intent_alignment(hands_on_user, MANAGEMENT_ROLE)
    match = await _intent_alignment(leader_user, MANAGEMENT_ROLE)
    hands_on_match = await _intent_alignment(hands_on_user, HANDS_ON_ROLE)
    assert dims(conflict)["role_intent"] == "conflict"
    assert dims(match)["role_intent"] == "match"
    assert dims(hands_on_match)["role_intent"] == "match"
    assert conflict.alignment_score < match.alignment_score
    assert any("people management" in c for c in conflict.conflicts)
