"""
#############################################################################
### MCP usage endpoint file
###
### @file api_usage.py
### @author WorthJob team
### @date 2026
#############################################################################

GET /api-keys/usage: MCP / public API usage against the plan's separate quota.
"""

# Third-party imports
from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.api_endpoints.dependencies import get_current_user, get_db
from src.core_specs.configuration.config_loader import config_loader
from src.models.api_key_models import McpUsageResponse
from src.resources.db.orm import UserOrm
from src.services import mcp_quota_service
from src.utils.limiter import limiter as SlowLimiter
from src.utils.limiter import user_or_ip_key

"""VARIABLES-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["api_keys_usage"]
_LIMIT = f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}"

"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


"""ENDPOINT-----------------------------------------------------------"""


@router.get(
    _cfg["endpoint_route"],
    response_model=McpUsageResponse,
    summary="MCP usage",
    description="Units used today and this month, running investigations and the plan's limits.",
    responses={401: {"description": "`AUTH_REQUIRED`"}},
)
@SlowLimiter.limit(_LIMIT, key_func=user_or_ip_key)
async def api_usage(
    request: Request,  # pylint: disable=unused-argument
    user: UserOrm = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> McpUsageResponse:
    """The user's MCP usage."""
    return await mcp_quota_service.usage(session, user)
