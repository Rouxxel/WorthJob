# WorthJob — Analytics

**Version:** 1 (Phase 9). Source: `backend/src/services/analytics_service.py`, `history_service.py`.

## 1. Event dictionary

| Event | Emitted by | When | Properties (non-personal only) |
|---|---|---|---|
| `account_created` | Server | Registration | – |
| `cv_uploaded` | Server | CV accepted | `pages`, `replaced` |
| `preferences_completed` | Server | First time every core questionnaire section is answered | – |
| `job_scan_started` | Server | `POST /jobs/analyze` | `domain` (job board), `has_manual_description` |
| `job_scan_completed` | Server | Investigation completed | `pipeline`, `source` |
| `feedback_submitted` | Server | Report feedback saved | `useful`, `changed_decision`, `inaccurate_finding`, `updated` |
| `extension_installed` | Client (`background.js` on install) | First install | `version`; uses the random `anonymous_install_id` |
| `report_viewed` | Client (`report.html`) | Report opened | – |
| `report_shared` | Client | Share or copy summary (P1) | – |

Client events go through `POST /analytics/events`, which works without signing in. Only `extension_installed`, `report_viewed` and `report_shared` are accepted, and unknown fields are rejected. The endpoint is rate limited to 30 per minute.

## 2. Privacy guarantees

- Event names come from an allowlist, and properties are limited to 20 short scalar values.
- Keys that look personal (`email`, `name`, `phone`, `address`, `user`, `username`, `cv`, `text`, `url`) are dropped.
- String values pass through contact-detail redaction (emails, phone numbers, links and addresses become placeholders). This is integration-tested.
- The anonymous install id is a random UUID generated in the extension. It isn't linked to the account unless the user is signed in when an event is sent.
- Deleting the account deletes the user's events (cascade).

## 3. Test accounts

`users.is_test_account` is set at registration for email domains in `TEST_ACCOUNT_DOMAINS`. Events from test accounts get `is_test = true`, and admin metrics exclude both test users and test events unless `include_test=true` is passed.

## 4. Metrics (`GET /analytics/admin`, admins only)

| Metric | Formula |
|---|---|
| `registered_users` | Non-deleted, non-test users |
| `active_users` | Distinct users with any event in the last `window_days` (default 30) |
| `scans_started` / `scans_completed` | Investigations by those users / with status `completed` |
| `completion_rate` | `scans_completed / scans_started` |
| `cv_uploads_users` | Users with at least one CV |
| `onboarding_completion_rate` | Users with preferences `completed_at` / `registered_users` |
| `returning_users` | Users with scans on 2 or more distinct days |
| `shared_reports`, `reports_viewed`, `extension_installs` | Counts of the client events (non-test) |
| `feedback_count`, `usefulness_rate` | Feedback rows; share with `useful = true` |

Verified on seeded data by `test_admin_metrics_seeded_and_test_accounts_excluded`.
