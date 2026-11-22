# ADR-0011: Untrusted content is never rendered as HTML

- **Status:** Accepted
- **Date:** 2026-11-22
- **Plan reference:** [IMPLEMENTATION_PLAN.md §2](../IMPLEMENTATION_PLAN.md#2-architecture-decisions)

## Context

Job pages, research results and LLM output are attacker-controllable.

## Decision

The extension renders text with `textContent` and DOM APIs only. The MV3 CSP forbids inline and remote scripts (checked by `npm run check`). Prompts wrap job content as untrusted data (prompt-injection defence).

## Consequences

Fixes a whole class of XSS and injection issues by design.

## Alternatives considered

Sanitizing HTML (fragile).
