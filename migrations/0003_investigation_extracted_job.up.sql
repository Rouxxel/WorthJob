-- =============================================================================
-- WorthJob migration 0003 (investigation_extracted_job) — up
-- Previous revision: 0002
-- Generated from Alembic by scripts/export_sql_migrations.py — DO NOT EDIT BY HAND.
-- Apply in order with: psql "$MIGRATIONS_DATABASE_URL" -f migrations/0003_investigation_extracted_job.up.sql
-- =============================================================================

BEGIN;

CREATE SCHEMA IF NOT EXISTS "worthjob";

-- Running upgrade 0002 -> 0003

ALTER TABLE worthjob.investigations ADD COLUMN extracted_job JSONB;

UPDATE worthjob.alembic_version SET version_num='0003' WHERE worthjob.alembic_version.version_num = '0002';

COMMIT;
