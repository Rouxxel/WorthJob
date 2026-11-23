# ADR-0019: "Caller brings the LLM" means evidence mode, not MCP sampling

- **Status:** Accepted
- **Date:** 2026-11-23
- **Plan reference:** [MCP_IMPLEMENTATION_PLAN.md §2](../MCP_IMPLEMENTATION_PLAN.md#2-architecture-decisions)

## Context

The owner wants callers to use their own LLM so WorthJob doesn't spend Gemini quota on API traffic. MCP sampling (server asks the client's LLM) is deprecated in revision 2026-07-28 (SEP-2577); the official migration path is to integrate with LLM provider APIs directly.

## Decision

API/MCP investigations run in `analysis_mode = "evidence"`: retrieval, research, deterministic extraction and normalisation, deterministic Trust signals and evidence, with zero WorthJob LLM calls. Full LLM analysis for API callers comes later via bring-your-own-key (phase M8).

## Consequences

Zero Gemini cost per API call; deterministic, auditable output; the caller's LLM reasons over clean evidence. Evidence-mode Trust is deterministic-only and its confidence is capped.

## Alternatives considered

Sampling (deprecated); WorthJob paying Gemini for API traffic (unbounded cost at the plan price).
