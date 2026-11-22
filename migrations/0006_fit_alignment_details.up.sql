-- =============================================================================
-- WorthJob migration 0006 (fit_alignment_details) — up
-- Previous revision: 0005
-- Generated from Alembic by scripts/export_sql_migrations.py — DO NOT EDIT BY HAND.
-- Apply in order with: psql "$MIGRATIONS_DATABASE_URL" -f migrations/0006_fit_alignment_details.up.sql
-- =============================================================================

BEGIN;

CREATE SCHEMA IF NOT EXISTS "worthjob";

-- Running upgrade 0005 -> 0006

ALTER TABLE worthjob.alignment_assessments ADD COLUMN status VARCHAR(20) DEFAULT 'unavailable' NOT NULL;

ALTER TABLE worthjob.alignment_assessments ADD COLUMN dimensions JSONB DEFAULT '[]'::jsonb NOT NULL;

ALTER TABLE worthjob.fit_assessments ADD COLUMN requirements JSONB DEFAULT '[]'::jsonb NOT NULL;

ALTER TABLE worthjob.alignment_assessments ADD CONSTRAINT ck_alignment_assessments_status CHECK (status IN ('available', 'limited', 'unavailable'));

UPDATE worthjob.alembic_version SET version_num='0006' WHERE worthjob.alembic_version.version_num = '0005';

COMMIT;
