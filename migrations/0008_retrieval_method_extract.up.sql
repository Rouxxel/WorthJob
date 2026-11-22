-- =============================================================================
-- WorthJob migration 0008 (retrieval_method_extract) — up
-- Previous revision: 0007
-- Generated from Alembic by scripts/export_sql_migrations.py — DO NOT EDIT BY HAND.
-- Apply in order with: psql "$MIGRATIONS_DATABASE_URL" -f migrations/0008_retrieval_method_extract.up.sql
-- =============================================================================

BEGIN;

CREATE SCHEMA IF NOT EXISTS "worthjob";

-- Running upgrade 0007 -> 0008

ALTER TABLE worthjob.jobs DROP CONSTRAINT ck_jobs_retrieval_method;

ALTER TABLE worthjob.jobs ADD CONSTRAINT ck_jobs_retrieval_method CHECK (retrieval_method IN ('fetch', 'manual', 'apify', 'extract'));

UPDATE worthjob.alembic_version SET version_num='0008' WHERE worthjob.alembic_version.version_num = '0007';

COMMIT;
