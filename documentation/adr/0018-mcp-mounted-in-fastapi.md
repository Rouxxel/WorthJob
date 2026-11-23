# ADR-0018: Mount the MCP server inside the FastAPI app at /mcp

- **Status:** Accepted
- **Date:** 2026-11-23
- **Plan reference:** [MCP_IMPLEMENTATION_PLAN.md §2](../MCP_IMPLEMENTATION_PLAN.md#2-architecture-decisions)

## Context

The official MCP Python SDK v2 (`mcp` 2.3.0) returns a Starlette app from `MCPServer.streamable_http_app()`. WorthJob runs one Render web service today.

## Decision

Mount it at `/mcp` (Streamable HTTP, `stateless_http=True`, `json_response=True`) only when `MCP_ENABLED=true`. The host app's lifespan enters `mcp_server.session_manager.run()`, because a mounted app's own lifespan never runs. An `ExactPathApp` shim serves `/mcp` without a 307 redirect to `/mcp/`. DNS-rebinding protection allows only localhost and `PUBLIC_BASE_URL`'s host (`421` otherwise).

## Consequences

Single deployable that reuses settings, DB sessions, logging and error handling. Verified in phase M0 with the SDK `Client` in memory and over real Streamable HTTP (negotiated protocol 2026-07-28). `PUBLIC_BASE_URL` is required in production when MCP is enabled.

## Alternatives considered

A separate process or port; stdio only (not usable remotely); mounting at `/` (would take over the API's JSON 404s).
