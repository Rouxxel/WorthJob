-- =============================================================================
-- WorthJob migration 0007 (investigation_feedback) — down
-- Previous revision: 0006
-- Generated from Alembic by scripts/export_sql_migrations.py — DO NOT EDIT BY HAND.
-- Apply in order with: psql "$MIGRATIONS_DATABASE_URL" -f migrations/0007_investigation_feedback.down.sql
-- =============================================================================

BEGIN;

CREATE SCHEMA IF NOT EXISTS "worthjob";

-- Running downgrade 0007 -> 0006

DROP INDEX worthjob.uq_investigation_feedback_investigation_user;

DROP INDEX worthjob.ix_investigation_feedback_user_id;

DROP TABLE worthjob.investigation_feedback;

UPDATE worthjob.alembic_version SET version_num='0006' WHERE worthjob.alembic_version.version_num = '0007';

COMMIT;
