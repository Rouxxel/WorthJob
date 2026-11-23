"""
#############################################################################
### List API keys endpoint file
###
### @file list_api_keys.py
### @author WorthJob team
### @date 2026
#############################################################################

GET /api-keys: the user's API keys (never the secrets).
"""

# Third-party imports
from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.api_endpoints.dependencies import get_current_user, get_db
from src.core_specs.configuration.config_loader import config_loader
from src.models.api_key_models import ApiKeyResponse
from src.resources.db.orm import ApiKeyOrm
from src.resources.db.orm import UserOrm
from src.services import api_key_service
from src.utils.limiter import limiter as SlowLimiter
from src.utils.limiter import user_or_ip_key

"""VARIABLES-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["api_keys_list"]
_LIMIT = f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}"

"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


"""ENDPOINT-----------------------------------------------------------"""


def to_response(key: ApiKeyOrm) -> ApiKeyResponse:
    """Public view of a key (no secret, no hash)."""
    return ApiKeyResponse(
        id=key.id,
        name=key.name,
        prefix=key.prefix,
        scopes=list(key.scopes),
        created_at=key.created_at,
        last_used_at=key.last_used_at,
        expires_at=key.expires_at,
        revoked_at=key.revoked_at,
        active=api_key_service.is_active(key),
    )


@router.get(
    _cfg["endpoint_route"],
    response_model=list[ApiKeyResponse],
    summary="List API keys",
    description="All of the user's keys, newest first, including revoked ones (inactive).",
    responses={401: {"description": "`AUTH_REQUIRED`"}},
)
@SlowLimiter.limit(_LIMIT, key_func=user_or_ip_key)
async def list_api_keys(
    request: Request,  # pylint: disable=unused-argument
    user: UserOrm = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[ApiKeyResponse]:
    """List the user's keys."""
    return [to_response(key) for key in await api_key_service.list_keys(session, user)]
