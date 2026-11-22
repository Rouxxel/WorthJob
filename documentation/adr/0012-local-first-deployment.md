# ADR-0012: Local-first deployment

- **Status:** Accepted
- **Date:** 2026-11-22
- **Plan reference:** [IMPLEMENTATION_PLAN.md §2](../IMPLEMENTATION_PLAN.md#2-architecture-decisions)

## Context

The current goal is to deploy and test everything locally. PRD §15.1 suggests Railway hosting.

## Decision

The API runs on the developer machine (`scripts/deploy_local`, Docker Compose, or `python main.py`) and the extension is loaded unpacked. The database and CV storage are the hosted Supabase project (ADR-015). Cloud hosting of the API (Railway) is deferred to Phase 11.

## Consequences

No hosting cost and fast iteration. External testers can't reach a local API, so external user testing moves to Phase 11. Containers usually lack IPv6, so the Supabase **session pooler** is needed for `DATABASE_URL`.

## Alternatives considered

Deploying to Railway from day one.
