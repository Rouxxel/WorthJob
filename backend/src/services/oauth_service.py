"""
#############################################################################
### OAuth service file
###
### @file oauth_service.py
### @author WorthJob team
### @date 2026
#############################################################################

Built-in OAuth 2.1 authorization server for the MCP endpoint (MCP plan phase M7, ADR-0026).

* Public clients only (MCP hosts), registered dynamically (RFC 7591); exact redirect-URI match;
  redirect URIs must be ``https`` or loopback ``http`` (RFC 8252).
* Authorization code + PKCE ``S256`` only; codes are single-use and expire in minutes.
* Users sign in with their WorthJob email and password (same checks and lockout as the
  extension) on a consent page served by the API, and need MCP access (MCP plan or admin).
* Opaque tokens: access ``wj_oat_…`` (1 h) and refresh ``wj_ort_…`` (30 days, rotated on use),
  stored only as HMACs with ``API_KEY_PEPPER``. Revocable (RFC 7009).
* ``/mcp`` accepts these access tokens next to API keys; Protected Resource Metadata (RFC 9728)
  and Authorization Server Metadata (RFC 8414) let clients discover everything.
"""

# Native imports
import base64
import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Optional
from urllib.parse import urlencode, urlsplit

# Third-party imports
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.core_specs.configuration.config_loader import config_loader
from src.core_specs.configuration.settings import get_settings
from src.resources.db.orm import (
    ApiKeyOrm,
    OAuthClientOrm,
    OAuthCodeOrm,
    OAuthTokenOrm,
    UserOrm,
)
from src.services import api_key_service, plan_service
from src.utils.errors import AppError

"""VARIABLES-----------------------------------------------------------"""
ACCESS_PREFIX = "wj_oat_"
REFRESH_PREFIX = "wj_ort_"
SCOPES = ["investigations:read", "investigations:write"]
LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "[::1]", "::1"}


class OAuthError(Exception):
    """An OAuth protocol error (RFC 6749 §5.2): ``{"error", "error_description"}``, HTTP 400/401."""

    def __init__(self, error: str, description: str, status: int = 400):
        super().__init__(description)
        self.error = error
        self.description = description
        self.status = status


"""METHODS-----------------------------------------------------------"""


def enabled() -> bool:
    """OAuth for MCP is on (``MCP_OAUTH_ENABLED=true``)."""
    return bool(get_settings().mcp_oauth_enabled)


def _cfg() -> dict[str, Any]:
    return config_loader["oauth"]


def base_url() -> str:
    """The issuer: the API's public URL."""
    return (get_settings().public_base_url or "http://localhost:8000").rstrip("/")


def resource_url() -> str:
    """The protected resource: the public MCP endpoint."""
    return f"{base_url()}/mcp"


def metadata_url() -> str:
    """Where clients find the Protected Resource Metadata."""
    return f"{base_url()}/.well-known/oauth-protected-resource/mcp"


def protected_resource_metadata() -> dict[str, Any]:
    """RFC 9728 document for the MCP endpoint."""
    return {
        "resource": resource_url(),
        "authorization_servers": [base_url()],
        "bearer_methods_supported": ["header"],
        "scopes_supported": SCOPES,
        "resource_name": "WorthJob",
    }


def authorization_server_metadata() -> dict[str, Any]:
    """RFC 8414 document."""
    base = base_url()
    return {
        "issuer": base,
        "authorization_endpoint": f"{base}/oauth/authorize",
        "token_endpoint": f"{base}/oauth/token",
        "registration_endpoint": f"{base}/oauth/register",
        "revocation_endpoint": f"{base}/oauth/revoke",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": ["none"],
        "revocation_endpoint_auth_methods_supported": ["none"],
        "scopes_supported": SCOPES,
    }


def www_authenticate() -> str:
    """The 401 challenge: a Bearer realm, plus the metadata URL when OAuth is on."""
    if enabled():
        return f'Bearer realm="WorthJob", resource_metadata="{metadata_url()}"'
    return 'Bearer realm="WorthJob"'


def _now() -> datetime:
    return datetime.now(UTC)


def _valid_redirect(uri: str) -> bool:
    parts = urlsplit(uri)
    if parts.fragment or not parts.netloc:
        return False
    if parts.scheme == "https":
        return True
    return parts.scheme == "http" and (parts.hostname or "") in LOOPBACK_HOSTS


