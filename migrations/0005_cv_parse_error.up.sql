-- =============================================================================
-- WorthJob migration 0005 (cv_parse_error) — up
-- Previous revision: 0004
-- Generated from Alembic by scripts/export_sql_migrations.py — DO NOT EDIT BY HAND.
-- Apply in order with: psql "$MIGRATIONS_DATABASE_URL" -f migrations/0005_cv_parse_error.up.sql
-- =============================================================================

BEGIN;

CREATE SCHEMA IF NOT EXISTS "worthjob";

-- Running upgrade 0004 -> 0005

ALTER TABLE worthjob.cv_documents ADD COLUMN parse_error VARCHAR(300);

UPDATE worthjob.alembic_version SET version_num='0005' WHERE worthjob.alembic_version.version_num = '0004';

COMMIT;
