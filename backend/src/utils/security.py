"""
#############################################################################
### Security utilities file
###
### @file security.py
### @author WorthJob team
### @date 2026
#############################################################################

Password hashing (Argon2id) and JWT access tokens (HS256, ADR-005).

* Passwords are hashed with argon2-cffi's Argon2id defaults; hashes are
  upgraded transparently on login when parameters change.
* Access tokens carry ``sub`` (user id), ``iat``, ``exp``, ``jti``, ``iss`` and
  ``typ=access``; they are signed with ``JWT_SECRET`` (never the Supabase JWT secret).
* ``DUMMY_HASH`` lets login spend the same time when an email doesn't exist,
  so response timing doesn't reveal which accounts exist.
"""

# Native imports
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Optional

# Third-party imports
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

# Other files imports
from src.core_specs.configuration.config_loader import config_loader
from src.core_specs.configuration.settings import get_settings
from src.utils.errors import AppError

"""VARIABLES-----------------------------------------------------------"""
_hasher = PasswordHasher()
DUMMY_HASH = _hasher.hash("worthjob-timing-equalizer")
TOKEN_TYPE = "access"  # noqa: S105 - JWT "typ" claim value, not a secret


"""METHODS-----------------------------------------------------------"""


def hash_password(password: str) -> str:
    """
    Hash a password with Argon2id.

    Parameters:
        password (str): Plain-text password (never logged).

    Returns:
        str: Encoded Argon2id hash.
    """
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """
    Check a password against a stored hash in constant time.

    Parameters:
        password_hash (str): Stored hash (an invalid or disabled hash never matches).
        password (str): Candidate password.

    Returns:
        bool: True when the password matches.
    """
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    """
    Tell whether a stored hash uses outdated parameters.

    Parameters:
        password_hash (str): Stored hash.

    Returns:
        bool: True when the hash should be replaced after a successful login.
    """
    try:
        return _hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return True


def create_access_token(user_id: uuid.UUID, now: Optional[datetime] = None) -> tuple[str, int]:
    """
    Issue a signed access token for a user.

    Parameters:
        user_id (uuid.UUID): Subject of the token.
        now (datetime | None): Issue time (injectable for tests).

    Returns:
        tuple[str, int]: The encoded JWT and its lifetime in seconds.
    """
    settings = get_settings()
    issued = now or datetime.now(UTC)
    lifetime = timedelta(minutes=settings.jwt_access_token_ttl_minutes)
    claims = {
        "sub": str(user_id),
        "iat": int(issued.timestamp()),
        "exp": int((issued + lifetime).timestamp()),
        "jti": uuid.uuid4().hex,
        "iss": config_loader["auth"]["token_issuer"],
        "typ": TOKEN_TYPE,
    }
    token = jwt.encode(
        claims, settings.jwt_secret.get_secret_value(), algorithm=settings.jwt_algorithm
    )
    return token, int(lifetime.total_seconds())


def decode_access_token(token: str) -> dict[str, Any]:
    """
    Validate an access token and return its claims.

    Parameters:
        token (str): Encoded JWT from the ``Authorization: Bearer`` header.

    Returns:
        dict: Verified claims (``sub`` is guaranteed to be a UUID string).

    Raises:
        AppError: 401 ``AUTH_TOKEN_EXPIRED`` or ``AUTH_INVALID_TOKEN``.
    """
    settings = get_settings()
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            issuer=config_loader["auth"]["token_issuer"],
            options={"require": ["sub", "iat", "exp", "jti", "iss"]},
        )
    except jwt.ExpiredSignatureError:
        raise AppError(
            401, "AUTH_TOKEN_EXPIRED", "Your session has expired. Please sign in again."
        ) from None
    except jwt.PyJWTError:
        raise AppError(401, "AUTH_INVALID_TOKEN", "Invalid authentication token.") from None
    if claims.get("typ") != TOKEN_TYPE:
        raise AppError(401, "AUTH_INVALID_TOKEN", "Invalid authentication token.")
    try:
        uuid.UUID(claims["sub"])
    except (ValueError, TypeError, AttributeError):
        raise AppError(401, "AUTH_INVALID_TOKEN", "Invalid authentication token.") from None
    return claims
