-- =============================================================================
-- WorthJob migration 0012 (investigation_jobs_queue) — up
-- Previous revision: 0011
-- Generated from Alembic by scripts/export_sql_migrations.py — DO NOT EDIT BY HAND.
-- Apply in order with: psql "$MIGRATIONS_DATABASE_URL" -f migrations/0012_investigation_jobs_queue.up.sql
-- =============================================================================

BEGIN;

CREATE SCHEMA IF NOT EXISTS "worthjob";

-- Running upgrade 0011 -> 0012

CREATE TABLE worthjob.investigation_jobs (
    investigation_id UUID NOT NULL, 
    status VARCHAR(10) DEFAULT 'queued' NOT NULL, 
    attempts INTEGER DEFAULT 0 NOT NULL, 
    run_after TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    locked_by VARCHAR(120), 
    locked_at TIMESTAMP WITH TIME ZONE, 
    last_error_code VARCHAR(60), 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_investigation_jobs PRIMARY KEY (investigation_id), 
    CONSTRAINT ck_investigation_jobs_status CHECK (status IN ('queued', 'running', 'done', 'failed')), 
    CONSTRAINT fk_investigation_jobs_investigation_id_investigations FOREIGN KEY(investigation_id) REFERENCES worthjob.investigations (id) ON DELETE CASCADE
);

CREATE INDEX ix_investigation_jobs_status_run_after ON worthjob.investigation_jobs (status, run_after);

ALTER TABLE "worthjob"."investigation_jobs" ENABLE ROW LEVEL SECURITY;

UPDATE worthjob.alembic_version SET version_num='0012' WHERE worthjob.alembic_version.version_num = '0011';

COMMIT;
