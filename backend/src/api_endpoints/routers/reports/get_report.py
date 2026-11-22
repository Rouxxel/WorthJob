"""
#############################################################################
### Report endpoint file
###
### @file get_report.py
### @author WorthJob team
### @date 2026
#############################################################################

GET /reports/{investigation_id}: the report of a completed investigation.
"""

# Native imports
import uuid

# Third-party imports
from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.api_endpoints.dependencies import get_current_user, get_db
from src.core_specs.configuration.config_loader import config_loader
from src.models.report_models import ReportResponse
from src.resources.db.orm import UserOrm
from src.services import investigation_service
from src.utils.limiter import limiter as SlowLimiter
from src.utils.limiter import user_or_ip_key

"""VARIABLES-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["reports_get"]

"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


"""ENDPOINT-----------------------------------------------------------"""


@router.get(
    _cfg["endpoint_route"],
    response_model=ReportResponse,
    summary="Investigation report",
    description="Full report (PRD §11). Placeholder reports set `is_placeholder: true`.",
    responses={
        401: {"description": "`AUTH_REQUIRED` / `AUTH_INVALID_TOKEN` / `AUTH_TOKEN_EXPIRED`"},
        404: {"description": "`INVESTIGATION_NOT_FOUND`"},
        409: {"description": "`REPORT_NOT_READY` (investigation not completed)"},
        429: {"description": "`RATE_LIMITED` (per user)"},
    },
)
@SlowLimiter.limit(
    f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}", key_func=user_or_ip_key
)
async def get_report(
    request: Request,  # pylint: disable=unused-argument
    investigation_id: uuid.UUID,
    user: UserOrm = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> ReportResponse:
    """
    Return a completed investigation's report.

    Parameters:
        request (Request): Incoming request (required by the rate limiter).
        investigation_id (uuid.UUID): Investigation (also the report id).
        user (UserOrm): Authenticated user.
        session (AsyncSession): Database session.

    Returns:
        ReportResponse: The report.
    """
    return await investigation_service.get_report(session, user, investigation_id)
