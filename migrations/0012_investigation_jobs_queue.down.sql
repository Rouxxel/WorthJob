-- =============================================================================
-- WorthJob migration 0012 (investigation_jobs_queue) — down
-- Previous revision: 0011
-- Generated from Alembic by scripts/export_sql_migrations.py — DO NOT EDIT BY HAND.
-- Apply in order with: psql "$MIGRATIONS_DATABASE_URL" -f migrations/0012_investigation_jobs_queue.down.sql
-- =============================================================================

BEGIN;

CREATE SCHEMA IF NOT EXISTS "worthjob";

-- Running downgrade 0012 -> 0011

DROP INDEX worthjob.ix_investigation_jobs_status_run_after;

DROP TABLE worthjob.investigation_jobs;

UPDATE worthjob.alembic_version SET version_num='0011' WHERE worthjob.alembic_version.version_num = '0012';

COMMIT;
