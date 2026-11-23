"""
#############################################################################
### Get evidence (v1) endpoint file
###
### @file get_evidence.py
### @author WorthJob team
### @date 2026
#############################################################################

GET /v1/investigations/{investigation_id}/evidence: only the sources (smaller payload).
"""

# Native imports
import uuid

# Third-party imports
from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.api_endpoints.api_key_auth import ApiCaller, require_api_key
from src.api_endpoints.dependencies import get_db
from src.core_specs.configuration.config_loader import config_loader
from src.models.public_models import EvidenceListV1
from src.services import public_api_service
from src.utils.limiter import api_key_or_ip_key
from src.utils.limiter import limiter as SlowLimiter

"""VARIABLES-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["v1_evidence_get"]
_LIMIT = f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}"
_ERRORS = {
    401: {"description": "`API_KEY_REQUIRED`, `API_KEY_INVALID`"},
    403: {"description": "`API_KEY_SCOPE`, `MCP_PLAN_REQUIRED`"},
}

"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


"""ENDPOINT-----------------------------------------------------------"""


@router.get(
    _cfg["endpoint_route"],
    response_model=EvidenceListV1,
    summary="Get an investigation's evidence",
    description="The sources WorthJob read, with short snippets. Scope: investigations:read.",
    responses={**_ERRORS, 404: {"description": "`INVESTIGATION_NOT_FOUND`"}},
)
@SlowLimiter.limit(_LIMIT, key_func=api_key_or_ip_key)
async def get_evidence(
    request: Request,  # pylint: disable=unused-argument
    investigation_id: uuid.UUID,
    caller: ApiCaller = Depends(require_api_key("investigations:read")),
    session: AsyncSession = Depends(get_db),
) -> EvidenceListV1:
    """Evidence only."""
    return await public_api_service.evidence(session, caller, investigation_id)
