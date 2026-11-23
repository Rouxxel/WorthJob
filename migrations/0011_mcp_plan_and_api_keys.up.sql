-- =============================================================================
-- WorthJob migration 0011 (mcp_plan_and_api_keys) — up
-- Previous revision: 0010
-- Generated from Alembic by scripts/export_sql_migrations.py — DO NOT EDIT BY HAND.
-- Apply in order with: psql "$MIGRATIONS_DATABASE_URL" -f migrations/0011_mcp_plan_and_api_keys.up.sql
-- =============================================================================

BEGIN;

CREATE SCHEMA IF NOT EXISTS "worthjob";

-- Running upgrade 0010 -> 0011

CREATE TABLE worthjob.api_keys (
    user_id UUID NOT NULL, 
    name VARCHAR(60) NOT NULL, 
    prefix VARCHAR(16) NOT NULL, 
    key_hash BYTEA NOT NULL, 
    scopes VARCHAR(40)[] NOT NULL, 
    last_used_at TIMESTAMP WITH TIME ZONE, 
    expires_at TIMESTAMP WITH TIME ZONE, 
    revoked_at TIMESTAMP WITH TIME ZONE, 
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_api_keys PRIMARY KEY (id), 
    CONSTRAINT fk_api_keys_user_id_users FOREIGN KEY(user_id) REFERENCES worthjob.users (id) ON DELETE CASCADE
);

CREATE INDEX ix_api_keys_user_id ON worthjob.api_keys (user_id);

CREATE UNIQUE INDEX uq_api_keys_key_hash ON worthjob.api_keys (key_hash);

ALTER TABLE worthjob.investigations ADD COLUMN source VARCHAR(12) DEFAULT 'extension' NOT NULL;

ALTER TABLE worthjob.investigations ADD COLUMN api_key_id UUID;

ALTER TABLE worthjob.investigations ADD COLUMN analysis_mode VARCHAR(12) DEFAULT 'full' NOT NULL;

CREATE INDEX ix_investigations_user_id_source_created_at ON worthjob.investigations (user_id, source, created_at);

ALTER TABLE worthjob.investigations ADD CONSTRAINT fk_investigations_api_key_id_api_keys FOREIGN KEY(api_key_id) REFERENCES worthjob.api_keys (id) ON DELETE SET NULL;

ALTER TABLE "worthjob"."api_keys" ENABLE ROW LEVEL SECURITY;

ALTER TABLE worthjob.users DROP CONSTRAINT ck_users_plan;

ALTER TABLE worthjob.users ADD CONSTRAINT ck_users_plan CHECK (plan IN ('free', 'plus', 'pro', 'mcp'));

ALTER TABLE worthjob.investigations ADD CONSTRAINT ck_investigations_source CHECK (source IN ('extension', 'api'));

ALTER TABLE worthjob.investigations ADD CONSTRAINT ck_investigations_analysis_mode CHECK (analysis_mode IN ('full', 'evidence'));

UPDATE worthjob.alembic_version SET version_num='0011' WHERE worthjob.alembic_version.version_num = '0010';

COMMIT;
