"""
#############################################################################
### Delete CV endpoint file
###
### @file delete_cv.py
### @author WorthJob team
### @date 2026
#############################################################################

DELETE /profile/cv: delete the user's CV files, records and candidate profile.
"""

# Third-party imports
from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.api_endpoints.dependencies import get_current_user, get_db
from src.core_specs.configuration.config_loader import config_loader
from src.resources.db.orm import UserOrm
from src.services import cv_service
from src.utils.limiter import limiter as SlowLimiter
from src.utils.limiter import user_or_ip_key

"""VARIABLES-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["profile_cv_delete"]

"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


"""ENDPOINT-----------------------------------------------------------"""


@router.delete(
    _cfg["endpoint_route"],
    status_code=204,
    summary="Delete your CV",
    description=(
        "Deletes the stored file(s), CV records and the candidate profile derived from it."
    ),
    responses={
        401: {"description": "`AUTH_REQUIRED` / `AUTH_INVALID_TOKEN` / `AUTH_TOKEN_EXPIRED`"},
        404: {"description": "`CV_NOT_FOUND`"},
        429: {"description": "`RATE_LIMITED` (per user)"},
        503: {"description": "`STORAGE_UNAVAILABLE`"},
    },
)
@SlowLimiter.limit(
    f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}", key_func=user_or_ip_key
)
async def delete_cv(
    request: Request,  # pylint: disable=unused-argument
    user: UserOrm = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> Response:
    """Delete your CV for the signed-in user."""
    await cv_service.delete_cv(session, user)
    return Response(status_code=204)
