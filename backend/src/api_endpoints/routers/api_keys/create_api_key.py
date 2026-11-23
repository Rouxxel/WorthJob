"""
#############################################################################
### Create API key endpoint file
###
### @file create_api_key.py
### @author WorthJob team
### @date 2026
#############################################################################

POST /api-keys: create an API key for the public API and MCP (MCP plan or admins).
"""

# Third-party imports
from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.api_endpoints.dependencies import get_current_user, get_db
from src.core_specs.configuration.config_loader import config_loader
from src.models.api_key_models import ApiKeyCreate, ApiKeyCreated
from src.api_endpoints.routers.api_keys.list_api_keys import to_response
from src.resources.db.orm import UserOrm
from src.services import api_key_service
from src.utils.limiter import limiter as SlowLimiter
from src.utils.limiter import user_or_ip_key

"""VARIABLES-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["api_keys_create"]
_LIMIT = f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}"

"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


"""ENDPOINT-----------------------------------------------------------"""


@router.post(
    _cfg["endpoint_route"],
    status_code=201,
    response_model=ApiKeyCreated,
    summary="Create an API key",
    description="Returns the secret once: store it now. Requires a plan with MCP access.",
    responses={
        401: {"description": "`AUTH_REQUIRED`"},
        403: {"description": "`MCP_PLAN_REQUIRED`"},
        409: {"description": "`API_KEY_LIMIT`"},
        503: {"description": "`API_KEYS_UNAVAILABLE`"},
    },
)
@SlowLimiter.limit(_LIMIT, key_func=user_or_ip_key)
async def create_api_key(
    request: Request,  # pylint: disable=unused-argument
    body: ApiKeyCreate,
    user: UserOrm = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> ApiKeyCreated:
    """Create a key; the secret is in this response only."""
    key, secret = await api_key_service.create_key(session, user, body.name, body.scopes)
    return ApiKeyCreated(**to_response(key).model_dump(), secret=secret)
