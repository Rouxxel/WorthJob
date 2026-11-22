# ADR-0009: Every finding carries an epistemic type

- **Status:** Accepted
- **Date:** 2026-11-22
- **Plan reference:** [IMPLEMENTATION_PLAN.md §2](../IMPLEMENTATION_PLAN.md#2-architecture-decisions)

## Context

PRD §10.4 and §21.10: the report must distinguish verified facts from AI interpretation and community opinion.

## Decision

Each finding is typed `verified_fact`, `ai_interpretation`, `community_opinion` or `unknown`. A `verified_fact` without a valid evidence id is downgraded to `ai_interpretation` in code.

## Consequences

Honest uncertainty is visible in the report, and validation is enforced in code, not only in prompts.

## Alternatives considered

Free-text findings.
