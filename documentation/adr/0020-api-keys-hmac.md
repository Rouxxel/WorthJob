# ADR-0020: API keys (HMAC-hashed, scoped, revocable) for the public API and MCP

- **Status:** Proposed
- **Date:** 2026-11-23
- **Plan reference:** [MCP_IMPLEMENTATION_PLAN.md §2](../MCP_IMPLEMENTATION_PLAN.md#2-architecture-decisions)

## Context

MCP hosts and automation tools need a credential they can send as a bearer token. OAuth 2.1 is the MCP standard for HTTP servers but is much larger in scope.

## Decision

Random 32-byte secrets with prefix `wj_live_`, shown once, stored as HMAC-SHA256 with a server-side pepper (`API_KEY_PEPPER`), sent as `Authorization: Bearer`, scoped (`investigations:read` / `investigations:write`), revocable, with last-used tracking. OAuth 2.1 follows in phase M7.

## Consequences

Works with every client that accepts static headers; a database leak doesn't expose usable keys; rotating the pepper invalidates all keys.

## Alternatives considered

OAuth 2.1 from day one; JWT-signed keys (hard to revoke).
