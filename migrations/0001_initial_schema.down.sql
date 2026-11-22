-- =============================================================================
-- WorthJob migration 0001 (initial_schema) — down
-- Previous revision: base
-- Generated from Alembic by scripts/export_sql_migrations.py — DO NOT EDIT BY HAND.
-- Apply in order with: psql "$MIGRATIONS_DATABASE_URL" -f migrations/0001_initial_schema.down.sql
-- =============================================================================

BEGIN;

CREATE SCHEMA IF NOT EXISTS "worthjob";

-- Running downgrade 0001 -> 

DROP INDEX worthjob.uq_risk_reports_investigation_id;

DROP TABLE worthjob.risk_reports;

DROP INDEX worthjob.uq_fit_assessments_investigation_id;

DROP TABLE worthjob.fit_assessments;

DROP INDEX worthjob.ix_evidence_investigation_id;

DROP TABLE worthjob.evidence;

DROP INDEX worthjob.ix_candidate_profiles_user_id;

DROP TABLE worthjob.candidate_profiles;

DROP INDEX worthjob.uq_alignment_assessments_investigation_id;

DROP TABLE worthjob.alignment_assessments;

DROP INDEX worthjob.uq_user_profiles_user_id;

DROP TABLE worthjob.user_profiles;

DROP INDEX worthjob.uq_user_preferences_user_id;

DROP TABLE worthjob.user_preferences;

DROP INDEX worthjob.ix_investigations_user_id_created_at;

DROP INDEX worthjob.ix_investigations_status;

DROP INDEX worthjob.ix_investigations_job_id;

DROP TABLE worthjob.investigations;

DROP INDEX worthjob.ix_cv_documents_user_id;

DROP TABLE worthjob.cv_documents;

DROP INDEX worthjob.ix_analytics_events_user_id;

DROP INDEX worthjob.ix_analytics_events_event_name_occurred_at;

DROP TABLE worthjob.analytics_events;

DROP INDEX worthjob.uq_users_email;

DROP TABLE worthjob.users;

DROP INDEX worthjob.uq_jobs_normalized_url;

DROP TABLE worthjob.jobs;

DELETE FROM worthjob.alembic_version WHERE worthjob.alembic_version.version_num = '0001';

COMMIT;
