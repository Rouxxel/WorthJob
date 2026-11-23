-- =============================================================================
-- WorthJob migration 0013 (oauth_server) — up
-- Previous revision: 0012
-- Generated from Alembic by scripts/export_sql_migrations.py — DO NOT EDIT BY HAND.
-- Apply in order with: psql "$MIGRATIONS_DATABASE_URL" -f migrations/0013_oauth_server.up.sql
-- =============================================================================

BEGIN;

CREATE SCHEMA IF NOT EXISTS "worthjob";

-- Running upgrade 0012 -> 0013

CREATE TABLE worthjob.oauth_clients (
    client_name VARCHAR(120) NOT NULL, 
    redirect_uris VARCHAR(2048)[] NOT NULL, 
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_oauth_clients PRIMARY KEY (id)
);

CREATE TABLE worthjob.oauth_codes (
    client_id UUID NOT NULL, 
    user_id UUID NOT NULL, 
    code_hash BYTEA NOT NULL, 
    redirect_uri VARCHAR(2048) NOT NULL, 
    code_challenge VARCHAR(128) NOT NULL, 
    scopes VARCHAR(40)[] NOT NULL, 
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    used_at TIMESTAMP WITH TIME ZONE, 
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_oauth_codes PRIMARY KEY (id), 
    CONSTRAINT fk_oauth_codes_client_id_oauth_clients FOREIGN KEY(client_id) REFERENCES worthjob.oauth_clients (id) ON DELETE CASCADE, 
    CONSTRAINT fk_oauth_codes_user_id_users FOREIGN KEY(user_id) REFERENCES worthjob.users (id) ON DELETE CASCADE
);

CREATE UNIQUE INDEX uq_oauth_codes_code_hash ON worthjob.oauth_codes (code_hash);

CREATE TABLE worthjob.oauth_tokens (
    client_id UUID NOT NULL, 
    user_id UUID NOT NULL, 
    access_hash BYTEA NOT NULL, 
    refresh_hash BYTEA NOT NULL, 
    scopes VARCHAR(40)[] NOT NULL, 
    access_expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    refresh_expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    revoked_at TIMESTAMP WITH TIME ZONE, 
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_oauth_tokens PRIMARY KEY (id), 
    CONSTRAINT fk_oauth_tokens_client_id_oauth_clients FOREIGN KEY(client_id) REFERENCES worthjob.oauth_clients (id) ON DELETE CASCADE, 
    CONSTRAINT fk_oauth_tokens_user_id_users FOREIGN KEY(user_id) REFERENCES worthjob.users (id) ON DELETE CASCADE
);

CREATE INDEX ix_oauth_tokens_user_id ON worthjob.oauth_tokens (user_id);

CREATE UNIQUE INDEX uq_oauth_tokens_access_hash ON worthjob.oauth_tokens (access_hash);

CREATE UNIQUE INDEX uq_oauth_tokens_refresh_hash ON worthjob.oauth_tokens (refresh_hash);

ALTER TABLE "worthjob"."oauth_clients" ENABLE ROW LEVEL SECURITY;

ALTER TABLE "worthjob"."oauth_codes" ENABLE ROW LEVEL SECURITY;

ALTER TABLE "worthjob"."oauth_tokens" ENABLE ROW LEVEL SECURITY;

UPDATE worthjob.alembic_version SET version_num='0013' WHERE worthjob.alembic_version.version_num = '0012';

COMMIT;
