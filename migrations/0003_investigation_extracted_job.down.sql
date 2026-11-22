-- =============================================================================
-- WorthJob migration 0003 (investigation_extracted_job) — down
-- Previous revision: 0002
-- Generated from Alembic by scripts/export_sql_migrations.py — DO NOT EDIT BY HAND.
-- Apply in order with: psql "$MIGRATIONS_DATABASE_URL" -f migrations/0003_investigation_extracted_job.down.sql
-- =============================================================================

BEGIN;

CREATE SCHEMA IF NOT EXISTS "worthjob";

-- Running downgrade 0003 -> 0002

ALTER TABLE worthjob.investigations DROP COLUMN extracted_job;

UPDATE worthjob.alembic_version SET version_num='0002' WHERE worthjob.alembic_version.version_num = '0003';

COMMIT;
