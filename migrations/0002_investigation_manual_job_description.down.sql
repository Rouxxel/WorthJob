-- =============================================================================
-- WorthJob migration 0002 (investigation_manual_job_description) — down
-- Previous revision: 0001
-- Generated from Alembic by scripts/export_sql_migrations.py — DO NOT EDIT BY HAND.
-- Apply in order with: psql "$MIGRATIONS_DATABASE_URL" -f migrations/0002_investigation_manual_job_description.down.sql
-- =============================================================================

BEGIN;

CREATE SCHEMA IF NOT EXISTS "worthjob";

-- Running downgrade 0002 -> 0001

ALTER TABLE worthjob.investigations DROP COLUMN manual_job_description;

UPDATE worthjob.alembic_version SET version_num='0001' WHERE worthjob.alembic_version.version_num = '0002';

COMMIT;
