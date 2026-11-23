"""
#############################################################################
### OAuth token endpoint file
###
### @file token.py
### @author WorthJob team
### @date 2026
#############################################################################

POST /oauth/token: exchange a code (PKCE) or rotate a refresh token for new tokens.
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
_cfg = config_loader["endpoints"]["oauth_token"]
_LIMIT = f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}"
_NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}

"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


"""ENDPOINT-----------------------------------------------------------"""


@router.post(_cfg["endpoint_route"], include_in_schema=False)
@SlowLimiter.limit(_LIMIT)
async def token(request: Request, session: AsyncSession = Depends(get_db)) -> JSONResponse:
    """Token endpoint (form-encoded, public clients)."""
    form = {k: str(v) for k, v in (await request.form()).items()}
    try:
        tokens = await oauth_service.exchange(session, form)
    except oauth_service.OAuthError as error:
        return JSONResponse(
            {"error": error.error, "error_description": error.description},
            error.status,
            headers=_NO_STORE,
        )
    return JSONResponse(tokens, headers=_NO_STORE)