def _scopes(requested: Optional[str]) -> list[str]:
    asked = [s for s in (requested or "").split() if s]
    granted = [s for s in asked if s in SCOPES]
    return granted or list(SCOPES)


# --- Client registration (RFC 7591) --------------------------------------------------------


async def register_client(session: AsyncSession, body: dict[str, Any]) -> dict[str, Any]:
    """
    Register a public client.

    Raises:
        OAuthError: ``invalid_redirect_uri`` / ``invalid_client_metadata``.
    """
    uris = body.get("redirect_uris")
    if not isinstance(uris, list) or not uris or len(uris) > 5:
        raise OAuthError("invalid_redirect_uri", "Send 1–5 redirect_uris.")
    if not all(isinstance(u, str) and len(u) <= 2048 and _valid_redirect(u) for u in uris):
        raise OAuthError(
            "invalid_redirect_uri", "redirect_uris must be https URLs or http loopback URLs."
        )
    if body.get("token_endpoint_auth_method", "none") != "none":
        raise OAuthError("invalid_client_metadata", "Only public clients (auth method 'none').")
    name = str(body.get("client_name") or "MCP client").strip()[:120] or "MCP client"
    client = OAuthClientOrm(client_name=name, redirect_uris=list(dict.fromkeys(uris)))
    session.add(client)
    await session.commit()
    await session.refresh(client)
    return {
        "client_id": str(client.id),
        "client_name": client.client_name,
        "redirect_uris": client.redirect_uris,
        "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "client_id_issued_at": int(client.created_at.timestamp()),
    }


# --- Authorization ---------------------------------------------------------------------------


async def validate_authorization_request(
    session: AsyncSession, params: dict[str, str]
) -> OAuthClientOrm:
    """
    Check an authorization request **before** anything is redirected anywhere.

    Raises:
        OAuthError: Unknown client, unregistered redirect URI, or missing / unsupported PKCE.
    """
    try:
        client_id = uuid.UUID(params.get("client_id", ""))
    except ValueError:
        raise OAuthError("invalid_client", "Unknown client_id.") from None
    client = await session.get(OAuthClientOrm, client_id)
    if client is None:
        raise OAuthError("invalid_client", "Unknown client_id.")
    if params.get("redirect_uri") not in client.redirect_uris:
        raise OAuthError("invalid_request", "redirect_uri isn't registered for this client.")
    if params.get("response_type") != "code":
        raise OAuthError("unsupported_response_type", "Only response_type=code is supported.")
    challenge = params.get("code_challenge", "")
    if params.get("code_challenge_method") != "S256" or not 43 <= len(challenge) <= 128:
        raise OAuthError("invalid_request", "PKCE with code_challenge_method=S256 is required.")
    return client


def redirect_with(uri: str, values: dict[str, Optional[str]]) -> str:
    """``uri`` with ``values`` added to its query string (``None`` values omitted)."""
    query = urlencode({k: v for k, v in values.items() if v is not None})
    return f"{uri}{'&' if urlsplit(uri).query else '?'}{query}"


async def issue_code(
    session: AsyncSession, client: OAuthClientOrm, user: UserOrm, params: dict[str, str]
) -> str:
    """Create a single-use authorization code for an approved request."""
    if not plan_service.mcp_access(user):
        raise api_key_service.mcp_plan_required()
    code = secrets.token_urlsafe(32)
    session.add(
        OAuthCodeOrm(
            client_id=client.id,
            user_id=user.id,
            code_hash=api_key_service.hash_secret(code),
            redirect_uri=params["redirect_uri"],
            code_challenge=params["code_challenge"],
            scopes=_scopes(params.get("scope")),
            expires_at=_now() + timedelta(seconds=int(_cfg()["code_ttl_seconds"])),
        )
    )
    await session.commit()
    return code


# --- Tokens ----------------------------------------------------------------------------------


def _pkce_ok(verifier: str, challenge: str) -> bool:
    if not 43 <= len(verifier) <= 128:
        return False
    digest = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=")
    return secrets.compare_digest(digest.decode(), challenge)


