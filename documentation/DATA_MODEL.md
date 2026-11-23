# WorthJob — Data model

**Version:** 1.6 (Phase 9). Updated in Phases 6, 9 and 12 (plan §5.1).

Database: the WorthJob **Supabase** PostgreSQL project (ADR-015). All tables live in the **`worthjob` schema** (never `public`) and have **Row Level Security enabled with no policies**, so the Supabase Data API (`anon`/`authenticated` roles) can't read them. Only the backend connects, as the database owner.

Source of truth: ORM models in `backend/src/resources/db/orm/` and Alembic revisions in the root [`migrations/`](../migrations/README.md) folder (ADR-014).

## 1. Entity-relationship diagram

```mermaid
erDiagram
  users ||--|| user_profiles : has
  users ||--o{ cv_documents : uploads
  users ||--o{ candidate_profiles : has
  cv_documents |o--o{ candidate_profiles : "extracted from"
  users ||--|| user_preferences : has
  users ||--o{ investigations : runs
  jobs ||--o{ investigations : "investigated by"
  investigations ||--o| risk_reports : "Trust Engine"
  investigations ||--o| fit_assessments : "Fit Engine"
  investigations ||--o| alignment_assessments : "Alignment Engine"
  investigations ||--o{ evidence : cites
  users |o--o{ analytics_events : emits
```

## 2. Conventions

| Rule | Detail |
|---|---|
| Primary keys | `id UUID`, default `gen_random_uuid()` (database-generated) |
| Timestamps | `created_at`, `updated_at` as `timestamptz`, default `now()` (`updated_at` refreshed by the ORM) |
| Ownership | User-owned tables have `user_id → users.id ON DELETE CASCADE`; every repository query filters by it (`UserScopedRepository`) |
| Enumerations | Stored as `varchar` with named `CHECK` constraints (for example `ck_investigations_status`) |
| Flexible data | `JSONB` with `'{}'` / `'[]'` defaults |
| Scores | `smallint` 0–100 (CHECK); `overall_score numeric(5,2)` |
| Constraint names | Fixed naming convention (`pk_`, `fk_`, `uq_`, `ix_`, `ck_` + table/column), stable across environments |
| Soft delete | `users.deleted_at`, `investigations.deleted_at`; soft-deleted users can't sign in or use tokens |

## 3. Tables

### 3.1 Accounts and career context

| Table | Columns (besides id/timestamps) | Notes |
|---|---|---|
| `users` | `email` (unique, stored lower-case), `password_hash` (Argon2id), `is_admin`, `is_test_account`, `failed_login_count`, `locked_until`, `last_login_at`, `deleted_at` | `is_admin` from `ADMIN_EMAILS`; `is_test_account` from `TEST_ACCOUNT_DOMAINS` (excluded from metrics) |
| `user_profiles` | `user_id` (unique), `display_name`, `career_goals`, `current_priorities` JSONB, `profile_updated_at` | Created empty on registration |
| `cv_documents` | `user_id`, `storage_key`, `original_filename`, `size_bytes`, `sha256`, `uploaded_at`, `status` (`uploaded`/`parsed`/`failed`), `is_active`, `parse_error` (user-facing reason) | The file lives in the private Supabase bucket, never in the database (Phase 6) |
| `candidate_profiles` | `user_id`, `cv_document_id` (`SET NULL` on CV deletion), `data` JSONB, `user_reviewed_at`, `version` | Extracted, user-reviewed profile (Phase 6) |
| `user_preferences` | `user_id` (unique), `data` JSONB, `completed_at`, `version` | Questionnaire answers (Phase 6); `completed_at` drives `onboarding.preferences_completed` |

**`api_keys`** (migration 0011, MCP plan phase M1): `user_id` (cascade delete), `name`, `prefix` (first 12 characters, shown in the UI), `key_hash` (32-byte HMAC-SHA256 with `API_KEY_PEPPER`; the secret itself is never stored), `scopes text[]`, `last_used_at`, `expires_at`, `revoked_at`. Unique index on `key_hash`; RLS enabled. `users.plan` also accepts `mcp`.

### 3.2 Jobs and investigations

