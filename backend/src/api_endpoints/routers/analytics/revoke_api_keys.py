"""
#############################################################################
### Admin revoke API keys endpoint file
###
### @file revoke_api_keys.py
### @author WorthJob team
### @date 2026
#############################################################################

POST /analytics/admin/revoke-api-keys: revoke every API key of an account (abuse control).
"""

# Third-party imports
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.api_endpoints.dependencies import get_db, require_admin
from src.core_specs.configuration.config_loader import config_loader
from src.resources.db.orm import UserOrm
from src.services import api_key_service
from src.utils.custom_logger import log_handler
from src.utils.limiter import limiter as SlowLimiter
from src.utils.limiter import user_or_ip_key

"""VARIABLES-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["analytics_admin_revoke_keys"]
_LIMIT = f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}"


class RevokeKeysRequest(BaseModel):
    """Body: the account whose keys to revoke."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(..., min_length=3, max_length=254, description="Account email.")


class RevokeKeysResponse(BaseModel):
    """How many keys were revoked."""

    revoked: int = Field(..., description="Active keys revoked (0 for an unknown account).")


"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


"""ENDPOINT-----------------------------------------------------------"""


@router.post(
    _cfg["endpoint_route"],
    response_model=RevokeKeysResponse,
    summary="Revoke an account's API keys (admin)",
    description="Stops all public API / MCP access of an account immediately. Admins only.",
    responses={401: {"description": "`AUTH_REQUIRED`"}, 403: {"description": "`FORBIDDEN`"}},
)
@SlowLimiter.limit(_LIMIT, key_func=user_or_ip_key)
async def revoke_api_keys(
    request: Request,  # pylint: disable=unused-argument
    body: RevokeKeysRequest,
    admin: UserOrm = Depends(require_admin),
    session: AsyncSession = Depends(get_db),
) -> RevokeKeysResponse:
    """Revoke all of an account's active keys."""
    revoked = await api_key_service.revoke_all_for_email(session, body.email)
    log_handler.warning("Admin %s revoked %d API key(s) of an account", admin.id, revoked)
    return RevokeKeysResponse(revoked=revoked)