async def _issue_tokens(
    session: AsyncSession, client_id: uuid.UUID, user_id: uuid.UUID, scopes: list[str]
) -> dict[str, Any]:
    access = ACCESS_PREFIX + secrets.token_urlsafe(32)
    refresh = REFRESH_PREFIX + secrets.token_urlsafe(32)
    now = _now()
    access_ttl = int(_cfg()["access_token_ttl_seconds"])
    session.add(
        OAuthTokenOrm(
            client_id=client_id,
            user_id=user_id,
            access_hash=api_key_service.hash_secret(access),
            refresh_hash=api_key_service.hash_secret(refresh),
            scopes=scopes,
            access_expires_at=now + timedelta(seconds=access_ttl),
            refresh_expires_at=now + timedelta(days=int(_cfg()["refresh_token_ttl_days"])),
        )
    )
    await session.commit()
    return {
        "access_token": access,
        "token_type": "Bearer",
        "expires_in": access_ttl,
        "refresh_token": refresh,
        "scope": " ".join(scopes),
    }


async def exchange(session: AsyncSession, form: dict[str, str]) -> dict[str, Any]:
    """
    Token endpoint: ``authorization_code`` (with PKCE) or ``refresh_token`` (rotating).

    Raises:
        OAuthError: ``invalid_grant`` / ``invalid_request`` / ``unsupported_grant_type``.
    """
    grant = form.get("grant_type")
    invalid_grant = OAuthError("invalid_grant", "The code or token is invalid or expired.")
    try:
        client_id = uuid.UUID(form.get("client_id", ""))
    except ValueError:
        raise OAuthError("invalid_client", "Unknown client_id.", 401) from None
    if grant == "authorization_code":
        code = await session.scalar(
            select(OAuthCodeOrm).where(
                OAuthCodeOrm.code_hash == api_key_service.hash_secret(form.get("code", ""))
            )
        )
        if (  # pylint: disable=too-many-boolean-expressions
            code is None
            or code.used_at is not None
            or code.expires_at <= _now()
            or code.client_id != client_id
            or code.redirect_uri != form.get("redirect_uri")
            or not _pkce_ok(form.get("code_verifier", ""), code.code_challenge)
        ):
            raise invalid_grant
        code.used_at = _now()
        await session.flush()
        return await _issue_tokens(session, code.client_id, code.user_id, list(code.scopes))
    if grant == "refresh_token":
        token = await session.scalar(
            select(OAuthTokenOrm).where(
                OAuthTokenOrm.refresh_hash
                == api_key_service.hash_secret(form.get("refresh_token", ""))
            )
        )
        if (
            token is None
            or token.revoked_at is not None
            or token.refresh_expires_at <= _now()
            or token.client_id != client_id
        ):
            raise invalid_grant
        token.revoked_at = _now()  # rotation: the old pair stops working
        await session.flush()
        return await _issue_tokens(session, token.client_id, token.user_id, list(token.scopes))
    raise OAuthError("unsupported_grant_type", "Use authorization_code or refresh_token.")


async def revoke(session: AsyncSession, token: str) -> None:
    """Revoke the pair an access or refresh token belongs to (RFC 7009: always succeeds)."""
    digest = api_key_service.hash_secret(token)
    row = await session.scalar(
        select(OAuthTokenOrm).where(
            or_(OAuthTokenOrm.access_hash == digest, OAuthTokenOrm.refresh_hash == digest)
        )
    )
    if row is not None and row.revoked_at is None:
        row.revoked_at = _now()
        await session.commit()


# --- Resource server ---------------------------------------------------------------------------


async def authenticate_bearer(
    session: AsyncSession, token: str, client: Optional[str] = None
) -> tuple[Optional[ApiKeyOrm], UserOrm, list[str]]:
    """
    Authenticate an MCP request: a WorthJob API key, or (when enabled) an OAuth access token.

    Returns:
        tuple: (the API key or None for OAuth, the WorthJob account, granted scopes).
    """
    if not (enabled() and token.startswith(ACCESS_PREFIX)):
        key, user = await api_key_service.authenticate(session, token, client)
        return key, user, list(key.scopes or [])
    row = (
        await session.execute(
            select(OAuthTokenOrm, UserOrm)
            .join(UserOrm, UserOrm.id == OAuthTokenOrm.user_id)
            .where(
                OAuthTokenOrm.access_hash == api_key_service.hash_secret(token),
                OAuthTokenOrm.revoked_at.is_(None),
                OAuthTokenOrm.access_expires_at > _now(),
                UserOrm.deleted_at.is_(None),
            )
        )
    ).first()
    if row is None:
        api_key_service.record_auth_failure(client)
        raise AppError(
            401, "OAUTH_TOKEN_INVALID", "This sign-in has expired or isn't valid. Connect again."
        )
    oauth_token, user = row
    if not plan_service.mcp_access(user):
        raise api_key_service.mcp_plan_required()
    return None, user, list(oauth_token.scopes)
