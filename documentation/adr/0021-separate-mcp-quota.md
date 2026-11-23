# ADR-0021: A separate MCP quota metered in investigation units

- **Status:** Proposed
- **Date:** 2026-11-23
- **Plan reference:** [MCP_IMPLEMENTATION_PLAN.md §2](../MCP_IMPLEMENTATION_PLAN.md#2-architecture-decisions)

## Context

The MCP plan (€14.99/month, everything in Pro plus MCP) is expected to drive intensive agent traffic; the owner wants it metered separately from extension analyses.

## Decision

Meter one unit per new API/MCP investigation (`source = 'api'`), with per-day and per-month limits and a concurrency cap in `config_file.json → plans.mcp.mcp`. Cache hits cost 0; lightweight calls are rate-limited, not metered.

## Consequences

Units map to cost (Tavily + compute). Quota numbers must be set from measured costs (Open Question 1).

## Alternatives considered

One shared quota (rejected by the owner); per-request billing (needs Stripe metering).
