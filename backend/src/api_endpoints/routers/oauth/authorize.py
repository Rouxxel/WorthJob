"""
#############################################################################
### OAuth authorize endpoint file
###
### @file authorize.py
### @author WorthJob team
### @date 2026
#############################################################################

GET/POST /oauth/authorize: the consent page of WorthJob's built-in OAuth 2.1 server (ADR-0026).
GET shows the page; POST (the same form) signs the user in with their WorthJob email and password
and, on "Allow", redirects back with a single-use code. One file because both methods serve one
page. Errors before the client and redirect URI are validated are shown here, never redirected.
"""

# ruff: noqa: E501
# pylint: disable=line-too-long
# (inline HTML/CSS of the consent page)

# Native imports
from html import escape

# Third-party imports
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.api_endpoints.dependencies import get_db
from src.core_specs.configuration.config_loader import config_loader
from src.models.auth_models import LoginRequest
from src.resources.db.orm import UserOrm
from src.services import auth_service, oauth_service
from src.utils.errors import AppError
from src.utils.limiter import limiter as SlowLimiter

"""VARIABLES-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["oauth_authorize"]
_LIMIT = f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}"
_FIELDS = (
    "response_type",
    "client_id",
    "redirect_uri",
    "code_challenge",
    "code_challenge_method",
    "state",
    "scope",
)
_HEADERS = {
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'",
    "X-Frame-Options": "DENY",
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
}
_STYLE = (
    "body{font-family:system-ui,sans-serif;background:#1e1e1e;color:#e0e0e0;max-width:420px;margin:60px auto;padding:0 20px}"
    "h1{color:#ecdcb0;font-size:22px}input{width:100%;padding:10px;margin:6px 0 12px;border-radius:8px;border:1px solid #404040;background:#161616;color:#e0e0e0;box-sizing:border-box}"
    "button{padding:10px 18px;border-radius:8px;border:0;margin-right:8px;font-weight:600;cursor:pointer}"
    ".allow{background:#4a7c59;color:#fff}.deny{background:#2d2d2d;color:#e0e0e0;border:1px solid #404040}"
    ".err{color:#d98471}.muted{color:#9e9e9e;font-size:13px}li{margin:4px 0}"
)

"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])

"""METHODS-----------------------------------------------------------"""


def _page(body: str, status: int = 200) -> HTMLResponse:
    html = f"<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>WorthJob: connect an AI app</title><style>{_STYLE}</style></head><body>{body}</body></html>"
    return HTMLResponse(html, status_code=status, headers=_HEADERS)


def _consent(
    client_name: str, params: dict[str, str], email: str = "", error: str = ""
) -> HTMLResponse:
    hidden = "".join(
        f"<input type='hidden' name='{k}' value='{escape(params.get(k) or '')}'>" for k in _FIELDS
    )
    return _page(
        f"<h1>Connect {escape(client_name)} to WorthJob</h1>"
        f"<p><strong>{escape(client_name)}</strong> wants to use WorthJob on your behalf:</p>"
        "<ul><li>Check job links and investigate job ads (uses your MCP plan quota)</li>"
        "<li>Read the results of those investigations</li>"
        "<li>No access to your CV, preferences or extension reports</li></ul>"
        + (f"<p class='err'>{escape(error)}</p>" if error else "")
        + "<form method='post'>"
        + hidden
        + f"<label>Email<input type='email' name='email' required autocomplete='email' value='{escape(email)}'></label>"
        "<label>Password<input type='password' name='password' required autocomplete='current-password'></label>"
        "<button class='allow' name='decision' value='allow'>Sign in and allow</button>"
        "<button class='deny' name='decision' value='deny' formnovalidate>Deny</button></form>"
        "<p class='muted'>You can disconnect the app at any time by revoking its access.</p>"
        "<p class='muted'><strong>Beta:</strong> WorthJob is an early test version; results can be wrong and features may change.</p>"
    )


"""ENDPOINT-----------------------------------------------------------"""


@router.get(_cfg["endpoint_route"], include_in_schema=False)
@SlowLimiter.limit(_LIMIT)
async def authorize_page(request: Request, session: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """Show the sign-in and consent page."""
    params = {k: request.query_params.get(k, "") for k in _FIELDS}
    try:
        client = await oauth_service.validate_authorization_request(session, params)
    except oauth_service.OAuthError as error:
        return _page(
            f"<h1>This connection request isn't valid</h1><p class='err'>{escape(error.description)}</p>",
            400,
        )
    return _consent(client.client_name, params)


@router.post(_cfg["endpoint_route"], include_in_schema=False)
@SlowLimiter.limit(_LIMIT)
async def authorize_submit(request: Request, session: AsyncSession = Depends(get_db)):
    """Sign in, then approve (code) or deny (error) by redirecting back to the client."""
    form = await request.form()
    params = {k: str(form.get(k, "")) for k in _FIELDS}
    try:
        client = await oauth_service.validate_authorization_request(session, params)
    except oauth_service.OAuthError as error:
        return _page(
            f"<h1>This connection request isn't valid</h1><p class='err'>{escape(error.description)}</p>",
            400,
        )
    state = params.get("state") or None
    if form.get("decision") != "allow":
        return RedirectResponse(
            oauth_service.redirect_with(
                params["redirect_uri"], {"error": "access_denied", "state": state}
            ),
            status_code=302,
        )
    email = str(form.get("email", "")).strip()
    try:
        await auth_service.login(
            session, LoginRequest(email=email, password=str(form.get("password", "")))
        )
        user = await session.scalar(
            select(UserOrm).where(UserOrm.email == auth_service.normalize_email(email))
        )
        code = await oauth_service.issue_code(session, client, user, params)
    except AppError as error:
        message = (
            "Connecting AI apps is included in the MCP plan."
            if error.error_code == "MCP_PLAN_REQUIRED"
            else "That email and password don't match a WorthJob account."
        )
        return _consent(client.client_name, params, email=email, error=message)
    except Exception:  # pylint: disable=broad-exception-caught
        return _consent(
            client.client_name, params, email=email, error="Please check your email and password."
        )
    return RedirectResponse(
        oauth_service.redirect_with(params["redirect_uri"], {"code": code, "state": state}),
        status_code=302,
    )
