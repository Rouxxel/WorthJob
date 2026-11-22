-- =============================================================================
-- WorthJob migration 0005 (cv_parse_error) — down
-- Previous revision: 0004
-- Generated from Alembic by scripts/export_sql_migrations.py — DO NOT EDIT BY HAND.
-- Apply in order with: psql "$MIGRATIONS_DATABASE_URL" -f migrations/0005_cv_parse_error.down.sql
-- =============================================================================

BEGIN;

CREATE SCHEMA IF NOT EXISTS "worthjob";

-- Running downgrade 0005 -> 0004

ALTER TABLE worthjob.cv_documents DROP COLUMN parse_error;

UPDATE worthjob.alembic_version SET version_num='0004' WHERE worthjob.alembic_version.version_num = '0005';

COMMIT;
