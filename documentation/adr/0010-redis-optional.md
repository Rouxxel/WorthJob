# ADR-0010: Redis stays optional and disabled for the MVP

- **Status:** Accepted
- **Date:** 2026-11-22
- **Plan reference:** [IMPLEMENTATION_PLAN.md §2](../IMPLEMENTATION_PLAN.md#2-architecture-decisions)

## Context

The template ships an optional Redis cache layer. The MVP doesn't need caching.

## Decision

Keep `REDIS_ENABLED=false` by default. The `redis` service in `docker-compose.yml` is behind the `redis` profile. It's enabled in P1 for research caching.

## Consequences

Fewer moving parts during the hackathon. The health endpoint reports `redis: disabled`.

## Alternatives considered

Requiring Redis from the start.
