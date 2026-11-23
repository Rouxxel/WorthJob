"""
#############################################################################
### API key authentication file
###
### @file api_key_auth.py
### @author WorthJob team
### @date 2026
#############################################################################

FastAPI dependency for the public API (``/v1``): ``Authorization: Bearer wj_live_…`` (ADR-0020).

User JWTs are rejected here, and API keys are rejected by the extension endpoints, so the two
credential types never overlap.
"""

# Native imports
from dataclasses import dataclass
from typing import Optional

# Third-party imports
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.api_endpoints.dependencies import get_db
from src.resources.db.orm import ApiKeyOrm, UserOrm
from src.services import api_key_service
from src.utils.errors import AppError

"""VARIABLES-----------------------------------------------------------"""
_api_key_bearer = HTTPBearer(
    auto_error=False, scheme_name="ApiKey", description="WorthJob API key (wj_live_…)"
)


@dataclass
class ApiCaller:
    """The authenticated API key and its owner."""

    key: Optional[ApiKeyOrm]
    user: UserOrm


"""METHODS-----------------------------------------------------------"""


def require_api_key(scope: str):
    """
    Build a dependency that authenticates an API key with ``scope``.

    Parameters:
        scope (str): ``investigations:read`` or ``investigations:write``.

    Returns:
        A FastAPI dependency returning ``ApiCaller``.
    """

    async def dependency(
        request: Request,
        credentials: HTTPAuthorizationCredentials | None = Depends(_api_key_bearer),
        session: AsyncSession = Depends(get_db),
    ) -> ApiCaller:
        if credentials is None or credentials.scheme.lower() != "bearer":
            raise AppError(
                401,
                "API_KEY_REQUIRED",
                "Send your WorthJob API key as 'Authorization: Bearer wj_live_…'.",
            )
        client = request.client.host if request.client else None
        key, user = await api_key_service.authenticate(
            session, credentials.credentials.strip(), client
        )
        if scope not in (key.scopes or []):
            raise AppError(403, "API_KEY_SCOPE", f"This API key doesn't have the '{scope}' scope.")
        request.state.api_key_id = str(key.id)
        return ApiCaller(key=key, user=user)

    return dependency
