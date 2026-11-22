"""
#############################################################################
### Manual input endpoint file
###
### @file submit_manual_input.py
### @author WorthJob team
### @date 2026
#############################################################################

POST /jobs/{investigation_id}/manual-input: provide the job description when
the page couldn't be read (``needs_manual_input``) and resume the analysis.
"""

# Native imports
import uuid

# Third-party imports
from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.api_endpoints.dependencies import get_current_user, get_db
from src.core_specs.configuration.config_loader import config_loader
from src.models.investigation_models import InvestigationCreated, ManualInputRequest
from src.resources.db.orm import UserOrm
from src.services import investigation_service
from src.services.investigation_runner import InvestigationRunner, get_runner
from src.utils.limiter import limiter as SlowLimiter
from src.utils.limiter import user_or_ip_key

"""VARIABLES-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["jobs_manual_input"]

"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


"""ENDPOINT-----------------------------------------------------------"""


@router.post(
    _cfg["endpoint_route"],
    response_model=InvestigationCreated,
    status_code=202,
    summary="Provide the job description manually",
    description=(
        "For investigations in `needs_manual_input`: stores the pasted description on this "
        "investigation only and resumes the analysis. Poll the status again."
    ),
    responses={
        401: {"description": "`AUTH_REQUIRED` / `AUTH_INVALID_TOKEN` / `AUTH_TOKEN_EXPIRED`"},
        404: {"description": "`INVESTIGATION_NOT_FOUND`"},
        409: {"description": "`MANUAL_INPUT_NOT_EXPECTED`"},
        422: {"description": "`VALIDATION_ERROR` (empty or longer than 30,000 characters)"},
        429: {"description": "`RATE_LIMITED` (per user)"},
    },
)
@SlowLimiter.limit(
    f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}", key_func=user_or_ip_key
)
async def submit_manual_input(
    request: Request,  # pylint: disable=unused-argument
    investigation_id: uuid.UUID,
    payload: ManualInputRequest,
    user: UserOrm = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    runner: InvestigationRunner = Depends(get_runner),
) -> InvestigationCreated:
    """
    Resume an investigation with a pasted description.

    Parameters:
        request (Request): Incoming request (required by the rate limiter).
        investigation_id (uuid.UUID): Investigation waiting for input.
        payload (ManualInputRequest): The pasted job description.
        user (UserOrm): Authenticated user.
        session (AsyncSession): Database session.
        runner (InvestigationRunner): Background runner.

    Returns:
        InvestigationCreated: The investigation id, now ``queued`` again.
    """
    return await investigation_service.submit_manual_input(
        session, user, investigation_id, payload, runner
    )
