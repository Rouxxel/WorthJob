-- =============================================================================
-- WorthJob migration 0010 (plan_pro) — down
-- Previous revision: 0009
-- Generated from Alembic by scripts/export_sql_migrations.py — DO NOT EDIT BY HAND.
-- Apply in order with: psql "$MIGRATIONS_DATABASE_URL" -f migrations/0010_plan_pro.down.sql
-- =============================================================================

BEGIN;

CREATE SCHEMA IF NOT EXISTS "worthjob";

-- Running downgrade 0010 -> 0009

UPDATE worthjob.users SET plan = 'plus' WHERE plan = 'pro';

ALTER TABLE worthjob.users DROP CONSTRAINT ck_users_plan;

ALTER TABLE worthjob.users ADD CONSTRAINT ck_users_plan CHECK (plan IN ('free', 'plus'));

UPDATE worthjob.alembic_version SET version_num='0009' WHERE worthjob.alembic_version.version_num = '0010';

COMMIT;
