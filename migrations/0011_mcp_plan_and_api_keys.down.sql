-- =============================================================================
-- WorthJob migration 0011 (mcp_plan_and_api_keys) — down
-- Previous revision: 0010
-- Generated from Alembic by scripts/export_sql_migrations.py — DO NOT EDIT BY HAND.
-- Apply in order with: psql "$MIGRATIONS_DATABASE_URL" -f migrations/0011_mcp_plan_and_api_keys.down.sql
-- =============================================================================

BEGIN;

CREATE SCHEMA IF NOT EXISTS "worthjob";

-- Running downgrade 0011 -> 0010

ALTER TABLE worthjob.investigations DROP CONSTRAINT ck_investigations_analysis_mode;

ALTER TABLE worthjob.investigations DROP CONSTRAINT ck_investigations_source;

UPDATE worthjob.users SET plan = 'pro' WHERE plan = 'mcp';

ALTER TABLE worthjob.users DROP CONSTRAINT ck_users_plan;

ALTER TABLE worthjob.users ADD CONSTRAINT ck_users_plan CHECK (plan IN ('free', 'plus', 'pro'));

ALTER TABLE worthjob.investigations DROP CONSTRAINT fk_investigations_api_key_id_api_keys;

DROP INDEX worthjob.ix_investigations_user_id_source_created_at;

ALTER TABLE worthjob.investigations DROP COLUMN analysis_mode;

ALTER TABLE worthjob.investigations DROP COLUMN api_key_id;

ALTER TABLE worthjob.investigations DROP COLUMN source;

DROP INDEX worthjob.uq_api_keys_key_hash;

DROP INDEX worthjob.ix_api_keys_user_id;

DROP TABLE worthjob.api_keys;

UPDATE worthjob.alembic_version SET version_num='0010' WHERE worthjob.alembic_version.version_num = '0011';

COMMIT;
