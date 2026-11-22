-- =============================================================================
-- WorthJob migration 0006 (fit_alignment_details) — down
-- Previous revision: 0005
-- Generated from Alembic by scripts/export_sql_migrations.py — DO NOT EDIT BY HAND.
-- Apply in order with: psql "$MIGRATIONS_DATABASE_URL" -f migrations/0006_fit_alignment_details.down.sql
-- =============================================================================

BEGIN;

CREATE SCHEMA IF NOT EXISTS "worthjob";

-- Running downgrade 0006 -> 0005

ALTER TABLE worthjob.alignment_assessments DROP CONSTRAINT ck_alignment_assessments_status;

ALTER TABLE worthjob.fit_assessments DROP COLUMN requirements;

ALTER TABLE worthjob.alignment_assessments DROP COLUMN dimensions;

ALTER TABLE worthjob.alignment_assessments DROP COLUMN status;

UPDATE worthjob.alembic_version SET version_num='0005' WHERE worthjob.alembic_version.version_num = '0006';

COMMIT;
