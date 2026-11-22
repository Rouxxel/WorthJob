"""
#############################################################################
### Client analytics event endpoint file
###
### @file track_event.py
### @author WorthJob team
### @date 2026
#############################################################################

POST /analytics/events: allowlisted client events; works without signing in.
"""

# Third-party imports
from fastapi import APIRouter, Depends, Request

# Other files imports
from src.api_endpoints.dependencies import get_optional_user
from src.core_specs.configuration.config_loader import config_loader
from src.models.history_models import ClientEvent
from src.resources.db.orm import UserOrm
from src.services import history_service
from src.utils.limiter import limiter as SlowLimiter
from src.utils.limiter import user_or_ip_key

"""VARIABLES-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["analytics_events"]
_LIMIT = f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}"

"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


"""ENDPOINT-----------------------------------------------------------"""


@router.post(
    _cfg["endpoint_route"],
    status_code=202,
    summary="Record a client event",
    description="extension_installed, report_viewed or report_shared. No personal data.",
    responses={422: {"description": "`VALIDATION_ERROR`"}, 429: {"description": "`RATE_LIMITED`"}},
)
@SlowLimiter.limit(_LIMIT, key_func=user_or_ip_key)
async def track_event(
    request: Request,  # pylint: disable=unused-argument
    payload: ClientEvent,
    user: UserOrm | None = Depends(get_optional_user),
) -> dict:
    """Record the event (anonymous when not signed in)."""
    return {"recorded": await history_service.track_client_event(user, payload)}
