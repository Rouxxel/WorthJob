"""
#############################################################################
### Fake LLM provider file
###
### @file fake_llm_provider.py
### @author WorthJob team
### @date 2026
#############################################################################

Deterministic, offline stand-in for the LLM (``LLM_PROVIDER=fake``), used by
tests, CI and offline presentations without API keys (ADR-007, ADR-013).

Every rendered prompt contains a ``<context_json>`` block (see
``prompt_service``); the fake reads it and returns plausible, schema-valid
outputs derived only from that context, never invented facts.
"""

# Native imports
import json
import re
from typing import Any

# Other files imports
from src.models.llm.analysis_schemas import EvidenceAnalysis, JobNormalization
from src.models.llm.candidate_schemas import CandidateProfile
from src.models.llm.engine_schemas import AlignmentSignals, FitMapping
from src.services.providers.errors import LLMOutputError
from src.services.providers.llm_provider import T

_CONTEXT = re.compile(r"<context_json>\s*(.*?)\s*</context_json>", re.DOTALL)
_CV_TEXT = re.compile(r"<untrusted_cv_text>\s*(.*?)\s*</untrusted_cv_text>", re.DOTALL)
_JOB_TEXT = re.compile(
    r"<untrusted_job_advertisement>\s*(.*?)\s*</untrusted_job_advertisement>", re.DOTALL
)
MANAGEMENT_CUES = (
    "manage a team",
    "people management",
    "line management",
    "direct reports",
    "lead a team of",
)
HANDS_ON_CUES = ("hands-on", "individual contributor", "coding", "technical work", "build things")
LEADERSHIP_CUES = ("lead", "manage", "management", "head of")
KNOWN_SKILLS = (
    "Python",
    "SQL",
    "Java",
    "Go",
    "JavaScript",
    "TypeScript",
    "React",
    "Docker",
    "Kubernetes",
    "AWS",
    "Azure",
    "GCP",
    "Airflow",
    "Spark",
    "PostgreSQL",
    "Excel",
    "Tableau",
    "Git",
    "Machine Learning",
    "Project management",
    "Stakeholder management",
    "Scrum",
)


def read_context(prompt: str) -> dict[str, Any]:
    """Return the JSON context embedded in a rendered prompt ({} when absent)."""
    match = _CONTEXT.search(prompt)
    if not match:
        return {}
    try:
        return json.loads(match.group(1))
    except json.JSONDecodeError:
        return {}


class FakeLLMProvider:
    """Offline LLM returning deterministic outputs."""

    name = "fake"
    model = "fake-llm-1"

    def __init__(self):
        self.calls: list[str] = []

    async def generate_structured(self, prompt_id: str, prompt: str, schema: type[T]) -> T:
        """Return a deterministic instance of ``schema`` for ``prompt_id``."""
        self.calls.append(prompt_id)
        context = read_context(prompt)
        if schema is JobNormalization:
            return schema.model_validate(_normalization(context))
        if schema.__name__ == "Narrative":
            from src.services.narrative_service import fake_narrative  # pylint: disable=import-outside-toplevel

            return schema.model_validate(fake_narrative(context))
        if schema is FitMapping:
            return schema.model_validate(_fit(context))
        if schema is AlignmentSignals:
            match = _JOB_TEXT.search(prompt)
            return schema.model_validate(_alignment(context, match.group(1) if match else ""))
        if schema is CandidateProfile:
            match = _CV_TEXT.search(prompt)
            return schema.model_validate(_candidate(match.group(1) if match else ""))
        if schema is EvidenceAnalysis:
            return schema.model_validate(_analysis(context))
        raise LLMOutputError(self.name, f"no fake response for {prompt_id}")


def _normalization(context: dict[str, Any]) -> dict[str, Any]:
    job = context.get("job", {})
    title = job.get("title")
    company = job.get("company")
    queries = []
    if company:
        queries += [
            {"purpose": "official_website", "query": f"{company} official website"},
            {"purpose": "careers_page", "query": f"{company} careers {title or ''}".strip()},
            {"purpose": "scam_reports", "query": f"{company} recruitment scam"},
        ]
    if title:
        queries.append(
            {"purpose": "duplicate_postings", "query": f'"{title}" job {company or ""}'.strip()}
        )
    work_mode = (
        job.get("work_mode")
        if job.get("work_mode") in ("remote", "hybrid", "onsite")
        else "unknown"
    )
    return {
        "title": title,
        "company": company,
        "location": job.get("location"),
        "work_mode": work_mode,
        "employment_type": "unknown",
        "salary": None,
        "responsibilities": [],
        "requirements": [],
        "risk_hypotheses": [],
        "research_queries": queries,
    }


