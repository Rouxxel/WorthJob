"""
#############################################################################
### History, feedback and analytics models file
###
### @file history_models.py
### @author WorthJob team
### @date 2026
#############################################################################

Request and response bodies for Phase 9 endpoints.
"""

# Native imports
import uuid
from datetime import datetime
from typing import Any, Literal, Optional

# Third-party imports
from pydantic import BaseModel, ConfigDict, Field


class ReportListItem(BaseModel):
    """One row of GET /reports."""

    investigation_id: uuid.UUID
    status: str
    label: Optional[str] = None
    overall_score: Optional[float] = None
    confidence: Optional[str] = None
    trust_score: Optional[int] = None
    fit_score: Optional[int] = None
    alignment_score: Optional[int] = None
    title: Optional[str] = None
    company: Optional[str] = None
    domain: str
    created_at: datetime
    completed_at: Optional[datetime] = None


class ReportList(BaseModel):
    """GET /reports."""

    items: list[ReportListItem]
    total: int
    limit: int
    offset: int


class FeedbackRequest(BaseModel):
    """POST /reports/{id}/feedback (PRD §18)."""

    model_config = ConfigDict(extra="forbid")

    useful: bool = Field(..., description="Was this report useful?")
    changed_decision: Optional[bool] = Field(
        default=None, description="Did it change your decision?"
    )
    inaccurate_finding: bool = Field(
        default=False, description="Did you spot an inaccurate finding?"
    )
    finding_id: Optional[str] = Field(default=None, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$")
    comment: Optional[str] = Field(default=None, max_length=500)


class FeedbackSaved(BaseModel):
    """Feedback response."""

    investigation_id: uuid.UUID
    saved: bool
    updated: bool


class ClientEvent(BaseModel):
    """POST /analytics/events (allowlisted client events)."""

    model_config = ConfigDict(extra="forbid")

    event_name: Literal["extension_installed", "report_viewed", "report_shared"]
    anonymous_install_id: Optional[str] = Field(
        default=None, pattern=r"^[0-9a-fA-F-]{36}$", description="Random UUID generated at install"
    )
    properties: dict[str, Any] = Field(default_factory=dict)


class AccountDeletion(BaseModel):
    """DELETE /users/me body: a typed confirmation."""

    model_config = ConfigDict(extra="forbid")

    confirm: Literal["DELETE"] = Field(..., description='Must be exactly "DELETE"')
