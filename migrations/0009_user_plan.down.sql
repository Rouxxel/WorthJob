-- =============================================================================
-- WorthJob migration 0009 (user_plan) — down
-- Previous revision: 0008
-- Generated from Alembic by scripts/export_sql_migrations.py — DO NOT EDIT BY HAND.
-- Apply in order with: psql "$MIGRATIONS_DATABASE_URL" -f migrations/0009_user_plan.down.sql
-- =============================================================================

BEGIN;

CREATE SCHEMA IF NOT EXISTS "worthjob";

-- Running downgrade 0009 -> 0008

ALTER TABLE worthjob.users DROP CONSTRAINT ck_users_plan;

ALTER TABLE worthjob.users DROP COLUMN plan;

UPDATE worthjob.alembic_version SET version_num='0008' WHERE worthjob.alembic_version.version_num = '0009';

COMMIT;
