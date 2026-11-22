"""
#############################################################################
### Get CV endpoint file
###
### @file get_cv.py
### @author WorthJob team
### @date 2026
#############################################################################

GET /profile/cv: metadata and parse status of the user's CV.
"""

# Third-party imports
from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.api_endpoints.dependencies import get_current_user, get_db
from src.core_specs.configuration.config_loader import config_loader
from src.models.profile_models import CvStatus
from src.resources.db.orm import UserOrm
from src.services import cv_service
from src.utils.errors import AppError
from src.utils.limiter import limiter as SlowLimiter
from src.utils.limiter import user_or_ip_key

"""VARIABLES-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["profile_cv_get"]

"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


"""ENDPOINT-----------------------------------------------------------"""


@router.get(
    _cfg["endpoint_route"],
    response_model=CvStatus,
    status_code=200,
    summary="CV status",
    description=(
        "Metadata and parse status of your current CV (the file itself is never exposed)."
    ),
    responses={
        401: {"description": "`AUTH_REQUIRED` / `AUTH_INVALID_TOKEN` / `AUTH_TOKEN_EXPIRED`"},
        404: {"description": "`CV_NOT_FOUND`"},
        429: {"description": "`RATE_LIMITED` (per user)"},
    },
)
@SlowLimiter.limit(
    f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}", key_func=user_or_ip_key
)
async def get_cv(
    request: Request,  # pylint: disable=unused-argument
    user: UserOrm = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> CvStatus:
    """CV status for the signed-in user."""
    cv = await cv_service.active_cv(session, user.id)
    if cv is None:
        raise AppError(404, "CV_NOT_FOUND", "You haven't uploaded a CV.")
    return cv_service.to_status(cv)
