# ADR-0017: The MCP server is a thin adapter over a public REST API v1

- **Status:** Accepted
- **Date:** 2026-11-23
- **Plan reference:** [MCP_IMPLEMENTATION_PLAN.md §2](../MCP_IMPLEMENTATION_PLAN.md#2-architecture-decisions)

## Context

WorthJob will offer its investigation engine to AI agents (MCP) and to plain automation tools (n8n, Zapier, scripts). Two independent implementations would drift apart in rules, quota and authorization.

## Decision

Serve a public REST API v1 (`/v1/*`) and an MCP server (`/mcp`) from the same FastAPI app. MCP tools call the same service functions as the REST endpoints, never HTTP.

## Consequences

One implementation of business rules, quota and auth; REST serves non-MCP automation. The MCP surface must be kept in sync with REST v1 by tests.

## Alternatives considered

MCP only (locks out plain HTTP workflows); a separate MCP microservice (more to host and secure).
