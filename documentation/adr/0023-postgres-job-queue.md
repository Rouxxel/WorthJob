# ADR-0023: A durable Postgres-backed job queue and worker process

- **Status:** Proposed
- **Date:** 2026-11-23
- **Plan reference:** [MCP_IMPLEMENTATION_PLAN.md §2](../MCP_IMPLEMENTATION_PLAN.md#2-architecture-decisions)

## Context

Investigations run in an in-process asyncio runner today, which limits WorthJob to one instance and loses work on restarts.

## Decision

Add `investigation_jobs`, claimed with `SELECT … FOR UPDATE SKIP LOCKED`, processed by a separate worker process (`RUN_MODE`), with Redis-backed rate limits for multiple instances.

## Consequences

Multi-instance safe and restart-safe without a new vendor. Adds a worker service to deploy.

## Alternatives considered

arq/Redis queue (extra stateful dependency); Celery (heavy).
