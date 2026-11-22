"""
#############################################################################
### Health endpoint file
###
### @file health_endpoint.py
### @author WorthJob team
### @date 2026
#############################################################################

Health check used by Docker, ``scripts/deploy_local`` and the extension's
connection diagnostic. Reports the status of the database (Supabase) and the
optional Redis cache. Always returns 200 so callers can read the details;
``status`` is "degraded" when the database is not reachable.
"""

# Third-party imports
from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

# Other files imports
from src.core_specs.configuration.config_loader import config_loader
from src.core_specs.configuration.settings import get_settings
from src.resources.cache.redis_client import get_redis_status
from src.resources.db.engine import check_database
from src.utils.limiter import limiter as SlowLimiter

"""VARIABLES-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["health_endpoint"]


class HealthResponse(BaseModel):
    """Health check payload."""

    status: str = Field(..., description='"ok" or "degraded" (database not reachable).')
    db: str = Field(..., description='"ok", "unavailable" or "not_configured".')
    redis: str = Field(..., description='"disabled", "connected" or "unavailable".')
    version: str = Field(..., description="WorthJob version (repository VERSION file).")


"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


"""ENDPOINT-----------------------------------------------------------"""


@router.get(
    _cfg["endpoint_route"],
    response_model=HealthResponse,
    summary="Service health",
    description="Reports API, database and cache status. Never includes configuration values.",
)
@SlowLimiter.limit(f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}")
async def health_endpoint(request: Request) -> HealthResponse:  # pylint: disable=unused-argument
    """
    Return the health of the API and its dependencies.

    Parameters:
        request (Request): Incoming request (required by the rate limiter).

    Returns:
        HealthResponse: Component statuses and the product version.
    """
    db_status = await check_database(config_loader["health"]["db_check_timeout_seconds"])
    return HealthResponse(
        status="ok" if db_status == "ok" else "degraded",
        db=db_status,
        redis=get_redis_status(),
        version=get_settings().version,
    )
