# ADR-0024: API investigations carry no personal data and expire

- **Status:** Proposed
- **Date:** 2026-11-23
- **Plan reference:** [MCP_IMPLEMENTATION_PLAN.md §2](../MCP_IMPLEMENTATION_PLAN.md#2-architecture-decisions)

## Context

Third-party automation shouldn't pull a user's CV or preferences into agent flows by default.

## Decision

API/MCP investigations take no profile snapshots; results are purged after `api_retention_days` (default 30). Bring-your-own-key full mode (M8) accepts a profile per request and doesn't store it.

## Consequences

Privacy by design; less stored data. Personalised results need the profile in the request.

## Alternatives considered

Reusing the owner's stored profile automatically.
