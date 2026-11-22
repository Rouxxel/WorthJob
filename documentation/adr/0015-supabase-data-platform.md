# ADR-0015: Supabase is the data platform

- **Status:** Accepted
- **Date:** 2026-11-22
- **Plan reference:** [IMPLEMENTATION_PLAN.md §2](../IMPLEMENTATION_PLAN.md#2-architecture-decisions)

## Context

The product owner chose Supabase for PostgreSQL and already created the project (region `eu-west-1`).

## Decision

Use Supabase PostgreSQL for all application data and Supabase Storage for CVs. Security posture: only the backend talks to Supabase (the extension holds no Supabase keys); WorthJob tables live in the `worthjob` schema, which is not exposed through the Data API; RLS is enabled on every table with no `anon`/`authenticated` policies; the bucket is private; SSL is required. The API uses the session pooler and migrations use the direct connection (or the pooler on IPv4-only networks). Supabase Auth, Realtime, Edge Functions and Supabase CLI migrations are not used.

## Consequences

A managed database and storage in an EU region. Publishable/anon and service_role keys are not needed. Tests use a local `supabase/postgres` container, never the project.

## Alternatives considered

Self-hosted Postgres; using the Data API from the extension (rejected: it would put keys in the client and depend entirely on RLS policies).
