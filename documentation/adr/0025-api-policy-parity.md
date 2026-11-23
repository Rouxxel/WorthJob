# ADR-0025: The API and MCP follow the extension's retrieval policy

- **Status:** Proposed
- **Date:** 2026-11-23
- **Plan reference:** [MCP_IMPLEMENTATION_PLAN.md §2](../MCP_IMPLEMENTATION_PLAN.md#2-architecture-decisions)

## Context

Automated access at scale raises terms-of-service risk.

## Decision

Never auto-fetch `manual_only_domains` (LinkedIn) from the API or MCP; apply the SSRF guard to every URL; API terms position WorthJob as a filter, not a mass-apply tool.

## Consequences

Same compliance posture as the extension (ADR-011, gap G-129).

## Alternatives considered

Looser rules for paying API users.
