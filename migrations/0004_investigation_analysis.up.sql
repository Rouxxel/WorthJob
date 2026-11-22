-- =============================================================================
-- WorthJob migration 0004 (investigation_analysis) — up
-- Previous revision: 0003
-- Generated from Alembic by scripts/export_sql_migrations.py — DO NOT EDIT BY HAND.
-- Apply in order with: psql "$MIGRATIONS_DATABASE_URL" -f migrations/0004_investigation_analysis.up.sql
-- =============================================================================

BEGIN;

CREATE SCHEMA IF NOT EXISTS "worthjob";

-- Running upgrade 0003 -> 0004

ALTER TABLE worthjob.investigations ADD COLUMN analysis JSONB;

UPDATE worthjob.alembic_version SET version_num='0004' WHERE worthjob.alembic_version.version_num = '0003';

COMMIT;
