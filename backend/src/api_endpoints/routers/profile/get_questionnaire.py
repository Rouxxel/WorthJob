"""
#############################################################################
### Questionnaire endpoint file
###
### @file get_questionnaire.py
### @author WorthJob team
### @date 2026
#############################################################################

GET /profile/questionnaire: the preferences questionnaire catalogue.
"""

# Third-party imports
from fastapi import APIRouter, Depends, Request

# Other files imports
from src.api_endpoints.dependencies import get_current_user
from src.core_specs.configuration.config_loader import config_loader
from src.models.profile_models import load_catalogue
from src.resources.db.orm import UserOrm
from src.utils.limiter import limiter as SlowLimiter
from src.utils.limiter import user_or_ip_key

"""VARIABLES-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["profile_questionnaire"]

"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


"""ENDPOINT-----------------------------------------------------------"""


@router.get(
    _cfg["endpoint_route"],
    response_model=dict,
    status_code=200,
    summary="Questionnaire catalogue",
    description=("Every questionnaire section, field and option id (PRD section 8)."),
    responses={
        401: {"description": "`AUTH_REQUIRED` / `AUTH_INVALID_TOKEN` / `AUTH_TOKEN_EXPIRED`"},
        429: {"description": "`RATE_LIMITED` (per user)"},
    },
)
@SlowLimiter.limit(
    f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}", key_func=user_or_ip_key
)
async def get_questionnaire(
    request: Request,  # pylint: disable=unused-argument
    user: UserOrm = Depends(get_current_user),
) -> dict:
    """Questionnaire catalogue for the signed-in user."""
    del user  # authentication only
    return load_catalogue()
