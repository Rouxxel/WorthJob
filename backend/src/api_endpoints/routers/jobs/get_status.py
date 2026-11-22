"""
#############################################################################
### Investigation status endpoint file
###
### @file get_status.py
### @author WorthJob team
### @date 2026
#############################################################################

GET /jobs/{investigation_id}/status: progress of one of the user's investigations.
"""

# Native imports
import uuid

# Third-party imports
from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.api_endpoints.dependencies import get_current_user, get_db
from src.core_specs.configuration.config_loader import config_loader
from src.models.investigation_models import InvestigationStatusResponse
from src.resources.db.orm import UserOrm
from src.services import investigation_service
from src.utils.limiter import limiter as SlowLimiter
from src.utils.limiter import user_or_ip_key

"""VARIABLES-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["jobs_status"]

"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


"""ENDPOINT-----------------------------------------------------------"""


@router.get(
    _cfg["endpoint_route"],
    response_model=InvestigationStatusResponse,
    summary="Investigation status",
    description=(
        "Status, stage and progress for polling. `report_id` is set once the status is `completed`."
    ),
    responses={
        401: {"description": "`AUTH_REQUIRED` / `AUTH_INVALID_TOKEN` / `AUTH_TOKEN_EXPIRED`"},
        404: {"description": "`INVESTIGATION_NOT_FOUND` (also for other users' investigations)"},
        429: {"description": "`RATE_LIMITED` (per user)"},
    },
)
@SlowLimiter.limit(
    f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}", key_func=user_or_ip_key
)
async def get_status(
    request: Request,  # pylint: disable=unused-argument
    investigation_id: uuid.UUID,
    user: UserOrm = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> InvestigationStatusResponse:
    """
    Return an investigation's status.

    Parameters:
        request (Request): Incoming request (required by the rate limiter).
        investigation_id (uuid.UUID): Investigation to inspect.
        user (UserOrm): Authenticated user.
        session (AsyncSession): Database session.

    Returns:
        InvestigationStatusResponse: Current state.
    """
    return await investigation_service.get_status(session, user, investigation_id)
