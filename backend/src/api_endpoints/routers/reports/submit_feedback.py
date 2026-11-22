"""
#############################################################################
### Report feedback endpoint file
###
### @file submit_feedback.py
### @author WorthJob team
### @date 2026
#############################################################################

POST /reports/{investigation_id}/feedback: feedback on a completed report (PRD §18).
"""

# Native imports
import uuid

# Third-party imports
from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.api_endpoints.dependencies import get_current_user, get_db
from src.core_specs.configuration.config_loader import config_loader
from src.models.history_models import FeedbackRequest, FeedbackSaved
from src.resources.db.orm import UserOrm
from src.services import history_service
from src.utils.limiter import limiter as SlowLimiter
from src.utils.limiter import user_or_ip_key

"""VARIABLES-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["reports_feedback"]
_LIMIT = f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}"

"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


"""ENDPOINT-----------------------------------------------------------"""


@router.post(
    _cfg["endpoint_route"],
    response_model=FeedbackSaved,
    status_code=201,
    summary="Give feedback on a report",
    description="Useful? Changed your decision? Inaccurate finding? Replaces earlier feedback.",
    responses={
        401: {"description": "`AUTH_REQUIRED`"},
        404: {"description": "`INVESTIGATION_NOT_FOUND`"},
        409: {"description": "`REPORT_NOT_READY`"},
    },
)
@SlowLimiter.limit(_LIMIT, key_func=user_or_ip_key)
async def submit_feedback(
    request: Request,  # pylint: disable=unused-argument
    investigation_id: uuid.UUID,
    payload: FeedbackRequest,
    user: UserOrm = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> FeedbackSaved:
    """Save the user's feedback."""
    return await history_service.submit_feedback(session, user, investigation_id, payload)
