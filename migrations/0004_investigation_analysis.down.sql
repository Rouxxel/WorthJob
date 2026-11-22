-- =============================================================================
-- WorthJob migration 0004 (investigation_analysis) — down
-- Previous revision: 0003
-- Generated from Alembic by scripts/export_sql_migrations.py — DO NOT EDIT BY HAND.
-- Apply in order with: psql "$MIGRATIONS_DATABASE_URL" -f migrations/0004_investigation_analysis.down.sql
-- =============================================================================

BEGIN;

CREATE SCHEMA IF NOT EXISTS "worthjob";

-- Running downgrade 0004 -> 0003

ALTER TABLE worthjob.investigations DROP COLUMN analysis;

UPDATE worthjob.alembic_version SET version_num='0003' WHERE worthjob.alembic_version.version_num = '0004';

COMMIT;
