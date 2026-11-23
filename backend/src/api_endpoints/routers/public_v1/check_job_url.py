"""
#############################################################################
### Check URL (v1) endpoint file
###
### @file check_job_url.py
### @author WorthJob team
### @date 2026
#############################################################################

POST /v1/check-url: fast pre-check of a job URL (no research, no quota).
"""

# Native imports
# Third-party imports
from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.api_endpoints.api_key_auth import ApiCaller, require_api_key
from src.api_endpoints.dependencies import get_db
from src.core_specs.configuration.config_loader import config_loader
from src.models.public_models import CheckUrlRequestV1, CheckUrlResultV1
from src.services import public_api_service
from src.utils.limiter import api_key_or_ip_key
from src.utils.limiter import limiter as SlowLimiter

"""VARIABLES-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["v1_check_url"]
_LIMIT = f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}"
_ERRORS = {
    401: {"description": "`API_KEY_REQUIRED`, `API_KEY_INVALID`"},
    403: {"description": "`API_KEY_SCOPE`, `MCP_PLAN_REQUIRED`"},
}

"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


"""ENDPOINT-----------------------------------------------------------"""


@router.post(
    _cfg["endpoint_route"],
    response_model=CheckUrlResultV1,
    summary="Check a job URL",
    description=(
        "Validates the URL, applies WorthJob's safety and site policies and reports whether a "
        "recent result exists. Doesn't fetch the page and doesn't use quota. Scope: "
        "investigations:write."
    ),
    responses=_ERRORS,
)
@SlowLimiter.limit(_LIMIT, key_func=api_key_or_ip_key)
async def check_job_url(
    request: Request,  # pylint: disable=unused-argument
    body: CheckUrlRequestV1,
    caller: ApiCaller = Depends(require_api_key("investigations:write")),
    session: AsyncSession = Depends(get_db),
) -> CheckUrlResultV1:
    """Pre-check a URL."""
    return await public_api_service.check_url(session, caller, body.url)
