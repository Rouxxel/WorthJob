"""
#############################################################################
### Update preferences endpoint file
###
### @file update_preferences.py
### @author WorthJob team
### @date 2026
#############################################################################

PUT /profile/preferences: save questionnaire answers (explicit user action only).
"""

# Third-party imports
from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.api_endpoints.dependencies import get_current_user, get_db
from src.core_specs.configuration.config_loader import config_loader
from src.models.profile_models import Preferences, ProfileResponse
from src.resources.db.orm import UserOrm
from src.services import profile_service
from src.utils.limiter import limiter as SlowLimiter
from src.utils.limiter import user_or_ip_key

"""VARIABLES-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["profile_preferences"]

"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


"""ENDPOINT-----------------------------------------------------------"""


@router.put(
    _cfg["endpoint_route"],
    response_model=ProfileResponse,
    status_code=200,
    summary="Save your preferences",
    description=(
        "Replace your questionnaire answers. Every field is optional; "
        "option ids must exist in the catalogue."
    ),
    responses={
        401: {"description": "`AUTH_REQUIRED` / `AUTH_INVALID_TOKEN` / `AUTH_TOKEN_EXPIRED`"},
        422: {"description": "`VALIDATION_ERROR` (unknown option ids, too many entries)"},
        429: {"description": "`RATE_LIMITED` (per user)"},
    },
)
@SlowLimiter.limit(
    f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}", key_func=user_or_ip_key
)
async def update_preferences(
    request: Request,  # pylint: disable=unused-argument
    payload: Preferences,
    user: UserOrm = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> ProfileResponse:
    """Save your preferences for the signed-in user."""
    return await profile_service.update_preferences(session, user, payload)
