-- =============================================================================
-- WorthJob migration 0008 (retrieval_method_extract) — down
-- Previous revision: 0007
-- Generated from Alembic by scripts/export_sql_migrations.py — DO NOT EDIT BY HAND.
-- Apply in order with: psql "$MIGRATIONS_DATABASE_URL" -f migrations/0008_retrieval_method_extract.down.sql
-- =============================================================================

BEGIN;

CREATE SCHEMA IF NOT EXISTS "worthjob";

-- Running downgrade 0008 -> 0007

UPDATE worthjob.jobs SET retrieval_method = 'fetch' WHERE retrieval_method = 'extract';

ALTER TABLE worthjob.jobs DROP CONSTRAINT ck_jobs_retrieval_method;

ALTER TABLE worthjob.jobs ADD CONSTRAINT ck_jobs_retrieval_method CHECK (retrieval_method IN ('fetch', 'manual', 'apify'));

UPDATE worthjob.alembic_version SET version_num='0007' WHERE worthjob.alembic_version.version_num = '0008';

COMMIT;
