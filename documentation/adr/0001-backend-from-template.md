# ADR-0001: Build the backend and extension from the existing templates

- **Status:** Accepted
- **Date:** 2026-11-22
- **Plan reference:** [IMPLEMENTATION_PLAN.md §2](../IMPLEMENTATION_PLAN.md#2-architecture-decisions)

## Context

Two in-house templates were available: a FastAPI REST API template and an MV3 side panel template. The PRD (§15.2) suggests an `app/` layout, but the template already has established conventions and tooling (config-driven routers, rate limiting, logging, Docker).

## Decision

Rename the templates with `git mv` to `backend/` and `extension/` (keeping file history), then remove every trace of their template identity (§4.10 of the plan): example routers, models, service, demo data, placeholder config, banners and READMEs. Keep the conventions: config-driven routers, one endpoint per file, the Pydantic model split, the service layer and the header docstrings. PRD folder names map onto the template layout (plan §3.2).

## Consequences

The project starts with working tooling and familiar patterns. The patterns that lived in example files are now documented in `AGENTS.md`. An automated check (`scripts/check_no_template_refs.mjs`) stops template wording from returning.

## Alternatives considered

Use the PRD's `app/` layout verbatim (conflicts with the template); keep the templates as separate reference folders (duplicate code, confusing).
