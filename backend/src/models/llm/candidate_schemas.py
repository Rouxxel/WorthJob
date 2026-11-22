"""
#############################################################################
### Candidate profile schemas file
###
### @file candidate_schemas.py
### @author WorthJob team
### @date 2026
#############################################################################

The candidate profile extracted from a CV and reviewed by the user
(PRD §6.2, §12.3; plan Phase 6).

**No protected characteristics** (age, date of birth, gender, nationality,
ethnicity, religion, marital status, disability, health, photo, …). Every model
forbids unknown fields (``extra="forbid"``), so they can't be stored even if a
model or client sends them; ``reject_protected_keys`` additionally catches them
with a clear error message.

Skill states (PRD §6.2): skills listed here are **confirmed** (from the CV or
added by the user); ``explicitly_lacking_skills`` are skills the user says they
**don't have**; anything else is "not mentioned".
"""

# Native imports
from typing import Any, Literal, Optional

# Third-party imports
from pydantic import ConfigDict, Field, field_validator, model_validator

# Other files imports
from src.models.llm.clamped import ClampedModel

PROTECTED_KEYS = frozenset(
    {
        "age",
        "date_of_birth",
        "dob",
        "birth_date",
        "birthday",
        "gender",
        "sex",
        "nationality",
        "citizenship",
        "ethnicity",
        "race",
        "religion",
        "marital_status",
        "family_status",
        "children",
        "disability",
        "health",
        "pregnancy",
        "sexual_orientation",
        "photo",
        "picture",
        "political_views",
    }
)


def find_protected_keys(value: Any, path: str = "") -> list[str]:
    """Return the paths of any protected-characteristic keys in a nested structure."""
    found: list[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            here = f"{path}.{key}" if path else str(key)
            if str(key).lower() in PROTECTED_KEYS:
                found.append(here)
            found += find_protected_keys(item, here)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            found += find_protected_keys(item, f"{path}[{index}]")
    return found


class _Strict(ClampedModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Skill(_Strict):
    """A confirmed skill."""

    name: str = Field(..., min_length=1, max_length=80)
    source: Literal["cv", "user"] = "cv"
    level: Optional[Literal["basic", "intermediate", "advanced", "expert"]] = None


class Experience(_Strict):
    """A role held by the candidate."""

    title: str = Field(..., max_length=150)
    organization: Optional[str] = Field(default=None, max_length=150)
    start: Optional[str] = Field(default=None, max_length=20, description="YYYY or YYYY-MM")
    end: Optional[str] = Field(
        default=None, max_length=20, description="YYYY, YYYY-MM or 'present'"
    )
    summary: Optional[str] = Field(default=None, max_length=600)
    skills: list[str] = Field(default_factory=list, max_length=20)


class Education(_Strict):
    """A degree or programme."""

    institution: Optional[str] = Field(default=None, max_length=150)
    degree: Optional[str] = Field(default=None, max_length=150)
    field: Optional[str] = Field(default=None, max_length=150)
    end_year: Optional[str] = Field(default=None, max_length=10)


class Language(_Strict):
    """A spoken language."""

    language: str = Field(..., max_length=40)
    proficiency: Optional[
        Literal["basic", "conversational", "professional", "fluent", "native"]
    ] = None


class Project(_Strict):
    """A notable project."""

    name: str = Field(..., max_length=150)
    summary: Optional[str] = Field(default=None, max_length=400)
    skills: list[str] = Field(default_factory=list, max_length=15)


class CandidateProfile(_Strict):
    """Candidate profile (stored in ``candidate_profiles.data``)."""

    headline: Optional[str] = Field(default=None, max_length=200)
    seniority: Optional[
        Literal["intern", "junior", "mid", "senior", "lead", "principal", "executive"]
    ] = None
    years_of_experience: Optional[float] = Field(default=None, ge=0, le=60)
    career_direction: Optional[str] = Field(default=None, max_length=300)
    experience: list[Experience] = Field(default_factory=list, max_length=30)
    skills: list[Skill] = Field(default_factory=list, max_length=100)
    explicitly_lacking_skills: list[str] = Field(default_factory=list, max_length=50)
    education: list[Education] = Field(default_factory=list, max_length=10)
    certifications: list[str] = Field(default_factory=list, max_length=20)
    languages: list[Language] = Field(default_factory=list, max_length=10)
    projects: list[Project] = Field(default_factory=list, max_length=20)

    @model_validator(mode="before")
    @classmethod
    def reject_protected_keys(cls, data: Any) -> Any:
        """Reject protected characteristics with an explicit message (PRD §6.2)."""
        found = find_protected_keys(data)
        if found:
            raise ValueError(f"protected characteristics are not allowed: {', '.join(found[:5])}")
        return data

    @field_validator("explicitly_lacking_skills")
    @classmethod
    def _unique_lacking(cls, value: list[str]) -> list[str]:
        return list(dict.fromkeys(item.strip() for item in value if item and item.strip()))[:50]

    @model_validator(mode="after")
    def _dedupe_skills(self) -> "CandidateProfile":
        seen: set[str] = set()
        unique = []
        lacking = {item.lower() for item in self.explicitly_lacking_skills}
        for skill in self.skills:
            key = skill.name.lower()
            if key not in seen and key not in lacking:
                seen.add(key)
                unique.append(skill)
        self.skills = unique
        return self
