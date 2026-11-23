"""
#############################################################################
### Contract schema (v1) endpoint file
###
### @file get_schema.py
### @author WorthJob team
### @date 2026
#############################################################################

GET /v1/schema/investigation.json: the JSON Schema of EvidenceReportV1 (public).
"""

# Third-party imports
from fastapi import APIRouter, Request

# Other files imports
from src.core_specs.configuration.config_loader import config_loader
from src.models.public_models import EvidenceReportV1
from src.utils.limiter import limiter as SlowLimiter

"""VARIABLES-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["v1_schema"]
_LIMIT = f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}"

"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


"""ENDPOINT-----------------------------------------------------------"""


@router.get(
    _cfg["endpoint_route"],
    summary="Result contract (JSON Schema)",
    description="The JSON Schema of EvidenceReportV1 (schema_version 1). No authentication.",
)
@SlowLimiter.limit(_LIMIT)
async def get_schema(request: Request) -> dict:  # pylint: disable=unused-argument
    """Return the contract schema."""
    return EvidenceReportV1.model_json_schema()
