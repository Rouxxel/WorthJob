"""
#############################################################################
### Analyze endpoint file
###
### @file analyze.py
### @author WorthJob team
### @date 2026
#############################################################################

POST /jobs/analyze: start an investigation of a job advertisement URL.
"""

# Third-party imports
from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.api_endpoints.dependencies import get_current_user, get_db
from src.core_specs.configuration.config_loader import config_loader
from src.models.investigation_models import InvestigationCreate, InvestigationCreated
from src.resources.db.orm import UserOrm
from src.services import investigation_service
from src.services.investigation_runner import InvestigationRunner, get_runner
from src.utils.limiter import limiter as SlowLimiter
from src.utils.limiter import user_or_ip_key

"""VARIABLES-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["jobs_analyze"]

"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


"""ENDPOINT-----------------------------------------------------------"""


@router.post(
    _cfg["endpoint_route"],
    response_model=InvestigationCreated,
    status_code=202,
    summary="Analyze a job advertisement",
    description=(
        "Validates the URL, freezes the user's profile and preference snapshots, and starts the "
        "investigation in the background. Poll `GET /jobs/{investigation_id}/status`."
    ),
    responses={
        400: {"description": "`URL_INVALID`"},
        401: {"description": "`AUTH_REQUIRED` / `AUTH_INVALID_TOKEN` / `AUTH_TOKEN_EXPIRED`"},
        422: {"description": "`VALIDATION_ERROR`"},
        429: {"description": "`RATE_LIMITED` (per user) or `ANALYZE_QUOTA_EXCEEDED` (daily)"},
    },
)
@SlowLimiter.limit(
    f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}", key_func=user_or_ip_key
)
async def analyze(
    request: Request,  # pylint: disable=unused-argument
    payload: InvestigationCreate,
    user: UserOrm = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    runner: InvestigationRunner = Depends(get_runner),
) -> InvestigationCreated:
    """
    Start an investigation.

    Parameters:
        request (Request): Incoming request (required by the rate limiter).
        payload (InvestigationCreate): URL and optional pasted description.
        user (UserOrm): Authenticated user.
        session (AsyncSession): Database session.
        runner (InvestigationRunner): Background runner.

    Returns:
        InvestigationCreated: Investigation id and ``queued`` status.
    """
    return await investigation_service.start(session, user, payload, runner)
