# ADR-0006: LLMs extract signals; deterministic code computes scores

- **Status:** Accepted
- **Date:** 2026-11-22
- **Plan reference:** [IMPLEMENTATION_PLAN.md §2](../IMPLEMENTATION_PLAN.md#2-architecture-decisions)

## Context

Scores must be explainable, tunable (PRD §10.1) and stable, and the trust safety gate must be enforceable.

## Decision

Gemini returns structured findings (type, evidence ids, confidence). Python engines turn them into 0–100 scores with documented formulas, weights and thresholds from `config_file.json`. The safety gate and dealbreaker caps are enforced in code.

## Consequences

Testable, reproducible results. Weights and engine versions are stored per investigation.

## Alternatives considered

Letting the LLM produce final scores (opaque, non-deterministic).
