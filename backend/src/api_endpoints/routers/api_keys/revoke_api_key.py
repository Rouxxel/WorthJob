"""
#############################################################################
### Revoke API key endpoint file
###
### @file revoke_api_key.py
### @author WorthJob team
### @date 2026
#############################################################################

DELETE /api-keys/{key_id}: revoke one of the user's API keys.
"""

# Native imports
import uuid

# Third-party imports
from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.api_endpoints.dependencies import get_current_user, get_db
from src.core_specs.configuration.config_loader import config_loader
from src.resources.db.orm import UserOrm
from src.services import api_key_service
from src.utils.limiter import limiter as SlowLimiter
from src.utils.limiter import user_or_ip_key

"""VARIABLES-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["api_keys_revoke"]
_LIMIT = f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}"

"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


"""ENDPOINT-----------------------------------------------------------"""


@router.delete(
    _cfg["endpoint_route"],
    status_code=204,
    summary="Revoke an API key",
    description="The key stops working immediately. Revoking twice is harmless.",
    responses={
        401: {"description": "`AUTH_REQUIRED`"},
        404: {"description": "`API_KEY_NOT_FOUND`"},
    },
)
@SlowLimiter.limit(_LIMIT, key_func=user_or_ip_key)
async def revoke_api_key(
    request: Request,  # pylint: disable=unused-argument
    key_id: uuid.UUID,
    user: UserOrm = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> Response:
    """Revoke a key."""
    await api_key_service.revoke_key(session, user, key_id)
    return Response(status_code=204)
