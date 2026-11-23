"""
#############################################################################
### API key service file
###
### @file api_key_service.py
### @author WorthJob team
### @date 2026
#############################################################################

API keys for the public API and MCP server (ADR-0020).

* Secret: ``wj_live_`` + 32 random bytes (URL-safe base64), shown once.
* Stored: ``prefix`` (first 12 characters) and ``HMAC-SHA256(API_KEY_PEPPER, secret)``; a database
  leak exposes no usable key. Rotating the pepper invalidates every key.
* Only users whose plan includes MCP (or admins) can create keys; anyone can list and revoke
  their own keys, so access can always be withdrawn.
* Secrets are never logged.
* Failed authentications are throttled per client address (``api.auth_failures``), so keys
  can't be guessed; the counter is per process (G-134).
"""

# Native imports
import hashlib
import time
from collections import defaultdict, deque
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Optional

# Third-party imports
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.core_specs.configuration.config_loader import config_loader
from src.core_specs.configuration.settings import get_settings
from src.resources.db.orm import ApiKeyOrm, UserOrm
from src.services import plan_service
from src.utils.errors import AppError

"""VARIABLES-----------------------------------------------------------"""
KEY_PREFIX = "wj_live_"
PREFIX_LENGTH = 12
ALL_SCOPES = ("investigations:read", "investigations:write")
TOUCH_INTERVAL = timedelta(minutes=1)
_failures: dict[str, deque] = defaultdict(deque)

"""METHODS-----------------------------------------------------------"""


def mcp_plan_required() -> AppError:
    """403 for accounts whose plan doesn't include MCP / public API access."""
    return AppError(403, "MCP_PLAN_REQUIRED", "API and MCP access is included in the MCP plan.")


def _pepper() -> bytes:
    secret = get_settings().api_key_pepper
    if secret is None or not secret.get_secret_value():
        raise AppError(
            503,
            "API_KEYS_UNAVAILABLE",
            "API keys aren't available right now. Please try again later.",
        )
    return secret.get_secret_value().encode()


def hash_secret(secret: str) -> bytes:
    """
    HMAC-SHA256 of an API key with the server pepper.

    Parameters:
        secret (str): The full API key.

    Returns:
        bytes: 32-byte digest stored in ``api_keys.key_hash``.
    """
    return hmac.new(_pepper(), secret.encode(), hashlib.sha256).digest()


def generate_secret() -> str:
    """A new API key: ``wj_live_`` followed by 43 URL-safe characters (32 random bytes)."""
    return KEY_PREFIX + secrets.token_urlsafe(32)


def is_active(key: ApiKeyOrm, now: Optional[datetime] = None) -> bool:
    """Not revoked and not expired."""
    now = now or datetime.now(UTC)
    return key.revoked_at is None and (key.expires_at is None or key.expires_at > now)


def _active_clause(now: datetime):
    return (ApiKeyOrm.revoked_at.is_(None)) & or_(
        ApiKeyOrm.expires_at.is_(None), ApiKeyOrm.expires_at > now
    )


async def create_key(
    session: AsyncSession, user: UserOrm, name: str, scopes: Optional[list[str]] = None
) -> tuple[ApiKeyOrm, str]:
    """
    Create an API key for the user.

    Parameters:
        session (AsyncSession): Open session.
        user (UserOrm): The owner (must have MCP access).
        name (str): Label.
        scopes (list[str] | None): Granted scopes (default: all).

    Returns:
        tuple[ApiKeyOrm, str]: The stored key and its secret (return it once, never store it).
    """
    if not plan_service.mcp_access(user):
        raise mcp_plan_required()
    now = datetime.now(UTC)
    limit = int(plan_service.mcp_limits(user).get("max_api_keys", 5))
    active = await session.scalar(
        select(func.count()).where(ApiKeyOrm.user_id == user.id, _active_clause(now))
    )
    if int(active or 0) >= limit:
        raise AppError(
            409, "API_KEY_LIMIT", f"You can have up to {limit} active API keys. Revoke one first."
        )
    secret = generate_secret()
    key = ApiKeyOrm(
        user_id=user.id,
        name=name.strip(),
        prefix=secret[:PREFIX_LENGTH],
        key_hash=hash_secret(secret),
        scopes=list(dict.fromkeys(scopes or ALL_SCOPES)),
    )
    session.add(key)
    await session.commit()
    await session.refresh(key)
    return key, secret


