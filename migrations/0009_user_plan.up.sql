-- =============================================================================
-- WorthJob migration 0009 (user_plan) — up
-- Previous revision: 0008
-- Generated from Alembic by scripts/export_sql_migrations.py — DO NOT EDIT BY HAND.
-- Apply in order with: psql "$MIGRATIONS_DATABASE_URL" -f migrations/0009_user_plan.up.sql
-- =============================================================================

BEGIN;

CREATE SCHEMA IF NOT EXISTS "worthjob";

-- Running upgrade 0008 -> 0009

ALTER TABLE worthjob.users ADD COLUMN plan VARCHAR(10) DEFAULT 'free' NOT NULL;

ALTER TABLE worthjob.users ADD CONSTRAINT ck_users_plan CHECK (plan IN ('free', 'plus'));

UPDATE worthjob.alembic_version SET version_num='0009' WHERE worthjob.alembic_version.version_num = '0008';

COMMIT;
