"""
#############################################################################
### Current user endpoint file
###
### @file get_me.py
### @author WorthJob team
### @date 2026
#############################################################################

GET /users/me: the signed-in user's identity and onboarding state.
"""

# Third-party imports
from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.api_endpoints.dependencies import get_current_user, get_db
from src.core_specs.configuration.config_loader import config_loader
from src.models.user_models import UserResponse
from src.resources.db.orm import UserOrm
from src.services import auth_service
from src.utils.limiter import limiter as SlowLimiter
from src.utils.limiter import user_or_ip_key

"""VARIABLES-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["users_me"]

"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


"""ENDPOINT-----------------------------------------------------------"""


@router.get(
    _cfg["endpoint_route"],
    response_model=UserResponse,
    summary="Current user",
    description="Identity, display name and onboarding progress of the signed-in user.",
    responses={
        401: {"description": "`AUTH_REQUIRED`, `AUTH_INVALID_TOKEN` or `AUTH_TOKEN_EXPIRED`"},
        429: {"description": "`RATE_LIMITED` (per user)"},
    },
)
@SlowLimiter.limit(
    f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}", key_func=user_or_ip_key
)
async def get_me(
    request: Request,  # pylint: disable=unused-argument
    user: UserOrm = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> UserResponse:
    """
    Return the signed-in user.

    Parameters:
        request (Request): Incoming request (required by the rate limiter).
        user (UserOrm): Authenticated user.
        session (AsyncSession): Database session.

    Returns:
        UserResponse: The user's public view.
    """
    return await auth_service.build_user_response(session, user)
