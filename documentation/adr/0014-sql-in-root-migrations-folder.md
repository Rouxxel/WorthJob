# ADR-0014: All SQL lives in the root migrations/ folder

- **Status:** Accepted
- **Date:** 2026-11-22
- **Plan reference:** [IMPLEMENTATION_PLAN.md §2](../IMPLEMENTATION_PLAN.md#2-architecture-decisions)

## Context

The team wants every generated `.sql` file in one place, reviewable without Python.

## Decision

The Alembic environment and revisions live in `migrations/alembic/`. Each revision is exported to `migrations/NNNN_<slug>.up.sql` and `.down.sql` by `scripts/export_sql_migrations.py` (deterministic output). Seeds go in `migrations/seeds/`. CI checks the SQL is in sync, gives the same schema as Alembic, and that no `.sql` exists elsewhere. Database dumps are never stored in the repository.

## Consequences

One schema history, readable as plain SQL. The Docker build context is the repository root so the image includes `migrations/`.

## Alternatives considered

Alembic-only (no SQL files); SQL under `backend/`.
