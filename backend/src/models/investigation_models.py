"""
#############################################################################
### Investigation models file
###
### @file investigation_models.py
### @author WorthJob team
### @date 2026
#############################################################################

Request and response bodies for POST /jobs/analyze and GET /jobs/{id}/status
(plan §4.2 state machine).
"""

# Native imports
import uuid
from datetime import datetime
from typing import Literal, Optional

# Third-party imports
from pydantic import BaseModel, Field

# Other files imports
from src.core_specs.configuration.config_loader import config_loader

_cfg = config_loader["investigations"]

InvestigationStatus = Literal[
    "queued",
    "fetching",
    "extracting",
    "researching",
    "analyzing",
    "scoring",
    "completed",
    "needs_manual_input",
    "failed",
]
TERMINAL_STATUSES = frozenset({"completed", "failed", "needs_manual_input"})


class InvestigationCreate(BaseModel):
    """Body of POST /jobs/analyze."""

    url: str = Field(
        ...,
        min_length=1,
        max_length=_cfg["url_max_length"],
        description="Job advertisement URL (http or https).",
    )
    job_description: Optional[str] = Field(
        default=None,
        max_length=_cfg["manual_description_max_chars"],
        description="Optional pasted job description (used when the page can't be retrieved).",
    )
    description_source: Literal["paste", "page"] = Field(
        default="paste",
        description=(
            "Where job_description came from: 'paste' (typed or pasted by the user) or 'page' "
            "(read by the extension from the page open in the user's browser, 'Analyze this page')."
        ),
    )


class ManualInputRequest(BaseModel):
    """Body of POST /jobs/{investigation_id}/manual-input."""

    job_description: str = Field(
        ...,
        min_length=1,
        max_length=_cfg["manual_description_max_chars"],
        description="The full job advertisement text, pasted by the user.",
    )


class InvestigationCreated(BaseModel):
    """202 response of POST /jobs/analyze."""

    investigation_id: uuid.UUID = Field(
        ..., description="Use it to poll status and open the report."
    )
    status: InvestigationStatus = Field(..., description="Initial status (always `queued`).")


class InvestigationStatusResponse(BaseModel):
    """Polling response of GET /jobs/{investigation_id}/status."""

    investigation_id: uuid.UUID
    status: InvestigationStatus
    stage: Optional[str] = Field(default=None, description="Current pipeline stage, if running.")
    stage_label: str = Field(..., description="Human-readable progress text for the extension.")
    progress_pct: int = Field(..., ge=0, le=100)
    report_id: Optional[uuid.UUID] = Field(
        default=None, description="Set when the report is ready (same as the investigation id)."
    )
    error_code: Optional[str] = Field(
        default=None, description="Stable code when status is failed."
    )
    error_message_public: Optional[str] = Field(
        default=None, description="Safe message to display."
    )
    created_at: datetime
    updated_at: datetime
