"""
#############################################################################
### Profile models file
###
### @file profile_models.py
### @author WorthJob team
### @date 2026
#############################################################################

Career profile API bodies: preferences (validated against the questionnaire
catalogue), profile edits, CV metadata and the combined profile view
(PRD §5.2, §7, §8, §12; plan Phase 6).

Every preference field is optional (the questionnaire is skippable, PRD §4.1).
Option ids must exist in ``questionnaire_catalogue.json``; free-text lists are
length-capped.
"""

# Native imports
import json
import uuid
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal, Optional

# Third-party imports
from pydantic import BaseModel, ConfigDict, Field, model_validator

# Other files imports
from src.models.llm.candidate_schemas import CandidateProfile

CATALOGUE_PATH = (
    Path(__file__).resolve().parents[1] / "core_specs" / "data" / "questionnaire_catalogue.json"
)


@lru_cache(maxsize=1)
def load_catalogue() -> dict[str, Any]:
    """The questionnaire catalogue (PRD §8)."""
    return json.loads(CATALOGUE_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def catalogue_fields() -> dict[str, dict[str, Any]]:
    """Field id → field definition."""
    return {
        field["id"]: field
        for section in load_catalogue()["sections"]
        for field in section["fields"]
    }


def core_field_ids() -> list[str]:
    """Fields of core sections (one answer per core section completes the questionnaire)."""
    return [field["id"] for s in load_catalogue()["sections"] if s["core"] for field in s["fields"]]


class SalaryPreference(BaseModel):
    """PRD §8.3 salary (defaults: EUR, annual gross)."""

    model_config = ConfigDict(extra="forbid")

    minimum: Optional[float] = Field(default=None, ge=0, le=10_000_000)
    preferred: Optional[float] = Field(default=None, ge=0, le=10_000_000)
    currency: str = "EUR"
    period: str = "annual_gross"

    @model_validator(mode="after")
    def _check(self) -> "SalaryPreference":
        field = catalogue_fields()["salary"]
        if self.currency not in field["currencies"]:
            raise ValueError(f"unknown currency: {self.currency}")
        if self.period not in {p["id"] for p in field["periods"]}:
            raise ValueError(f"unknown salary period: {self.period}")
        if (
            self.minimum is not None
            and self.preferred is not None
            and self.preferred < self.minimum
        ):
            raise ValueError("preferred salary must not be below the minimum")
        return self


_TextList = list[str]


class Preferences(BaseModel):
    """
    Questionnaire answers (stored in ``user_preferences.data``).

    ``None`` or an empty list means "skipped".
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    desired_titles: _TextList = Field(default_factory=list)
    industries: _TextList = Field(default_factory=list)
    employment_types: list[str] = Field(default_factory=list)
    work_modes: list[str] = Field(default_factory=list)
    locations: _TextList = Field(default_factory=list)
    relocation: Optional[str] = None
    company_sizes: list[str] = Field(default_factory=list)
    company_stages: list[str] = Field(default_factory=list)
    culture: list[str] = Field(default_factory=list)
    management_style: list[str] = Field(default_factory=list)
    team_structure: list[str] = Field(default_factory=list)
    hierarchy: Optional[str] = None
    salary: Optional[SalaryPreference] = None
    salary_flexibility: Optional[str] = None
    working_hours: list[str] = Field(default_factory=list)
    overtime: Optional[str] = None
    benefits: list[str] = Field(default_factory=list)
    methodologies: list[str] = Field(default_factory=list)
    values: list[str] = Field(
        default_factory=list, description="Priority order, most important first"
    )
    dealbreakers: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_against_catalogue(self) -> "Preferences":
        fields = catalogue_fields()
        for field_id, definition in fields.items():
            value = getattr(self, field_id)
            kind = definition["type"]
            if kind == "text_list":
                cleaned = list(dict.fromkeys(v.strip() for v in value if v and v.strip()))
                if len(cleaned) > definition.get("max_items", 10) or any(
                    len(v) > 80 for v in cleaned
                ):
                    raise ValueError(
                        f"{field_id}: at most {definition.get('max_items', 10)} entries "
                        "of 80 characters"
                    )
                setattr(self, field_id, cleaned)
            elif kind in ("multi", "ranked", "single"):
                allowed = {option["id"] for option in definition["options"]}
                values = (
                    [value]
                    if kind == "single" and value is not None
                    else (value if kind != "single" else [])
                )
                unknown = [v for v in values if v not in allowed]
                if unknown:
                    raise ValueError(f"{field_id}: unknown option(s) {', '.join(unknown)}")
                if kind != "single":
                    unique = list(dict.fromkeys(values))
                    if kind == "ranked" and len(unique) > definition.get("max_items", 5):
                        raise ValueError(
                            f"{field_id}: choose at most {definition.get('max_items', 5)}"
                        )
                    exclusive = definition.get("exclusive")
                    if exclusive and exclusive in unique and len(unique) > 1:
                        raise ValueError(
                            f"{field_id}: '{exclusive}' can't be combined with other options"
                        )
                    setattr(self, field_id, unique)
        return self

    def core_sections_completed(self) -> bool:
        """True when every core section has at least one answer."""
        data = self.model_dump()
        for section in load_catalogue()["sections"]:
            if section["core"] and not any(data.get(f["id"]) for f in section["fields"]):
                return False
        return True


class ProfileUpdate(BaseModel):
    """Body of PUT /profile (user review and corrections)."""

    model_config = ConfigDict(extra="forbid")

    display_name: Optional[str] = Field(default=None, max_length=120)
    career_goals: Optional[str] = Field(default=None, max_length=2000)
    candidate_profile: Optional[CandidateProfile] = Field(
        default=None,
        description="Full reviewed profile; replaces the stored one and bumps its version.",
    )


class CvStatus(BaseModel):
    """GET /profile/cv (metadata only; the file is never exposed)."""

    id: uuid.UUID
    original_filename: str
    size_bytes: int
    uploaded_at: datetime
    status: Literal["uploaded", "parsed", "failed"]
    parse_error: Optional[str] = None


class Completeness(BaseModel):
    """Onboarding progress shown in the extension."""

    has_cv: bool
    profile_reviewed: bool
    preferences_completed: bool
    percent: int = Field(..., ge=0, le=100)


class ProfileResponse(BaseModel):
    """GET /profile and PUT responses."""

    display_name: Optional[str] = None
    career_goals: Optional[str] = None
    candidate_profile: Optional[dict[str, Any]] = None
    candidate_profile_version: Optional[int] = None
    candidate_profile_reviewed_at: Optional[datetime] = None
    preferences: Optional[dict[str, Any]] = None
    preferences_version: Optional[int] = None
    cv: Optional[CvStatus] = None
    completeness: Completeness
