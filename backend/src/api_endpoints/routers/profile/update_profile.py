"""
#############################################################################
### Update profile endpoint file
###
### @file update_profile.py
### @author WorthJob team
### @date 2026
#############################################################################

PUT /profile: save the user's profile edits and reviewed candidate profile.
"""

# Third-party imports
from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.api_endpoints.dependencies import get_current_user, get_db
from src.core_specs.configuration.config_loader import config_loader
from src.models.profile_models import ProfileResponse, ProfileUpdate
from src.resources.db.orm import UserOrm
from src.services import profile_service
from src.utils.limiter import limiter as SlowLimiter
from src.utils.limiter import user_or_ip_key

"""VARIABLES-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["profile_update"]

"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


"""ENDPOINT-----------------------------------------------------------"""


@router.put(
    _cfg["endpoint_route"],
    response_model=ProfileResponse,
    status_code=200,
    summary="Edit your profile",
    description=(
        "Edit display name and career goals, and save the reviewed candidate profile "
        "(including skills you explicitly don't have). Bumps the profile version."
    ),
    responses={
        401: {"description": "`AUTH_REQUIRED` / `AUTH_INVALID_TOKEN` / `AUTH_TOKEN_EXPIRED`"},
        422: {"description": "`VALIDATION_ERROR` (including protected characteristics)"},
        429: {"description": "`RATE_LIMITED` (per user)"},
    },
)
@SlowLimiter.limit(
    f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}", key_func=user_or_ip_key
)
async def update_profile(
    request: Request,  # pylint: disable=unused-argument
    payload: ProfileUpdate,
    user: UserOrm = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> ProfileResponse:
    """Edit your profile for the signed-in user."""
    return await profile_service.update_profile(session, user, payload)
