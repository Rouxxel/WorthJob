"""
#############################################################################
### Upload CV endpoint file
###
### @file upload_cv.py
### @author WorthJob team
### @date 2026
#############################################################################

POST /profile/cv: upload (or replace) the user's CV; parsing runs in the background.
"""

# Third-party imports
from fastapi import APIRouter, BackgroundTasks, Depends, File, Request, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.api_endpoints.dependencies import get_current_user, get_db
from src.core_specs.configuration.config_loader import config_loader
from src.core_specs.configuration.settings import get_settings
from src.models.profile_models import CvStatus
from src.resources.db.orm import UserOrm
from src.services import cv_service
from src.utils.errors import AppError
from src.utils.limiter import limiter as SlowLimiter
from src.utils.limiter import user_or_ip_key

"""VARIABLES-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["profile_cv_upload"]

"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


"""ENDPOINT-----------------------------------------------------------"""


@router.post(
    _cfg["endpoint_route"],
    response_model=CvStatus,
    status_code=202,
    summary="Upload your CV (PDF)",
    description=(
        "Multipart field `file`: a PDF up to CV_MAX_SIZE_MB and CV_MAX_PAGES. "
        "Replaces any previous CV. Parsing runs in the background; poll `GET /profile/cv`."
    ),
    responses={
        400: {
            "description": (
                "`CV_INVALID_TYPE` / `CV_TOO_LARGE` / `CV_EMPTY` / `CV_ENCRYPTED` / "
                "`CV_TOO_MANY_PAGES` / `CV_UNREADABLE`"
            )
        },
        401: {"description": "`AUTH_REQUIRED` / `AUTH_INVALID_TOKEN` / `AUTH_TOKEN_EXPIRED`"},
        429: {"description": "`RATE_LIMITED` (per user)"},
        503: {"description": "`STORAGE_UNAVAILABLE`"},
    },
)
@SlowLimiter.limit(
    f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}", key_func=user_or_ip_key
)
async def upload_cv(
    request: Request,  # pylint: disable=unused-argument
    background: BackgroundTasks,
    file: UploadFile = File(...),
    user: UserOrm = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> CvStatus:
    """Upload your CV (PDF) for the signed-in user."""
    max_bytes = get_settings().cv_max_size_mb * 1024 * 1024
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise AppError(
            400, "CV_TOO_LARGE", f"The CV must be at most {get_settings().cv_max_size_mb} MB."
        )
    cv = await cv_service.upload(
        session, user, data, file.filename or "cv.pdf", file.content_type or ""
    )
    background.add_task(cv_service.parse, cv.id)
    return cv_service.to_status(cv)
