"""
#############################################################################
### OAuth revoke endpoint file
###
### @file revoke.py
### @author WorthJob team
### @date 2026
#############################################################################

POST /oauth/revoke: revoke an access or refresh token (RFC 7009; always 200).
"""

# Third-party imports
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.api_endpoints.dependencies import get_db
from src.core_specs.configuration.config_loader import config_loader
from src.services import oauth_service
from src.utils.limiter import limiter as SlowLimiter

"""VARIABLES-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["oauth_revoke"]
_LIMIT = f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}"
_NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}

"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


"""ENDPOINT-----------------------------------------------------------"""


@router.post(_cfg["endpoint_route"], include_in_schema=False)
@SlowLimiter.limit(_LIMIT)
async def revoke(request: Request, session: AsyncSession = Depends(get_db)) -> JSONResponse:
    """Revoke a token pair."""
    form = await request.form()
    await oauth_service.revoke(session, str(form.get("token", "")))
    return JSONResponse({}, headers=_NO_STORE)
