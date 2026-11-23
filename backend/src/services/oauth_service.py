"""
#############################################################################
### OAuth service file
###
### @file oauth_service.py
### @author WorthJob team
### @date 2026
#############################################################################

OAuth 2.1 for the MCP server with **Supabase Auth as the authorization server** (MCP plan
phase M7, ADR-0026). WorthJob's MCP endpoint is the resource server:

* It publishes OAuth Protected Resource Metadata (RFC 9728) pointing at the Supabase project's
  authorization server, and answers ``401`` with ``WWW-Authenticate: Bearer resource_metadata=…``.
* MCP clients obtain Supabase access tokens through Supabase's OAuth 2.1 flow (PKCE, dynamic
  client registration); users approve on WorthJob's consent page (``frontend /oauth/consent``).
* Access tokens are verified against the project's JWKS (asymmetric keys only: ES256 / RS256),
  issuer and audience, and mapped to the WorthJob account **with the same email**. The account
  still needs MCP access (MCP plan or admin). API keys keep working alongside.
"""

# Native imports
import asyncio
from functools import lru_cache
from typing import Any, Optional

# Third-party imports
import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.core_specs.configuration.settings import get_settings
from src.resources.db.orm import ApiKeyOrm, UserOrm
from src.services import api_key_service, plan_service
from src.utils.errors import AppError

"""VARIABLES-----------------------------------------------------------"""
ALGORITHMS = ["ES256", "RS256"]
AUDIENCE = "authenticated"
OAUTH_SCOPES = ["investigations:read", "investigations:write"]

"""METHODS-----------------------------------------------------------"""


def issuer() -> Optional[str]:
    """Supabase Auth issuer (``https://<ref>.supabase.co/auth/v1``), or None if not configured."""
    settings = get_settings()
    if settings.supabase_auth_url:
        return settings.supabase_auth_url.rstrip("/")
    if settings.supabase_project_ref:
        return f"https://{settings.supabase_project_ref}.supabase.co/auth/v1"
    return None


def enabled() -> bool:
    """OAuth for MCP is on (``MCP_OAUTH_ENABLED=true``) and an issuer is known."""
    return bool(get_settings().mcp_oauth_enabled and issuer())


def resource_url() -> str:
    """The protected resource: the public MCP endpoint."""
    base = (get_settings().public_base_url or "http://localhost:8000").rstrip("/")
    return f"{base}/mcp"


def metadata_url() -> str:
    """Where clients find the Protected Resource Metadata."""
    base = (get_settings().public_base_url or "http://localhost:8000").rstrip("/")
    return f"{base}/.well-known/oauth-protected-resource/mcp"


def protected_resource_metadata() -> dict[str, Any]:
    """RFC 9728 document for the MCP endpoint."""
    return {
        "resource": resource_url(),
        "authorization_servers": [issuer()],
        "bearer_methods_supported": ["header"],
        "scopes_supported": ["openid", "email"],
        "resource_name": "WorthJob",
        "resource_documentation": (
            "https://github.com/Rouxxel/WorthJob/blob/main/documentation/MCP.md"
        ),
    }


def www_authenticate() -> str:
    """The 401 challenge: a Bearer realm, plus the metadata URL when OAuth is on."""
    if enabled():
        return f'Bearer realm="WorthJob", resource_metadata="{metadata_url()}"'
    return 'Bearer realm="WorthJob"'


@lru_cache(maxsize=4)
def _jwks_client(jwks_url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(jwks_url, cache_keys=True, lifespan=3600)


async def _signing_key(token: str):
    """Public key for the token's ``kid`` from the project's JWKS (network call, cached)."""
    client = _jwks_client(f"{issuer()}/.well-known/jwks.json")
    return (await asyncio.to_thread(client.get_signing_key_from_jwt, token)).key


async def verify_access_token(token: str) -> dict[str, Any]:
    """
    Verify a Supabase access token (signature, expiry, issuer, audience).

    Returns:
        dict: The verified claims.

    Raises:
        AppError: 401 ``OAUTH_TOKEN_INVALID``.
    """
    invalid = AppError(
        401, "OAUTH_TOKEN_INVALID", "This sign-in has expired or isn't valid. Connect again."
    )
    try:
        if jwt.get_unverified_header(token).get("alg") not in ALGORITHMS:
            raise invalid
        return jwt.decode(
            token,
            await _signing_key(token),
            algorithms=ALGORITHMS,
            audience=AUDIENCE,
            issuer=issuer(),
            options={"require": ["exp", "iss", "sub"]},
        )
    except AppError:
        raise
    except Exception:  # pylint: disable=broad-exception-caught
        raise invalid from None


async def authenticate_bearer(
    session: AsyncSession, token: str, client: Optional[str] = None
) -> tuple[Optional[ApiKeyOrm], UserOrm, list[str]]:
    """
    Authenticate an MCP request: a WorthJob API key, or (when enabled) a Supabase OAuth token.

    Returns:
        tuple: (the API key or None for OAuth, the WorthJob account, granted scopes).
    """
    if token.startswith(api_key_service.KEY_PREFIX) or not enabled() or token.count(".") != 2:
        key, user = await api_key_service.authenticate(session, token, client)
        return key, user, list(key.scopes or [])
    claims = await verify_access_token(token)
    email = str(claims.get("email") or "").strip().lower()
    user = (
        await session.scalar(
            select(UserOrm).where(UserOrm.email == email, UserOrm.deleted_at.is_(None))
        )
        if email
        else None
    )
    if user is None:
        raise AppError(
            403,
            "OAUTH_ACCOUNT_NOT_FOUND",
            "Sign in with the email address of your WorthJob account.",
        )
    if not plan_service.mcp_access(user):
        raise api_key_service.mcp_plan_required()
    return None, user, list(OAUTH_SCOPES)
