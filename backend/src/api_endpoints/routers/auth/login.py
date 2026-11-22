"""
#############################################################################
### Login endpoint file
###
### @file login.py
### @author WorthJob team
### @date 2026
#############################################################################

POST /auth/login: verify credentials and return an access token.
"""

# Third-party imports
from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.api_endpoints.dependencies import get_db
from src.core_specs.configuration.config_loader import config_loader
from src.models.auth_models import LoginRequest, TokenResponse
from src.services import auth_service
from src.utils.limiter import limiter as SlowLimiter

"""VARIABLES-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["auth_login"]

"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


"""ENDPOINT-----------------------------------------------------------"""


@router.post(
    _cfg["endpoint_route"],
    response_model=TokenResponse,
    summary="Sign in",
    description=(
        "Returns an access token. Every failure (unknown email, wrong password, temporary "
        "lockout) returns the same `AUTH_INVALID_CREDENTIALS` response."
    ),
    responses={
        401: {"description": "`AUTH_INVALID_CREDENTIALS`"},
        422: {"description": "`VALIDATION_ERROR`"},
        429: {"description": "`RATE_LIMITED` (per IP)"},
    },
)
@SlowLimiter.limit(f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}")
async def login(
    request: Request,  # pylint: disable=unused-argument
    payload: LoginRequest,
    session: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """
    Sign a user in.

    Parameters:
        request (Request): Incoming request (required by the rate limiter).
        payload (LoginRequest): Email and password.
        session (AsyncSession): Database session.

    Returns:
        TokenResponse: Access token and the user.
    """
    return await auth_service.login(session, payload)
