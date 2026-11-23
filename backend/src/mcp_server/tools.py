"""
#############################################################################
### MCP tools file
###
### @file tools.py
### @author WorthJob team
### @date 2026
#############################################################################

WorthJob's MCP tools (phase M4). Each tool authenticates the request's API key (from the HTTP
headers) and calls the same ``public_api_service`` functions as REST v1 (ADR-0017). WorthJob
errors become MCP tool errors (``CODE: message``), never stack traces.
"""

# Native imports
import uuid
from typing import Literal, Optional

# Third-party imports
from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

# Other files imports
from src.api_endpoints.api_key_auth import ApiCaller
from src.models.public_models import (
    CheckUrlRequestV1,
    CheckUrlResultV1,
    EvidenceListV1,
    EvidenceReportV1,
    InvestigationAcceptedV1,
    InvestigationRequestV1,
    LLMSettingsV1,
)
from src.resources.db.engine import get_sessionmaker
from src.services import oauth_service, public_api_service
from src.services.investigation_runner import get_runner
from src.utils.custom_logger import log_handler
from src.utils.errors import AppError

"""VARIABLES-----------------------------------------------------------"""
MAX_TOOL_WAIT_SECONDS = 50
WRITE = "investigations:write"
READ = "investigations:read"

"""METHODS-----------------------------------------------------------"""


def _tool_error(error: AppError) -> ToolError:
    return ToolError(f"{error.error_code}: {error.message}")


def _parse_id(investigation_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(investigation_id)
    except ValueError:
        raise ToolError("INVESTIGATION_NOT_FOUND: This investigation doesn't exist.") from None


async def _call(ctx: Context, scope: str, action):
    """Authenticate the request's API key with ``scope`` and run ``action(session, caller)``."""
    headers = {k.lower(): v for k, v in (ctx.headers or {}).items()}
    scheme, _, token = headers.get("authorization", "").partition(" ")
    sessionmaker = get_sessionmaker()
    if scheme.lower() != "bearer" or not token.strip() or sessionmaker is None:
        raise ToolError("API_KEY_REQUIRED: Send your WorthJob API key as a Bearer token.")
    try:
        async with sessionmaker() as session:
            key, user, scopes = await oauth_service.authenticate_bearer(session, token.strip())
            if scope not in scopes:
                raise AppError(
                    403, "API_KEY_SCOPE", f"This API key doesn't have the '{scope}' scope."
                )
            return await action(session, ApiCaller(key=key, user=user))
    except AppError as error:
        raise _tool_error(error) from None
    except ToolError:
        raise
    except Exception as exc:  # pylint: disable=broad-exception-caught
        log_handler.error("MCP tool failed: %s", type(exc).__name__)
        raise ToolError(
            "INTERNAL_ERROR: Something went wrong on our side. Please try again."
        ) from None


def register(server: MCPServer) -> None:
    """
    Register the investigation tools on the server.

    Parameters:
        server (MCPServer): The WorthJob MCP server.
    """

    @server.tool(annotations={"readOnlyHint": True, "openWorldHint": True})
    async def check_job_url(
        ctx: Context, url: str = Field(..., description="Job advertisement URL.")
    ) -> CheckUrlResultV1:
        """
        Pre-check a job URL before investigating it: valid, allowed (not a private address),
        readable automatically (LinkedIn is not: send the advert text instead), and whether a
        recent result exists. Doesn't fetch the page and uses no quota.
        """
        body = CheckUrlRequestV1(url=url)
        return await _call(
            ctx,
            WRITE,
            lambda session, caller: public_api_service.check_url(session, caller, body.url),
        )

    @server.tool(annotations={"readOnlyHint": False, "openWorldHint": True, "idempotentHint": True})
    async def investigate_job(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        ctx: Context,
        url: str = Field(..., description="Job advertisement URL."),
        description_text: Optional[str] = Field(
            default=None, description="The advert text if you have it (required for LinkedIn)."
        ),
        wait_seconds: int = Field(
            default=45,
            ge=0,
            le=MAX_TOOL_WAIT_SECONDS,
            description="Seconds to wait for the result.",
        ),
        mode: Literal["evidence", "full"] = Field(
            default="evidence",
            description="full: AI-assisted Trust with your own LLM key (X-LLM-Api-Key header).",
        ),
        llm_provider: Optional[Literal["gemini", "openai_compatible"]] = Field(
            default=None, description="mode=full: your LLM API type."
        ),
        llm_model: Optional[str] = Field(default=None, description="mode=full: model name."),
        llm_base_url: Optional[str] = Field(
            default=None, description="mode=full, openai_compatible: https API root."
        ),
    ) -> InvestigationAcceptedV1:
        """
        Investigate a job advertisement: read the advert, research the employer, and score
        Trust (scam risk, ghost-job risk, transparency) with evidence. Uses one unit of MCP
        quota (free if the same job was investigated in the last 24 hours). Waits up to
        `wait_seconds` and includes the full result in `report` when it's ready; otherwise call
        get_investigation with the returned investigation_id.
        """
        llm = (
            LLMSettingsV1(provider=llm_provider, model=llm_model, base_url=llm_base_url)
            if mode == "full" and llm_provider
            else None
        )
        body = InvestigationRequestV1(
            url=url, description_text=description_text, mode=mode, llm=llm
        )
        llm_key = {k.lower(): v for k, v in (ctx.headers or {}).items()}.get("x-llm-api-key")

        async def action(session, caller):
            accepted, _ = await public_api_service.create(
                session, caller, body, get_runner(), llm_key
            )
            if accepted.report is None and wait_seconds > 0:
                report = await public_api_service.get(
                    session, caller, accepted.investigation_id, wait_seconds, MAX_TOOL_WAIT_SECONDS
                )
                accepted = accepted.model_copy(
                    update={
                        "status": report.status,
                        "report": None if report.status in ("queued", "running") else report,
                    }
                )
            return accepted

        return await _call(ctx, WRITE, action)

    @server.tool(annotations={"readOnlyHint": True, "openWorldHint": False})
    async def get_investigation(
        ctx: Context,
        investigation_id: str = Field(..., description="Id returned by investigate_job."),
        wait_seconds: int = Field(
            default=0, ge=0, le=MAX_TOOL_WAIT_SECONDS, description="Seconds to wait for completion."
        ),
    ) -> EvidenceReportV1:
        """Get an investigation's status, and the full result once completed."""
        target = _parse_id(investigation_id)
        return await _call(
            ctx,
            READ,
            lambda session, caller: public_api_service.get(
                session, caller, target, wait_seconds, MAX_TOOL_WAIT_SECONDS
            ),
        )

    @server.tool(annotations={"readOnlyHint": True, "openWorldHint": False})
    async def get_evidence(
        ctx: Context,
        investigation_id: str = Field(..., description="Id returned by investigate_job."),
    ) -> EvidenceListV1:
        """Get only the sources WorthJob read for an investigation (with short snippets)."""
        target = _parse_id(investigation_id)
        return await _call(
            ctx, READ, lambda session, caller: public_api_service.evidence(session, caller, target)
        )
