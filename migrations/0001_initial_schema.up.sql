-- =============================================================================
-- WorthJob migration 0001 (initial_schema) — up
-- Previous revision: base
-- Generated from Alembic by scripts/export_sql_migrations.py — DO NOT EDIT BY HAND.
-- Apply in order with: psql "$MIGRATIONS_DATABASE_URL" -f migrations/0001_initial_schema.up.sql
-- =============================================================================

BEGIN;

CREATE SCHEMA IF NOT EXISTS "worthjob";

CREATE TABLE worthjob.alembic_version (
    version_num VARCHAR(32) NOT NULL, 
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

-- Running upgrade  -> 0001

CREATE TABLE worthjob.jobs (
    normalized_url VARCHAR(2048) NOT NULL, 
    source_url VARCHAR(2048) NOT NULL, 
    domain VARCHAR(255) NOT NULL, 
    title VARCHAR(300), 
    company VARCHAR(300), 
    location VARCHAR(300), 
    employment_type VARCHAR(50), 
    work_mode VARCHAR(50), 
    salary JSONB, 
    description_text TEXT, 
    structured JSONB DEFAULT '{}'::jsonb NOT NULL, 
    retrieval_method VARCHAR(20) DEFAULT 'fetch' NOT NULL, 
    content_hash VARCHAR(64), 
    retrieved_at TIMESTAMP WITH TIME ZONE, 
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_jobs PRIMARY KEY (id), 
    CONSTRAINT ck_jobs_retrieval_method CHECK (retrieval_method IN ('fetch', 'manual', 'apify'))
);

CREATE UNIQUE INDEX uq_jobs_normalized_url ON worthjob.jobs (normalized_url);

CREATE TABLE worthjob.users (
    email VARCHAR(254) NOT NULL, 
    password_hash VARCHAR(255) NOT NULL, 
    is_admin BOOLEAN DEFAULT false NOT NULL, 
    is_test_account BOOLEAN DEFAULT false NOT NULL, 
    failed_login_count INTEGER DEFAULT 0 NOT NULL, 
    locked_until TIMESTAMP WITH TIME ZONE, 
    last_login_at TIMESTAMP WITH TIME ZONE, 
    deleted_at TIMESTAMP WITH TIME ZONE, 
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_users PRIMARY KEY (id)
);

CREATE UNIQUE INDEX uq_users_email ON worthjob.users (email);

CREATE TABLE worthjob.analytics_events (
    user_id UUID, 
    anonymous_install_id VARCHAR(64), 
    event_name VARCHAR(50) NOT NULL, 
    properties JSONB DEFAULT '{}'::jsonb NOT NULL, 
    is_test BOOLEAN DEFAULT false NOT NULL, 
    occurred_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    CONSTRAINT pk_analytics_events PRIMARY KEY (id), 
    CONSTRAINT fk_analytics_events_user_id_users FOREIGN KEY(user_id) REFERENCES worthjob.users (id) ON DELETE CASCADE
);

CREATE INDEX ix_analytics_events_event_name_occurred_at ON worthjob.analytics_events (event_name, occurred_at);

CREATE INDEX ix_analytics_events_user_id ON worthjob.analytics_events (user_id);

CREATE TABLE worthjob.cv_documents (
    user_id UUID NOT NULL, 
    storage_key VARCHAR(512) NOT NULL, 
    original_filename VARCHAR(255) NOT NULL, 
    size_bytes BIGINT NOT NULL, 
    sha256 VARCHAR(64) NOT NULL, 
    uploaded_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    status VARCHAR(20) DEFAULT 'uploaded' NOT NULL, 
    is_active BOOLEAN DEFAULT true NOT NULL, 
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_cv_documents PRIMARY KEY (id), 
    CONSTRAINT ck_cv_documents_status CHECK (status IN ('uploaded', 'parsed', 'failed')), 
    CONSTRAINT fk_cv_documents_user_id_users FOREIGN KEY(user_id) REFERENCES worthjob.users (id) ON DELETE CASCADE
);

CREATE INDEX ix_cv_documents_user_id ON worthjob.cv_documents (user_id);

CREATE TABLE worthjob.investigations (
    user_id UUID NOT NULL, 
    job_id UUID NOT NULL, 
    status VARCHAR(30) DEFAULT 'queued' NOT NULL, 
    stage VARCHAR(30), 
    progress_pct SMALLINT DEFAULT 0 NOT NULL, 
    error_code VARCHAR(60), 
    error_message_public VARCHAR(500), 
    candidate_profile_snapshot JSONB, 
    preferences_snapshot JSONB, 
    recommendation_label VARCHAR(30), 
    overall_score NUMERIC(5, 2), 
    confidence VARCHAR(10), 
    weights_used JSONB DEFAULT '{}'::jsonb NOT NULL, 
    engine_versions JSONB DEFAULT '{}'::jsonb NOT NULL, 
    prompt_versions JSONB DEFAULT '{}'::jsonb NOT NULL, 
    started_at TIMESTAMP WITH TIME ZONE, 
    completed_at TIMESTAMP WITH TIME ZONE, 
    deleted_at TIMESTAMP WITH TIME ZONE, 
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_investigations PRIMARY KEY (id), 
    CONSTRAINT ck_investigations_confidence CHECK (confidence IS NULL OR confidence IN ('low', 'medium', 'high')), 
    CONSTRAINT ck_investigations_recommendation_label CHECK (recommendation_label IS NULL OR recommendation_label IN ('strong_opportunity', 'worth_considering', 'proceed_with_caution', 'low_priority', 'do_not_apply')), 
    CONSTRAINT ck_investigations_status CHECK (status IN ('queued', 'fetching', 'extracting', 'researching', 'analyzing', 'scoring', 'completed', 'needs_manual_input', 'failed')), 
    CONSTRAINT ck_investigations_overall_score CHECK (overall_score IS NULL OR (overall_score >= 0 AND overall_score <= 100)), 
    CONSTRAINT ck_investigations_progress_pct CHECK (progress_pct >= 0 AND progress_pct <= 100), 
    CONSTRAINT fk_investigations_job_id_jobs FOREIGN KEY(job_id) REFERENCES worthjob.jobs (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_investigations_user_id_users FOREIGN KEY(user_id) REFERENCES worthjob.users (id) ON DELETE CASCADE
);

CREATE INDEX ix_investigations_job_id ON worthjob.investigations (job_id);

CREATE INDEX ix_investigations_status ON worthjob.investigations (status);

CREATE INDEX ix_investigations_user_id_created_at ON worthjob.investigations (user_id, created_at);

CREATE TABLE worthjob.user_preferences (
    user_id UUID NOT NULL, 
    data JSONB DEFAULT '{}'::jsonb NOT NULL, 
    completed_at TIMESTAMP WITH TIME ZONE, 
    version INTEGER DEFAULT 1 NOT NULL, 
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_user_preferences PRIMARY KEY (id), 
    CONSTRAINT fk_user_preferences_user_id_users FOREIGN KEY(user_id) REFERENCES worthjob.users (id) ON DELETE CASCADE
);

CREATE UNIQUE INDEX uq_user_preferences_user_id ON worthjob.user_preferences (user_id);

CREATE TABLE worthjob.user_profiles (
    user_id UUID NOT NULL, 
    display_name VARCHAR(120), 
    career_goals TEXT, 
    current_priorities JSONB DEFAULT '{}'::jsonb NOT NULL, 
    profile_updated_at TIMESTAMP WITH TIME ZONE, 
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_user_profiles PRIMARY KEY (id), 
    CONSTRAINT fk_user_profiles_user_id_users FOREIGN KEY(user_id) REFERENCES worthjob.users (id) ON DELETE CASCADE
);

CREATE UNIQUE INDEX uq_user_profiles_user_id ON worthjob.user_profiles (user_id);

CREATE TABLE worthjob.alignment_assessments (
    investigation_id UUID NOT NULL, 
    alignment_score SMALLINT, 
    confidence VARCHAR(10), 
    matches JSONB DEFAULT '[]'::jsonb NOT NULL, 
    conflicts JSONB DEFAULT '[]'::jsonb NOT NULL, 
    unknowns JSONB DEFAULT '[]'::jsonb NOT NULL, 
    dealbreakers JSONB DEFAULT '[]'::jsonb NOT NULL, 
    explanation TEXT, 
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_alignment_assessments PRIMARY KEY (id), 
    CONSTRAINT ck_alignment_assessments_confidence CHECK (confidence IS NULL OR confidence IN ('low', 'medium', 'high')), 
    CONSTRAINT ck_alignment_assessments_alignment_score CHECK (alignment_score IS NULL OR (alignment_score >= 0 AND alignment_score <= 100)), 
    CONSTRAINT fk_alignment_assessments_investigation_id_investigations FOREIGN KEY(investigation_id) REFERENCES worthjob.investigations (id) ON DELETE CASCADE
);

CREATE UNIQUE INDEX uq_alignment_assessments_investigation_id ON worthjob.alignment_assessments (investigation_id);

CREATE TABLE worthjob.candidate_profiles (
    user_id UUID NOT NULL, 
    cv_document_id UUID, 
    data JSONB DEFAULT '{}'::jsonb NOT NULL, 
    user_reviewed_at TIMESTAMP WITH TIME ZONE, 
    version INTEGER DEFAULT 1 NOT NULL, 
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_candidate_profiles PRIMARY KEY (id), 
    CONSTRAINT fk_candidate_profiles_cv_document_id_cv_documents FOREIGN KEY(cv_document_id) REFERENCES worthjob.cv_documents (id) ON DELETE SET NULL, 
    CONSTRAINT fk_candidate_profiles_user_id_users FOREIGN KEY(user_id) REFERENCES worthjob.users (id) ON DELETE CASCADE
);

CREATE INDEX ix_candidate_profiles_user_id ON worthjob.candidate_profiles (user_id);

CREATE TABLE worthjob.evidence (
    investigation_id UUID NOT NULL, 
    source_type VARCHAR(20) NOT NULL, 
    url VARCHAR(2048) NOT NULL, 
    title VARCHAR(500), 
    publisher VARCHAR(255), 
    published_at TIMESTAMP WITH TIME ZONE, 
    retrieved_at TIMESTAMP WITH TIME ZONE, 
    summary TEXT, 
    reliability VARCHAR(20) NOT NULL, 
    position INTEGER DEFAULT 0 NOT NULL, 
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_evidence PRIMARY KEY (id), 
    CONSTRAINT ck_evidence_reliability CHECK (reliability IN ('official', 'independent', 'anecdotal')), 
    CONSTRAINT ck_evidence_source_type CHECK (source_type IN ('job_page', 'official_site', 'careers_page', 'search_result', 'community')), 
    CONSTRAINT fk_evidence_investigation_id_investigations FOREIGN KEY(investigation_id) REFERENCES worthjob.investigations (id) ON DELETE CASCADE
);

CREATE INDEX ix_evidence_investigation_id ON worthjob.evidence (investigation_id);

CREATE TABLE worthjob.fit_assessments (
    investigation_id UUID NOT NULL, 
    status VARCHAR(20) DEFAULT 'unavailable' NOT NULL, 
    fit_score SMALLINT, 
    confidence VARCHAR(10), 
    matching_skills JSONB DEFAULT '[]'::jsonb NOT NULL, 
    missing_or_unverified JSONB DEFAULT '[]'::jsonb NOT NULL, 
    relevant_experience JSONB DEFAULT '[]'::jsonb NOT NULL, 
    experience_gaps JSONB DEFAULT '[]'::jsonb NOT NULL, 
    explanation TEXT, 
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_fit_assessments PRIMARY KEY (id), 
    CONSTRAINT ck_fit_assessments_confidence CHECK (confidence IS NULL OR confidence IN ('low', 'medium', 'high')), 
    CONSTRAINT ck_fit_assessments_status CHECK (status IN ('available', 'limited', 'unavailable')), 
    CONSTRAINT ck_fit_assessments_fit_score CHECK (fit_score IS NULL OR (fit_score >= 0 AND fit_score <= 100)), 
    CONSTRAINT fk_fit_assessments_investigation_id_investigations FOREIGN KEY(investigation_id) REFERENCES worthjob.investigations (id) ON DELETE CASCADE
);

CREATE UNIQUE INDEX uq_fit_assessments_investigation_id ON worthjob.fit_assessments (investigation_id);

CREATE TABLE worthjob.risk_reports (
    investigation_id UUID NOT NULL, 
    scam_risk SMALLINT, 
    ghost_job_risk SMALLINT, 
    transparency SMALLINT, 
    trust_score SMALLINT, 
    confidence VARCHAR(10), 
    critical_flags JSONB DEFAULT '[]'::jsonb NOT NULL, 
    findings JSONB DEFAULT '[]'::jsonb NOT NULL, 
    verification_steps JSONB DEFAULT '[]'::jsonb NOT NULL, 
    id UUID DEFAULT gen_random_uuid() NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_risk_reports PRIMARY KEY (id), 
    CONSTRAINT ck_risk_reports_confidence CHECK (confidence IS NULL OR confidence IN ('low', 'medium', 'high')), 
    CONSTRAINT ck_risk_reports_ghost_job_risk CHECK (ghost_job_risk IS NULL OR (ghost_job_risk >= 0 AND ghost_job_risk <= 100)), 
    CONSTRAINT ck_risk_reports_scam_risk CHECK (scam_risk IS NULL OR (scam_risk >= 0 AND scam_risk <= 100)), 
    CONSTRAINT ck_risk_reports_transparency CHECK (transparency IS NULL OR (transparency >= 0 AND transparency <= 100)), 
    CONSTRAINT ck_risk_reports_trust_score CHECK (trust_score IS NULL OR (trust_score >= 0 AND trust_score <= 100)), 
    CONSTRAINT fk_risk_reports_investigation_id_investigations FOREIGN KEY(investigation_id) REFERENCES worthjob.investigations (id) ON DELETE CASCADE
);

CREATE UNIQUE INDEX uq_risk_reports_investigation_id ON worthjob.risk_reports (investigation_id);

ALTER TABLE "worthjob"."alembic_version" ENABLE ROW LEVEL SECURITY;

ALTER TABLE "worthjob"."users" ENABLE ROW LEVEL SECURITY;

ALTER TABLE "worthjob"."user_profiles" ENABLE ROW LEVEL SECURITY;

ALTER TABLE "worthjob"."cv_documents" ENABLE ROW LEVEL SECURITY;

ALTER TABLE "worthjob"."candidate_profiles" ENABLE ROW LEVEL SECURITY;

ALTER TABLE "worthjob"."user_preferences" ENABLE ROW LEVEL SECURITY;

ALTER TABLE "worthjob"."jobs" ENABLE ROW LEVEL SECURITY;

ALTER TABLE "worthjob"."investigations" ENABLE ROW LEVEL SECURITY;

ALTER TABLE "worthjob"."risk_reports" ENABLE ROW LEVEL SECURITY;

ALTER TABLE "worthjob"."fit_assessments" ENABLE ROW LEVEL SECURITY;

ALTER TABLE "worthjob"."alignment_assessments" ENABLE ROW LEVEL SECURITY;

ALTER TABLE "worthjob"."evidence" ENABLE ROW LEVEL SECURITY;

ALTER TABLE "worthjob"."analytics_events" ENABLE ROW LEVEL SECURITY;

INSERT INTO worthjob.alembic_version (version_num) VALUES ('0001') RETURNING worthjob.alembic_version.version_num;

COMMIT;
