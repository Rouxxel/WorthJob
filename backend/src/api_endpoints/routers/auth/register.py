"""
#############################################################################
### Register endpoint file
###
### @file register.py
### @author WorthJob team
### @date 2026
#############################################################################

POST /auth/register: create an account and return an access token.
"""

# Third-party imports
from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.api_endpoints.dependencies import get_db
from src.core_specs.configuration.config_loader import config_loader
from src.models.auth_models import RegisterRequest, TokenResponse
from src.services import auth_service
from src.utils.limiter import limiter as SlowLimiter

"""VARIABLES-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["auth_register"]

"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


"""ENDPOINT-----------------------------------------------------------"""


@router.post(
    _cfg["endpoint_route"],
    response_model=TokenResponse,
    status_code=201,
    summary="Create an account",
    description="Registers a user, creates an empty profile and returns an access token.",
    responses={
        400: {"description": "`AUTH_INVALID_EMAIL` or `AUTH_WEAK_PASSWORD`"},
        409: {"description": "`AUTH_EMAIL_TAKEN`"},
        422: {"description": "`VALIDATION_ERROR` (missing or too long fields)"},
        429: {"description": "`RATE_LIMITED`"},
    },
)
@SlowLimiter.limit(f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}")
async def register(
    request: Request,  # pylint: disable=unused-argument
    payload: RegisterRequest,
    session: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """
    Register a new account.

    Parameters:
        request (Request): Incoming request (required by the rate limiter).
        payload (RegisterRequest): Email, password and optional display name.
        session (AsyncSession): Database session.

    Returns:
        TokenResponse: Access token and the created user.
    """
    return await auth_service.register(session, payload)
