"""
#############################################################################
### OAuth discovery endpoints file
###
### @file well_known.py
### @author WorthJob team
### @date 2026
#############################################################################

OAuth discovery documents (ADR-0026): Authorization Server Metadata (RFC 8414) and Protected
Resource Metadata for /mcp (RFC 9728). Fixed /.well-known paths, so not config-driven.
"""

# Third-party imports
from fastapi import APIRouter

# Other files imports
from src.services import oauth_service

"""API ROUTER-----------------------------------------------------------"""
router = APIRouter(tags=["oauth"])


"""ENDPOINT-----------------------------------------------------------"""


@router.get("/.well-known/oauth-authorization-server", include_in_schema=False)
async def authorization_server_metadata() -> dict:
    """RFC 8414 document."""
    return oauth_service.authorization_server_metadata()


@router.get("/.well-known/oauth-protected-resource", include_in_schema=False)
@router.get("/.well-known/oauth-protected-resource/mcp", include_in_schema=False)
async def protected_resource_metadata() -> dict:
    """RFC 9728 document for /mcp."""
    return oauth_service.protected_resource_metadata()