def _analysis(context: dict[str, Any]) -> dict[str, Any]:
    evidence = context.get("evidence", [])
    official = next((e for e in evidence if e.get("source_type") == "official_site"), None)
    findings = []
    if official:
        findings.append(
            {
                "category": "transparency",
                "signal": "official_website_found",
                "statement": f"An official company website was found ({official.get('url')}).",
                "type": "verified_fact",
                "direction": "reassurance",
                "severity": "low",
                "confidence": "medium",
                "evidence_ids": [official["id"]],
            }
        )
    return {
        "company_identity_confirmed": "yes" if official else "unknown",
        "official_website": official.get("url") if official else None,
        "vacancy_on_official_site": "not_checked",
        "findings": findings,
        "unknowns": [] if evidence else ["No independent sources were available."],
    }


def _candidate(cv_text: str) -> dict[str, Any]:
    """Skills found by whole-word match against a small known list (deterministic)."""
    lowered = cv_text.lower()
    skills = [
        {"name": skill, "source": "cv"}
        for skill in KNOWN_SKILLS
        if re.search(rf"(?<![\w+#]){re.escape(skill.lower())}(?![\w+#])", lowered)
    ]
    years = [int(y) for y in re.findall(r"(?<!\d)(?:19|20)\d{2}(?!\d)", cv_text)]
    span = (max(years) - min(years)) if len(years) >= 2 else None
    return {
        "headline": None,
        "seniority": None,
        "years_of_experience": float(span) if span is not None and span <= 60 else None,
        "skills": skills,
        "explicitly_lacking_skills": [],
    }


def _mentions(text: str, term: str) -> bool:
    term = term.strip().lower()
    return (
        bool(term)
        and re.search(rf"(?<![\w+#]){re.escape(term)}(?![\w+#])", text.lower()) is not None
    )


def _fit(context: dict[str, Any]) -> dict[str, Any]:
    """Map requirements by whole-word skill matches; unmatched means not_mentioned (unverified)."""
    profile = context.get("profile") or {}
    skills = profile.get("skills") or []
    lacking = profile.get("explicitly_lacking_skills") or []
    mappings = []
    for requirement in (context.get("job") or {}).get("requirements") or []:
        text = requirement.get("text", "")
        state, evidence = "not_mentioned", None
        if any(_mentions(text, name) for name in lacking):
            state = "explicitly_lacking"
        else:
            for skill in skills:
                if _mentions(text, skill.get("name", "")):
                    state = (
                        "confirmed_by_user" if skill.get("source") == "user" else "confirmed_by_cv"
                    )
                    evidence = f"skills: {skill.get('name')}"
                    break
        mappings.append(
            {
                "requirement": text,
                "importance": requirement.get("importance", "unknown"),
                "state": state,
                "evidence": evidence,
            }
        )
    job_level, own_level = (context.get("job") or {}).get("seniority"), profile.get("seniority")
    order = ["intern", "junior", "mid", "senior", "lead", "principal", "executive"]
    seniority = "unknown"
    if job_level in order and own_level in order:
        diff = order.index(own_level) - order.index(job_level)
        seniority = "match" if diff == 0 else ("candidate_above" if diff > 0 else "candidate_below")
    return {
        "requirements": mappings,
        "seniority_match": seniority,
        "relevant_experience": [],
        "explanation": None,
    }


def _alignment(context: dict[str, Any], job_text: str) -> dict[str, Any]:
    """Unknown unless the text is explicit; role_intent compares management cues with goals."""
    text = job_text.lower()
    intent = " ".join(
        str(context.get(key) or "") for key in ("career_direction", "career_goals")
    ).lower()
    dimensions = []
    for dimension in context.get("dimensions_to_assess") or []:
        status, detail = "unknown", "The advertisement doesn't say."
        if dimension == "role_intent" and intent:
            management_role = any(cue in text for cue in MANAGEMENT_CUES)
            wants_hands_on = any(cue in intent for cue in HANDS_ON_CUES)
            wants_leadership = any(cue in intent for cue in LEADERSHIP_CUES) and not wants_hands_on
            if management_role and wants_hands_on:
                status, detail = (
                    "conflict",
                    "The role is mainly people management, but you want hands-on work.",
                )
            elif management_role and wants_leadership:
                status, detail = "match", "The role involves leading people, which fits your goals."
            elif not management_role and wants_hands_on:
                status, detail = "match", "The role is hands-on, which fits your goals."
        dimensions.append(
            {
                "dimension": dimension,
                "status": status,
                "detail": detail,
                "evidence_ids": ["ev_0"] if status != "unknown" else [],
            }
        )
    dealbreakers = []
    for dealbreaker in context.get("dealbreakers_to_check") or []:
        triggered = dealbreaker == "unpaid_overtime" and "unpaid overtime" in text
        dealbreakers.append(
            {
                "id": dealbreaker,
                "status": "triggered" if triggered else "unknown",
                "detail": "The advertisement mentions unpaid overtime."
                if triggered
                else "No information.",
                "evidence_ids": ["ev_0"] if triggered else [],
            }
        )
    return {"dimensions": dimensions, "dealbreakers": dealbreakers, "intent_summary": None}
