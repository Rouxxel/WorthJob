"""
#############################################################################
### Admin metrics endpoint file
###
### @file admin_metrics.py
### @author WorthJob team
### @date 2026
#############################################################################

GET /analytics/admin: product metrics for admins (PRD §18).
"""

# Third-party imports
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.api_endpoints.dependencies import get_db, require_admin
from src.core_specs.configuration.config_loader import config_loader
from src.resources.db.orm import UserOrm
from src.services import history_service
from src.utils.limiter import limiter as SlowLimiter
from src.utils.limiter import user_or_ip_key

"""VARIABLES-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["analytics_admin"]
_LIMIT = f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}"

"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


"""ENDPOINT-----------------------------------------------------------"""


@router.get(
    _cfg["endpoint_route"],
    summary="Product metrics (admin)",
    description="Users, scans, completion, onboarding, usefulness; test accounts excluded.",
    responses={401: {"description": "`AUTH_REQUIRED`"}, 403: {"description": "`FORBIDDEN`"}},
)
@SlowLimiter.limit(_LIMIT, key_func=user_or_ip_key)
async def admin_metrics(
    request: Request,  # pylint: disable=unused-argument
    include_test: bool = Query(False),
    window_days: int = Query(30, ge=1, le=365),
    user: UserOrm = Depends(require_admin),
    session: AsyncSession = Depends(get_db),
) -> dict:
    """Return the metrics."""
    del user  # admin check only
    return await history_service.admin_metrics(session, include_test, window_days)
