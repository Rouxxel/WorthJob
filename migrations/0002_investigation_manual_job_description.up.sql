-- =============================================================================
-- WorthJob migration 0002 (investigation_manual_job_description) — up
-- Previous revision: 0001
-- Generated from Alembic by scripts/export_sql_migrations.py — DO NOT EDIT BY HAND.
-- Apply in order with: psql "$MIGRATIONS_DATABASE_URL" -f migrations/0002_investigation_manual_job_description.up.sql
-- =============================================================================

BEGIN;

CREATE SCHEMA IF NOT EXISTS "worthjob";

-- Running upgrade 0001 -> 0002

ALTER TABLE worthjob.investigations ADD COLUMN manual_job_description TEXT;

UPDATE worthjob.alembic_version SET version_num='0002' WHERE worthjob.alembic_version.version_num = '0001';

COMMIT;
