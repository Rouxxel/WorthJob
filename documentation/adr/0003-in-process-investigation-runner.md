# ADR-0003: Run investigations as in-process background tasks

- **Status:** Accepted
- **Date:** 2026-11-22
- **Plan reference:** [IMPLEMENTATION_PLAN.md §2](../IMPLEMENTATION_PLAN.md#2-architecture-decisions)

## Context

An investigation (PRD §14) takes tens of seconds, and the extension polls for status. PRD §15.1 rules out microservices for the MVP.

## Decision

Run investigations as `asyncio` tasks inside the API process, limited by a semaphore (`MAX_CONCURRENT_INVESTIGATIONS`) and a timeout. State lives in the `investigations` table. On startup, stale non-terminal runs are marked `failed` (`INTERRUPTED`).

## Consequences

Simple to run locally, and polling stays reliable because status is persisted. A restart interrupts running investigations, which then fail visibly and can be retried. Upgrade path: an `arq` worker on the optional Redis.

## Alternatives considered

Celery (heavy); synchronous requests (timeouts); a separate worker service (more moving parts).