async def list_keys(session: AsyncSession, user: UserOrm) -> list[ApiKeyOrm]:
    """The user's keys, newest first (revoked ones included, flagged inactive)."""
    result = await session.scalars(
        select(ApiKeyOrm).where(ApiKeyOrm.user_id == user.id).order_by(ApiKeyOrm.created_at.desc())
    )
    return list(result)


async def revoke_key(session: AsyncSession, user: UserOrm, key_id: uuid.UUID) -> None:
    """Revoke one of the user's keys; another user's or a missing key is a 404."""
    key = await session.scalar(
        select(ApiKeyOrm).where(ApiKeyOrm.id == key_id, ApiKeyOrm.user_id == user.id)
    )
    if key is None:
        raise AppError(404, "API_KEY_NOT_FOUND", "This API key doesn't exist.")
    if key.revoked_at is None:
        key.revoked_at = datetime.now(UTC)
        await session.commit()


def _failure_window(client: str) -> deque:
    cfg = config_loader["api"]["auth_failures"]
    window = _failures[client]
    cutoff = time.monotonic() - float(cfg["window_seconds"])
    while window and window[0] < cutoff:
        window.popleft()
    return window


def record_auth_failure(client: Optional[str]) -> None:
    """Count a failed authentication for ``client`` (shared by API keys and OAuth tokens)."""
    if client:
        _failure_window(client).append(time.monotonic())


def reset_auth_failures() -> None:
    """Forget failed-attempt counters (tests)."""
    _failures.clear()


async def authenticate(
    session: AsyncSession, secret: str, client: Optional[str] = None
) -> tuple[ApiKeyOrm, UserOrm]:
    """
    Resolve an API key to its key row and owner (used by the public API and MCP, phases M3–M4).

    Parameters:
        session (AsyncSession): Open session.
        secret (str): The presented API key.

    Returns:
        tuple[ApiKeyOrm, UserOrm]: The active key and its owner.
    """
    invalid = AppError(
        401, "API_KEY_INVALID", "This API key isn't valid. Check it or create a new one."
    )
    window = _failure_window(client) if client else None
    if window is not None and len(window) >= int(
        config_loader["api"]["auth_failures"]["max_attempts"]
    ):
        raise AppError(
            429,
            "API_KEY_ATTEMPTS",
            "Too many invalid API key attempts. Please wait a few minutes and try again.",
        )
    if not secret.startswith(KEY_PREFIX) or len(secret) > 100:
        if window is not None:
            window.append(time.monotonic())
        raise invalid
    now = datetime.now(UTC)
    row = (
        await session.execute(
            select(ApiKeyOrm, UserOrm)
            .join(UserOrm, UserOrm.id == ApiKeyOrm.user_id)
            .where(ApiKeyOrm.key_hash == hash_secret(secret), _active_clause(now))
            .where(UserOrm.deleted_at.is_(None))
        )
    ).first()
    if row is None:
        if window is not None:
            window.append(time.monotonic())
        raise invalid
    key, user = row
    if not plan_service.mcp_access(user):
        raise mcp_plan_required()
    if key.last_used_at is None or now - key.last_used_at > TOUCH_INTERVAL:
        key.last_used_at = now
        await session.commit()
    return key, user


async def revoke_all_for_email(session: AsyncSession, email: str) -> tuple[int, int]:
    """
    Suspend an account's MCP / API access (admin abuse control): revoke every active API key and
    every OAuth token pair (MCP apps connected through sign-in, phase M7).

    Returns:
        tuple[int, int]: (API keys revoked, OAuth token pairs revoked); (0, 0) for an unknown email.
    """
    from src.resources.db.orm import OAuthTokenOrm  # pylint: disable=import-outside-toplevel

    now = datetime.now(UTC)
    user = await session.scalar(select(UserOrm).where(UserOrm.email == email.strip().lower()))
    if user is None:
        return 0, 0
    keys = list(
        await session.scalars(
            select(ApiKeyOrm).where(ApiKeyOrm.user_id == user.id, _active_clause(now))
        )
    )
    for key in keys:
        key.revoked_at = now
    tokens = list(
        await session.scalars(
            select(OAuthTokenOrm).where(
                OAuthTokenOrm.user_id == user.id, OAuthTokenOrm.revoked_at.is_(None)
            )
        )
    )
    for token in tokens:
        token.revoked_at = now
    await session.commit()
    return len(keys), len(tokens)
