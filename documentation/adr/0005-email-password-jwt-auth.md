# ADR-0005: Email + password with Argon2id and short-lived JWTs

- **Status:** Accepted
- **Date:** 2026-11-22
- **Plan reference:** [IMPLEMENTATION_PLAN.md §2](../IMPLEMENTATION_PLAN.md#2-architecture-decisions)

## Context

The extension needs authenticated API calls (PRD §17). Supabase Auth is available but not required (ADR-015).

## Decision

WorthJob's own `users` table, Argon2id password hashing, and HS256 JWT access tokens signed with `JWT_SECRET` (at least 43 random characters; UUIDs are rejected), sent as `Authorization: Bearer`. Tokens are stored in `chrome.storage.local`. Refresh tokens are P1.

## Consequences

Stateless and easy to call from the extension. `JWT_SECRET` must never be the Supabase JWT secret.

## Alternatives considered

Cookie sessions (awkward cross-origin from an extension); Supabase Auth (Open Question 10); OAuth (P2).
