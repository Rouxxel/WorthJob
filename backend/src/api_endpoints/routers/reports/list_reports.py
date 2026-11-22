"""
#############################################################################
### List reports endpoint file
###
### @file list_reports.py
### @author WorthJob team
### @date 2026
#############################################################################

GET /reports: the signed-in user's investigation history (newest first).
"""

# Third-party imports
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.api_endpoints.dependencies import get_current_user, get_db
from src.core_specs.configuration.config_loader import config_loader
from src.models.history_models import ReportList
from src.resources.db.orm import UserOrm
from src.services import history_service
from src.utils.limiter import limiter as SlowLimiter
from src.utils.limiter import user_or_ip_key

"""VARIABLES-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["reports_list"]
_LIMIT = f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}"

"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


"""ENDPOINT-----------------------------------------------------------"""


@router.get(
    _cfg["endpoint_route"],
    response_model=ReportList,
    summary="Your reports",
    description="Paginated history: label, scores, job title/company, dates and status.",
    responses={401: {"description": "`AUTH_REQUIRED`"}, 429: {"description": "`RATE_LIMITED`"}},
)
@SlowLimiter.limit(_LIMIT, key_func=user_or_ip_key)
async def list_reports(
    request: Request,  # pylint: disable=unused-argument
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: UserOrm = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> ReportList:
    """Return one page of the user's reports."""
    return await history_service.list_reports(session, user, limit, offset)
