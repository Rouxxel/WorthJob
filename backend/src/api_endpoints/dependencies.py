"""
#############################################################################
### Endpoint dependencies file
###
### @file dependencies.py
### @author WorthJob team
### @date 2026
#############################################################################

Shared FastAPI dependencies:

* ``get_db``: an ``AsyncSession`` per request (503 when the database is not configured).
* ``get_current_user``: the authenticated, active user from the Bearer token.
* ``require_admin``: like ``get_current_user`` but admins only.
"""

# Native imports
import uuid
from collections.abc import AsyncIterator

# Third-party imports
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.resources.db.engine import get_sessionmaker
from src.resources.db.orm import UserOrm
from src.resources.db.repositories.user_repository import UserRepository
from src.utils.errors import AppError
from src.utils.security import decode_access_token

"""VARIABLES-----------------------------------------------------------"""
_bearer = HTTPBearer(auto_error=False, description="Access token from POST /auth/login")


"""METHODS-----------------------------------------------------------"""


async def get_db() -> AsyncIterator[AsyncSession]:
    """
    Yield a database session for one request.

    Raises:
        AppError: 503 ``DB_UNAVAILABLE`` when ``DATABASE_URL`` is not configured.
    """
    sessionmaker = get_sessionmaker()
    if sessionmaker is None:
        raise AppError(
            503, "DB_UNAVAILABLE", "The database is not available. Please try again later."
        )
    async with sessionmaker() as session:
        yield session


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    session: AsyncSession = Depends(get_db),
) -> UserOrm:
    """
    Resolve the authenticated user.

    Raises:
        AppError: 401 ``AUTH_REQUIRED`` (no token), ``AUTH_INVALID_TOKEN`` /
            ``AUTH_TOKEN_EXPIRED`` (bad token or the account no longer exists).
    """
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AppError(401, "AUTH_REQUIRED", "Please sign in to continue.")
    claims = decode_access_token(credentials.credentials)
    user = await UserRepository(session).get_by_id(uuid.UUID(claims["sub"]))
    if user is None:
        raise AppError(401, "AUTH_INVALID_TOKEN", "Invalid authentication token.")
    return user


async def require_admin(user: UserOrm = Depends(get_current_user)) -> UserOrm:
    """
    Allow only admin users.

    Raises:
        AppError: 403 ``FORBIDDEN`` for non-admins.
    """
    if not user.is_admin:
        raise AppError(403, "FORBIDDEN", "You don't have access to this resource.")
    return user


async def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    session: AsyncSession = Depends(get_db),
) -> UserOrm | None:
    """The signed-in user, or None when anonymous (invalid tokens count as anonymous)."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        return None
    try:
        claims = decode_access_token(credentials.credentials)
    except AppError:
        return None
    return await UserRepository(session).get_by_id(uuid.UUID(claims["sub"]))
