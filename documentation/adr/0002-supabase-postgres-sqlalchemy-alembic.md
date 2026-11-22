# ADR-0002: Supabase PostgreSQL with SQLAlchemy 2 (async), psycopg 3 and Alembic

- **Status:** Accepted
- **Date:** 2026-11-22
- **Plan reference:** [IMPLEMENTATION_PLAN.md §2](../IMPLEMENTATION_PLAN.md#2-architecture-decisions)

## Context

PRD §15.4 needs a relational store with JSONB, separate jobs and investigations, and per-investigation snapshots. The chosen database platform is Supabase (ADR-015).

## Decision

Use SQLAlchemy 2.x with the async engine and the psycopg 3 driver. Schema changes are Alembic revisions whose environment lives in the root `migrations/` folder (ADR-014). Connection strings are normalized to `postgresql+psycopg://`, with `sslmode=require` for remote hosts.

## Consequences

Typed ORM models and reproducible migrations. psycopg's async mode needs a selector event loop on Windows; `main.py` and the start scripts configure this (`asyncio:SelectorEventLoop`).

## Alternatives considered

SQLModel; raw SQL only; asyncpg (works, but psycopg 3 also serves the synchronous Alembic path).
