"""
#############################################################################
### Fit and Alignment LLM schemas file
###
### @file engine_schemas.py
### @author WorthJob team
### @date 2026
#############################################################################

Signals requested from the LLM for the Candidate Fit and Personal Alignment
engines (PRD §6.2, §6.3; plan Phase 7). The model only *classifies*; scores are
computed in ``src/engines`` (ADR-009).
"""

# Native imports
from typing import Literal, Optional

# Third-party imports
from pydantic import Field

# Other files imports
from src.models.llm.clamped import ClampedModel

RequirementState = Literal[
    "confirmed_by_cv", "confirmed_by_user", "partially_met", "not_mentioned", "explicitly_lacking"
]
SOFT_DIMENSIONS = (
    "company_size",
    "company_stage",
    "culture",
    "management_style",
    "team_structure",
    "hierarchy",
    "methodologies",
    "working_hours",
    "overtime",
    "benefits",
    "career_development",
    "role_intent",
)
SoftDimension = Literal[
    "company_size",
    "company_stage",
    "culture",
    "management_style",
    "team_structure",
    "hierarchy",
    "methodologies",
    "working_hours",
    "overtime",
    "benefits",
    "career_development",
    "role_intent",
]
LLM_DEALBREAKERS = Literal[
    "unpaid_overtime",
    "unclear_responsibilities",
    "poor_management",
    "high_turnover",
    "unethical_practices",
]


class RequirementMapping(ClampedModel):
    """How one job requirement relates to the candidate profile."""

    requirement: str = Field(..., max_length=300)
    importance: Literal["must", "nice", "unknown"] = "unknown"
    state: RequirementState
    evidence: Optional[str] = Field(
        default=None,
        max_length=200,
        description="Profile reference, e.g. 'skills: Python' or 'experience[0]'",
    )
    note: Optional[str] = Field(default=None, max_length=300)


class FitMapping(ClampedModel):
    """Output of prompt ``fit_mapping``."""

    requirements: list[RequirementMapping] = Field(default_factory=list, max_length=40)
    seniority_match: Literal["match", "candidate_below", "candidate_above", "unknown"] = "unknown"
    relevant_experience: list[str] = Field(default_factory=list, max_length=10)
    explanation: Optional[str] = Field(default=None, max_length=800)


class DimensionSignal(ClampedModel):
    """One soft alignment dimension, judged only from the advertisement and evidence."""

    dimension: SoftDimension
    status: Literal["match", "conflict", "unknown"]
    detail: str = Field(..., max_length=400)
    evidence_ids: list[str] = Field(default_factory=list, max_length=5)


class DealbreakerSignal(ClampedModel):
    """A user dealbreaker that needs judgement (the rest are checked in code)."""

    id: LLM_DEALBREAKERS
    status: Literal["triggered", "possible", "clear", "unknown"]
    detail: str = Field(..., max_length=400)
    evidence_ids: list[str] = Field(default_factory=list, max_length=5)


class AlignmentSignals(ClampedModel):
    """Output of prompt ``alignment_signals``."""

    dimensions: list[DimensionSignal] = Field(default_factory=list, max_length=20)
    dealbreakers: list[DealbreakerSignal] = Field(default_factory=list, max_length=10)
    intent_summary: Optional[str] = Field(default=None, max_length=600)
