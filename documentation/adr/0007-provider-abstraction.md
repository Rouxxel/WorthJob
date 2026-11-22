# ADR-0007: Provider abstraction with real and fake implementations

- **Status:** Accepted
- **Date:** 2026-11-22
- **Plan reference:** [IMPLEMENTATION_PLAN.md §2](../IMPLEMENTATION_PLAN.md#2-architecture-decisions)

## Context

PRD §13.1 asks for provider abstraction. CI must run without API keys (ADR-013).

## Decision

Protocols `LLMProvider`, `ResearchProvider`, `StorageProvider` and `RetrievalProvider`, each with a real implementation and a fake one. Selected by `LLM_PROVIDER`, `RESEARCH_PROVIDER` and `STORAGE_BACKEND`. Tests and CI always use fakes.

## Consequences

Offline tests and demos; vendors can be swapped later.

## Alternatives considered

Calling SDKs directly from services.
