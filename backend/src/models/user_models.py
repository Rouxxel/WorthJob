"""
#############################################################################
### User models file
###
### @file user_models.py
### @author WorthJob team
### @date 2026
#############################################################################

Pydantic schemas for accounts, following the project split:

    UserBase      -> shared domain fields
    UserCreate    -> registration body (POST /auth/register)
    User          -> the account as exposed internally (with id and flags)
    UserResponse  -> what the API returns (GET /users/me)

Passwords and hashes never appear in any response model.
"""

# Native imports
import uuid
from datetime import datetime
from typing import Optional

# Third-party imports
from pydantic import BaseModel, ConfigDict, Field

# Other files imports
from src.core_specs.configuration.config_loader import config_loader

_PASSWORD_MAX = config_loader["auth"]["password_max_length"]


class UserBase(BaseModel):
    """Domain fields shared by every variant."""

    email: str = Field(..., min_length=3, max_length=254, description="Email address (login name).")


class UserCreate(UserBase):
    """Registration payload."""

    password: str = Field(
        ...,
        min_length=8,
        max_length=_PASSWORD_MAX,
        description=(
            "At least 8 characters with lower- and upper-case letters, a digit and a symbol."
        ),
    )
    display_name: Optional[str] = Field(
        default=None, max_length=120, description="Optional name shown in the extension."
    )


class OnboardingState(BaseModel):
    """Which onboarding steps the user has completed (PRD §4.1)."""

    has_cv: bool = Field(..., description="An active CV is uploaded (Phase 6).")
    preferences_completed: bool = Field(..., description="Core questionnaire sections completed.")


class PlanState(BaseModel):
    """The user's plan and today's analysis usage."""

    id: str = Field(..., description="Plan id: 'free', 'plus', 'pro' or 'mcp'.")
    label: str = Field(..., description="Plan name shown to the user.")
    daily_limit: Optional[int] = Field(
        default=None, description="Analyses per UTC day; null = unlimited."
    )
    used_today: int = Field(
        ..., description="Analyses started today (UTC), including deleted ones."
    )
    remaining_today: Optional[int] = Field(
        default=None, description="Analyses left today; null = unlimited."
    )
    resets_at: datetime = Field(..., description="When the daily count resets (next UTC midnight).")
    upgrade_available: bool = Field(..., description="A paid plan can be offered.")
    upgrade_label: Optional[str] = Field(default=None, description="Name of the paid plan.")
    upgrade_price_eur_month: Optional[float] = Field(
        default=None, description="Paid plan price (EUR/month)."
    )
    features: list[str] = Field(
        default_factory=list, description="Engines in this plan: trust, fit, alignment."
    )
    upgrade_daily_limit: Optional[int] = Field(
        default=None, description="Daily limit of the upgrade plan (null = unlimited)."
    )
    mcp_access: bool = Field(
        default=False, description="True when the plan includes MCP / public API access."
    )
    mcp_limits: Optional[dict[str, int]] = Field(
        default=None,
        description="MCP quota (daily_units, monthly_units, max_concurrent, max_api_keys).",
    )


class User(UserBase):
    """The account with server-managed fields."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(..., description="Server-generated identifier.")
    is_admin: bool = Field(default=False, description="Can access admin analytics.")
    created_at: datetime = Field(..., description="Account creation time (UTC).")


class UserResponse(User):
    """Response for GET /users/me and the auth endpoints."""

    display_name: Optional[str] = Field(default=None, description="Display name, if set.")
    onboarding: OnboardingState = Field(..., description="Onboarding progress.")
    plan: Optional[PlanState] = Field(default=None, description="Plan and today's usage.")
