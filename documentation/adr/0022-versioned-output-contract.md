# ADR-0022: A versioned output contract (EvidenceReportV1)

- **Status:** Proposed
- **Date:** 2026-11-23
- **Plan reference:** [MCP_IMPLEMENTATION_PLAN.md §2](../MCP_IMPLEMENTATION_PLAN.md#2-architecture-decisions)

## Context

Agents and workflows parse WorthJob's output; engine changes must not break them.

## Decision

Publish `EvidenceReportV1` (`schema_version: "1"`) as a JSON Schema at `/v1/schema/investigation.json` and as the MCP tool output schema. Only additive changes within v1; breaking changes mean v2 with a deprecation window. Scores come with plain-language bands.

## Consequences

Stability for callers; CI snapshots the schema and fails on removals or renames.

## Alternatives considered

An unversioned report dump.
