"""
#############################################################################
### API key models file
###
### @file api_key_models.py
### @author WorthJob team
### @date 2026
#############################################################################

Request and response models for API keys (``/api-keys``) and MCP usage (ADR-0020, ADR-0021).
"""

# Native imports
import uuid
from datetime import datetime
from typing import Literal, Optional

# Third-party imports
from pydantic import BaseModel, ConfigDict, Field

"""VARIABLES-----------------------------------------------------------"""
Scope = Literal["investigations:read", "investigations:write"]


class ApiKeyCreate(BaseModel):
    """Body of POST /api-keys."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=60, description="A label, e.g. 'n8n job flow'.")
    scopes: Optional[list[Scope]] = Field(
        default=None, min_length=1, description="Defaults to both read and write."
    )


class ApiKeyResponse(BaseModel):
    """An API key as listed (never includes the secret or its hash)."""

    id: uuid.UUID = Field(..., description="Key id (used to revoke it).")
    name: str = Field(..., description="Label.")
    prefix: str = Field(..., description="First characters of the key, to recognise it.")
    scopes: list[str] = Field(..., description="Granted scopes.")
    created_at: datetime = Field(..., description="Creation time.")
    last_used_at: Optional[datetime] = Field(default=None, description="Last successful use.")
    expires_at: Optional[datetime] = Field(default=None, description="Expiry, if any.")
    revoked_at: Optional[datetime] = Field(default=None, description="Revocation time, if revoked.")
    active: bool = Field(..., description="Not revoked and not expired.")


class ApiKeyCreated(ApiKeyResponse):
    """Response of POST /api-keys: includes the secret, shown this one time only."""

    secret: str = Field(..., description="The API key. Store it now: it can't be shown again.")


class McpUsageResponse(BaseModel):
    """GET /api-keys/usage: MCP / public API usage against the plan's separate quota."""

    mcp_access: bool = Field(..., description="Whether the plan includes MCP access.")
    units_today: int = Field(..., description="Investigation units used today (UTC).")
    units_month: int = Field(..., description="Units used this calendar month (UTC).")
    running: int = Field(..., description="API investigations currently running.")
    daily_units: Optional[int] = Field(default=None, description="Daily limit.")
    monthly_units: Optional[int] = Field(default=None, description="Monthly limit.")
    max_concurrent: Optional[int] = Field(default=None, description="Concurrent investigations.")
    max_api_keys: Optional[int] = Field(default=None, description="Active keys allowed.")
    resets_daily_at: datetime = Field(..., description="Next daily reset (midnight UTC).")
    resets_monthly_at: datetime = Field(..., description="Next monthly reset.")