| Table | Columns | Notes |
|---|---|---|
| `jobs` | `normalized_url` (unique), `source_url`, `domain`, `title`, `company`, `location`, `employment_type`, `work_mode`, `salary` JSONB, `description_text`, `structured` JSONB, `retrieval_method` (`fetch`/`manual`/`apify`), `content_hash`, `retrieved_at` | Shared by all users who investigate the same URL (PRD §15.4). Filled from fetched pages only (never from pasted text); `structured.extracted` caches the extraction and is reused for 24 h (`job_refresh_hours`) |
| `investigations` | `user_id`, `job_id` (`RESTRICT`), `status`, `stage`, `progress_pct` (0–100), `error_code`, `error_message_public`, `candidate_profile_snapshot` JSONB, `preferences_snapshot` JSONB, `recommendation_label`, `overall_score`, `confidence`, `weights_used`, `engine_versions`, `prompt_versions`, `manual_job_description` (pasted text, per investigation only), `extracted_job` JSONB (job details used for this investigation: `source` fetched/manual, title, company, location, employment type, work mode, salary, `date_posted`, `valid_through`, description text, warnings), `analysis` JSONB (`normalized_job`, `evidence_analysis` with validated findings, `research` coverage, `degradations`), `started_at`, `completed_at`, `deleted_at` | Status values from plan §4.2. **Snapshots are written once and never updated**, so editing preferences or replacing a CV doesn't change historical reports (PRD §5.3). |
| `risk_reports` | `investigation_id` (unique), `scam_risk`, `ghost_job_risk`, `transparency`, `trust_score`, `confidence`, `critical_flags`, `findings`, `verification_steps` | Trust Engine (Phase 5). Risk scores: higher = more risk |
| `fit_assessments` | `investigation_id` (unique), `status` (`available`/`limited`/`unavailable`), `fit_score`, `confidence`, `matching_skills`, `missing_or_unverified`, `relevant_experience`, `experience_gaps`, `explanation`, `requirements` (per-requirement state) | Candidate Fit (Phase 7) |
| `alignment_assessments` | `investigation_id` (unique), `status` (`available`/`limited`/`unavailable`), `alignment_score`, `confidence`, `matches`, `conflicts`, `unknowns`, `dealbreakers`, `explanation`, `dimensions` (per-dimension result) | Personal Alignment (Phase 7) |
| `evidence` | `investigation_id`, `source_type` (`job_page`/`official_site`/`careers_page`/`search_result`/`community`), `url`, `title`, `publisher`, `published_at`, `retrieved_at`, `summary`, `reliability` (`official`/`independent`/`anecdotal`), `position` | Links plus concise summaries only, no bulk copies of content |

Allowed values (CHECK constraints): `investigations.status` is one of `queued`, `fetching`, `extracting`, `researching`, `analyzing`, `scoring`, `completed`, `needs_manual_input`, `failed`. `recommendation_label` is one of `strong_opportunity`, `worth_considering`, `proceed_with_caution`, `low_priority`, `do_not_apply`. `confidence` is one of `low`, `medium`, `high`.

### 3.3 Analytics

| Table | Columns | Notes |
|---|---|---|
| `analytics_events` | `user_id` (nullable, cascade), `anonymous_install_id`, `event_name`, `properties` JSONB, `is_test`, `occurred_at` | Event names are allowlisted (`analytics_service.EVENT_NAMES`); properties are small, non-personal scalars |

| `investigation_feedback` | `investigation_id` (cascade), `user_id` (cascade), `useful`, `changed_decision`, `inaccurate_finding`, `finding_id`, `comment` (≤ 500); unique per investigation and user | PRD §18 feedback (Phase 9) |

Deferred tables: `community_sources` / `community_evidence` (Phase 12).

**Investigation source and mode** (migration 0011): `investigations.source` is `extension` (default) or `api`; `investigations.api_key_id` (nullable, `SET NULL` when the key is deleted) records which key created an API investigation; `investigations.analysis_mode` is `full` (default) or `evidence` (no WorthJob LLM calls, ADR-0019). Index `(user_id, source, created_at)` serves both quotas: extension analyses count `source = 'extension'`, MCP units count `source = 'api'`.

## 4. JSONB shapes

### 4.1 Candidate profile (`candidate_profiles.data`, Phase 6)

Schema `src/models/llm/candidate_schemas.py → CandidateProfile` (every model `extra="forbid"`):

```json
{
  "headline": null, "seniority": "mid", "years_of_experience": 5, "career_direction": "…",
  "experience": [{ "title": "Data Engineer", "organization": "Acme", "start": "2019", "end": "2024", "summary": "…", "skills": ["Python"] }],
  "skills": [{ "name": "Python", "source": "cv", "level": null }, { "name": "Terraform", "source": "user", "level": null }],
  "explicitly_lacking_skills": ["Kubernetes"],
  "education": [{ "institution": "…", "degree": "BSc", "field": "Computer Science", "end_year": "2018" }],
  "certifications": [], "languages": [{ "language": "German", "proficiency": "professional" }], "projects": []
}
```

- **Skill states** (PRD §6.2): listed in `skills` = confirmed; in `explicitly_lacking_skills` = the user doesn't have it; anything else = not mentioned. A skill can't be in both lists.
- **No protected characteristics:** keys such as `age`, `date_of_birth`, `gender`, `nationality`, `ethnicity`, `religion`, `marital_status`, `disability`, `health` and `photo` are rejected at any depth.
- **Versioning:** `version` is bumped by every user save (`PUT /profile`, which also sets `user_reviewed_at`) and every re-parse after a CV replacement (which resets `user_reviewed_at`; user-added and "don't have" skills are kept). One row per user.

