-- =============================================================================
-- WorthJob migration 0013 (oauth_server) — down
-- Previous revision: 0012
-- Generated from Alembic by scripts/export_sql_migrations.py — DO NOT EDIT BY HAND.
-- Apply in order with: psql "$MIGRATIONS_DATABASE_URL" -f migrations/0013_oauth_server.down.sql
-- =============================================================================

BEGIN;

CREATE SCHEMA IF NOT EXISTS "worthjob";

-- Running downgrade 0013 -> 0012

DROP INDEX worthjob.uq_oauth_tokens_refresh_hash;

DROP INDEX worthjob.uq_oauth_tokens_access_hash;

DROP INDEX worthjob.ix_oauth_tokens_user_id;

DROP TABLE worthjob.oauth_tokens;

DROP INDEX worthjob.uq_oauth_codes_code_hash;

DROP TABLE worthjob.oauth_codes;

DROP TABLE worthjob.oauth_clients;

UPDATE worthjob.alembic_version SET version_num='0012' WHERE worthjob.alembic_version.version_num = '0013';

COMMIT;
