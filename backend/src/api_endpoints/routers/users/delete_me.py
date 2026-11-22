"""
#############################################################################
### Delete account endpoint file
###
### @file delete_me.py
### @author WorthJob team
### @date 2026
#############################################################################

DELETE /users/me: delete the account and all associated data (GDPR art. 17).
"""

# Third-party imports
from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.api_endpoints.dependencies import get_current_user, get_db
from src.core_specs.configuration.config_loader import config_loader
from src.models.history_models import AccountDeletion
from src.resources.db.orm import UserOrm
from src.services import history_service
from src.utils.limiter import limiter as SlowLimiter
from src.utils.limiter import user_or_ip_key

"""VARIABLES-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["users_delete_me"]
_LIMIT = f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}"

"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


"""ENDPOINT-----------------------------------------------------------"""


@router.delete(
    _cfg["endpoint_route"],
    status_code=204,
    summary="Delete your account and all data",
    description='CV files, profile, preferences, reports and events. Body: {"confirm": "DELETE"}.',
    responses={
        401: {"description": "`AUTH_REQUIRED`"},
        422: {"description": "Missing typed confirmation"},
        503: {"description": "`STORAGE_UNAVAILABLE`"},
    },
)
@SlowLimiter.limit(_LIMIT, key_func=user_or_ip_key)
async def delete_me(
    request: Request,  # pylint: disable=unused-argument
    payload: AccountDeletion,
    user: UserOrm = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> Response:
    """Delete everything belonging to the signed-in user."""
    del payload  # the typed confirmation is validated by the model
    await history_service.delete_account(session, user)
    return Response(status_code=204)
