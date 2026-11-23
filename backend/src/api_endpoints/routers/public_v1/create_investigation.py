"""
#############################################################################
### Create investigation (v1) endpoint file
###
### @file create_investigation.py
### @author WorthJob team
### @date 2026
#############################################################################

POST /v1/investigations: start an evidence-mode investigation (or reuse a recent one).
"""

# Native imports
# Third-party imports
from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.api_endpoints.api_key_auth import ApiCaller, require_api_key
from src.api_endpoints.dependencies import get_db
from src.core_specs.configuration.config_loader import config_loader
from src.models.public_models import InvestigationAcceptedV1, InvestigationRequestV1
from src.services import public_api_service
from src.utils.limiter import api_key_or_ip_key
from src.utils.limiter import limiter as SlowLimiter

"""VARIABLES-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["v1_investigations_create"]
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
    status_code=202,
    response_model=InvestigationAcceptedV1,
    summary="Investigate a job advertisement",
    description=(
        "Starts an evidence-mode investigation (no WorthJob LLM calls) and returns its id; poll "
        "GET /v1/investigations/{id}. A recent result for the same job is returned with 200 and "
        "costs 0 units. Scope: investigations:write."
    ),
    responses={
        **_ERRORS,
        200: {"description": "Reused a recent result (`reused: true`, `report` included)"},
        400: {"description": "`URL_INVALID`, `URL_BLOCKED`, `RETRIEVAL_MANUAL_ONLY`"},
        429: {"description": "`MCP_QUOTA_EXCEEDED`, `MCP_CONCURRENCY_LIMIT`, `RATE_LIMITED`"},
    },
)
@SlowLimiter.limit(_LIMIT, key_func=api_key_or_ip_key)
async def create_investigation(
    request: Request,
    response: Response,
    body: InvestigationRequestV1,
    caller: ApiCaller = Depends(require_api_key("investigations:write")),
    session: AsyncSession = Depends(get_db),
) -> InvestigationAcceptedV1:
    """Start or reuse an investigation."""
    from src.services.investigation_runner import get_runner  # pylint: disable=import-outside-toplevel

    result, status = await public_api_service.create(
        session, caller, body, get_runner(), request.headers.get("x-llm-api-key")
    )
    response.status_code = status
    return result