### 4.2 Preferences (`user_preferences.data`, Phase 6)

Field ids and option ids come from `src/core_specs/data/questionnaire_catalogue.json` (served by `GET /profile/questionnaire`). Every field is optional; an empty list or `null` means "skipped". Illustrative example (not defaults):

```json
{
  "desired_titles": ["Data Engineer"], "industries": [], "employment_types": ["full_time"],
  "work_modes": ["hybrid", "remote"], "locations": ["Berlin"], "relocation": "maybe",
  "company_sizes": ["medium"], "company_stages": ["growth"], "culture": ["collaborative"],
  "management_style": ["autonomous"], "team_structure": ["cross_functional"], "hierarchy": "flat",
  "salary": { "minimum": 55000, "preferred": 65000, "currency": "EUR", "period": "annual_gross" },
  "salary_flexibility": "somewhat_flexible", "working_hours": ["flexible_hours"], "overtime": "occasional",
  "benefits": ["learning_budget"], "methodologies": ["scrum"],
  "values": ["work_life_balance", "career_development"], "dealbreakers": ["unpaid_overtime"]
}
```

- `values` is ordered by priority (≤ 5). `methodologies` can't combine `no_preference` with other options.
- `completed_at` is set the first time every core section (career, conditions, values) has an answer.
- `version` increments on every save. Preferences are **never changed automatically** (PRD §7.4).

### 4.3 Snapshots

At `POST /jobs/analyze`, the investigation copies `{version, data}` of the candidate profile and `{version, data, career_goals}` of the preferences into `candidate_profile_snapshot` / `preferences_snapshot`. Later edits, CV replacement or CV deletion never change existing snapshots (integration-tested); they're deleted with the report (Phase 9).

### 4.4 Other shapes

Shapes are validated by Pydantic before storage and specified in the phase that writes them:

- `user_preferences.data`: PRD §15.4 example (illustrative, not defaults). Specified in Phase 6.
- `candidate_profiles.data`: experience, skills (with `source: cv|user`), `explicitly_lacking_skills`, education, certifications, languages, projects, seniority, career direction. No protected characteristics. Phase 6.
- Engine finding objects (`findings`, `matches`, …): plan §4.3 contract (`type`, `direction`, `severity`, `confidence`, `evidence_ids`). Phases 4–7.

## 5. Migration history

| Revision | SQL files | Purpose |
|---|---|---|
| `0001` initial_schema | `migrations/0001_initial_schema.up.sql` / `.down.sql` | All 12 MVP tables, the constraints and indexes above, and RLS on every table including `alembic_version` |
| `0002` investigation_manual_job_description | `migrations/0002_investigation_manual_job_description.up.sql` / `.down.sql` | `investigations.manual_job_description` (Phase 2) |
| `0003` investigation_extracted_job | `migrations/0003_investigation_extracted_job.up.sql` / `.down.sql` | `investigations.extracted_job` (Phase 3) |
| `0004` investigation_analysis | `migrations/0004_investigation_analysis.up.sql` / `.down.sql` | `investigations.analysis` (Phase 4) |
| `0005` cv_parse_error | `migrations/0005_cv_parse_error.up.sql` / `.down.sql` | `cv_documents.parse_error` (Phase 6) |
| `0008` retrieval_method_extract | `migrations/0008_retrieval_method_extract.up.sql` / `.down.sql` | `jobs.retrieval_method` allows `extract` (Tavily Extract fallback, Phase 10) |
| `0007` investigation_feedback | `migrations/0007_investigation_feedback.up.sql` / `.down.sql` | `investigation_feedback` table with RLS (Phase 9) |
| `0006` fit_alignment_details | `migrations/0006_fit_alignment_details.up.sql` / `.down.sql` | `fit_assessments.requirements`, `alignment_assessments.status` (+ `ck_alignment_assessments_status`), `alignment_assessments.dimensions` (Phase 7) |

Seeds: `migrations/seeds/0001_dev_test_accounts.sql` adds two synthetic test accounts (`seed.admin@test.local`, `seed.user@test.local`) whose password hash is a disabled placeholder, so they can't sign in.

## 6. Retention and deletion

| Data | Rule (implemented in Phase 9) |
|---|---|
| Account deletion | Cascades to the profile, CVs (rows and storage objects), preferences, investigations, assessments, evidence and events |
| Report deletion | Soft delete, then a hard purge of the investigation, its assessments, evidence and snapshots |
| Failed investigations | Purged after 30 days |
| Logs | Rotated after 14 days; never contain CV text, emails, tokens or passwords |
