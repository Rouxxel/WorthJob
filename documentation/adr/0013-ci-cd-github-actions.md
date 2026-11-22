# ADR-0013: CI/CD with GitHub Actions; CD produces release artifacts

- **Status:** Accepted
- **Date:** 2026-11-22
- **Plan reference:** [IMPLEMENTATION_PLAN.md §2](../IMPLEMENTATION_PLAN.md#2-architecture-decisions)

## Context

A repeatable quality gate is needed from Phase 0, without exposing secrets.

## Decision

Workflows: `ci-backend` (lint, unit, integration on a throwaway `supabase/postgres` container, migration/SQL checks, Docker build, hygiene), `ci-extension`, `ci-docs`, `security`, `eval` and `release`. CI uses fake providers and no repository secrets. CD = versioned artifacts on `v*` tags (Docker image tarball, extension zip, SQL migrations zip), deployed locally with `scripts/deploy_local`.

## Consequences

Every PR is checked the same way. `scripts/ci_local` reproduces CI. Branch protection is enabled by the repo owner.

## Alternatives considered

Manual testing only; external CI services; automatic deployment (not needed while local-first).
