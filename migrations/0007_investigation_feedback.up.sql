-- =============================================================================
-- WorthJob migration 0007 (investigation_feedback) — up
-- Previous revision: 0006
-- Generated from Alembic by scripts/export_sql_migrations.py — DO NOT EDIT BY HAND.
-- Apply in order with: psql "$MIGRATIONS_DATABASE_URL" -f migrations/0007_investigation_feedback.up.sql
-- =============================================================================

BEGIN;

CREATE SCHEMA IF NOT EXISTS "worthjob";

-- Running upgrade 0006 -> 0007

CREATE TABLE worthjob.investigation_feedback (
    investigation_id UUID NOT NULL, 
    user_id UUID NOT NULL, 
    useful BOOLEAN NOT NULL, 
    changed_decision BOOLEAN, 
    inaccurate_finding BOOLEAN DEFAULT false NOT NULL, 
    finding_id VARCHAR(80), 
    comment VARCHAR(500), 
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_investigation_feedback PRIMARY KEY (id), 
    CONSTRAINT fk_investigation_feedback_investigation_id_investigations FOREIGN KEY(investigation_id) REFERENCES worthjob.investigations (id) ON DELETE CASCADE, 
    CONSTRAINT fk_investigation_feedback_user_id_users FOREIGN KEY(user_id) REFERENCES worthjob.users (id) ON DELETE CASCADE
);

CREATE INDEX ix_investigation_feedback_user_id ON worthjob.investigation_feedback (user_id);

CREATE UNIQUE INDEX uq_investigation_feedback_investigation_user ON worthjob.investigation_feedback (investigation_id, user_id);

ALTER TABLE worthjob.investigation_feedback ENABLE ROW LEVEL SECURITY;

UPDATE worthjob.alembic_version SET version_num='0007' WHERE worthjob.alembic_version.version_num = '0006';

COMMIT;
