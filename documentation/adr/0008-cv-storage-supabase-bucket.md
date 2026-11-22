# ADR-0008: CV storage in a private Supabase Storage bucket

- **Status:** Accepted
- **Date:** 2026-11-22
- **Plan reference:** [IMPLEMENTATION_PLAN.md §2](../IMPLEMENTATION_PLAN.md#2-architecture-decisions)

## Context

PRD §12.4: CVs need private, durable object storage, not database tables or an ephemeral disk.

## Decision

`StorageProvider` with `supabase_storage.py` (Supabase Storage through its S3-compatible API with `boto3`, path-style addressing, server-side access keys) as the default, and `local_storage.py` (`secure_file_io` with an allowed root) for tests, CI and offline work. The `cv-documents` bucket is private and created once in the dashboard.

## Consequences

One vendor for database and files. The S3 keys bypass RLS, so they are backend-only secrets.

## Alternatives considered

Postgres `bytea` (forbidden by the PRD); AWS S3 or Cloudflare R2 (an extra vendor).
