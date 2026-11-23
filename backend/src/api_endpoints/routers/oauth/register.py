"""
#############################################################################
### OAuth register endpoint file
###
### @file register.py
### @author WorthJob team
### @date 2026
#############################################################################

POST /oauth/register: dynamic client registration (RFC 7591) for MCP hosts (public clients).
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
_cfg = config_loader["endpoints"]["oauth_register"]
_LIMIT = f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}"
_NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}

"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


"""ENDPOINT-----------------------------------------------------------"""


@router.post(_cfg["endpoint_route"], status_code=201, include_in_schema=False)
@SlowLimiter.limit(_LIMIT)
async def register(request: Request, session: AsyncSession = Depends(get_db)) -> JSONResponse:
    """Register a public client and return its client_id."""
    try:
        body = await request.json()
        if not isinstance(body, dict):
            raise ValueError
    except ValueError:
        return JSONResponse(
            {"error": "invalid_client_metadata", "error_description": "Send a JSON object."}, 400
        )
    try:
        client = await oauth_service.register_client(session, body)
    except oauth_service.OAuthError as error:
        return JSONResponse(
            {"error": error.error, "error_description": error.description}, error.status
        )
    return JSONResponse(client, 201, headers=_NO_STORE)
