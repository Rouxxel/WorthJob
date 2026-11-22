-- =============================================================================
-- WorthJob seed 0001 — synthetic test accounts for local development
-- Apply after the schema (scripts/deploy_local --seed). Idempotent.
--
-- These accounts are flagged is_test_account (excluded from analytics metrics)
-- and CANNOT log in: their password hash is a disabled placeholder ('!'), so no
-- usable credential is ever committed. To get a working dev admin, register
-- normally with an email listed in ADMIN_EMAILS.
-- =============================================================================

INSERT INTO worthjob.users (id, email, password_hash, is_admin, is_test_account)
VALUES
    ('00000000-0000-4000-8000-000000000001', 'seed.admin@test.local', '!', true, true),
    ('00000000-0000-4000-8000-000000000002', 'seed.user@test.local', '!', false, true)
ON CONFLICT DO NOTHING;

INSERT INTO worthjob.user_profiles (user_id, display_name)
VALUES
    ('00000000-0000-4000-8000-000000000001', 'Seed Admin'),
    ('00000000-0000-4000-8000-000000000002', 'Seed User')
ON CONFLICT DO NOTHING;
