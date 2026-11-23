# WorthJob — API reference

**Version:** 9 (Phase 9). Updated with every endpoint change (plan §5.4).

- Base URL (local): `http://127.0.0.1:8000`
- Interactive docs: `/docs` (Swagger UI), `/redoc`, `/openapi.json`, generated from the code and always current
- Content type: `application/json`
- Authentication: `Authorization: Bearer <access_token>` (from register or login)

## 1. Conventions

### Error shape

Every error response:

```json
{ "error_code": "AUTH_INVALID_CREDENTIALS", "message": "Invalid email or password. ..." }
```

Validation errors (422) add `details: [{ "field": "body.email", "issue": "..." }]`. Submitted values are never echoed back. `message` is safe to show to users. Clients should branch on `error_code`.

### Rate limits

Limits are configured per endpoint in `config_file.json` and keyed per IP, or **per user** for authenticated endpoints (`user_or_ip_key`). Exceeding a limit returns 429 `RATE_LIMITED`. Limits are in-memory per API process.

## 2. Endpoints

### `GET /` — liveness

200 `{ "status": "ok", "message": "...", "redis": "disabled" }`. Limit: 25/minute per IP.

### `GET /health` — health check

200 `{ "status": "ok" | "degraded", "db": "ok" | "unavailable" | "not_configured", "redis": "disabled" | "connected" | "unavailable", "version": "0.10.0" }`. Always returns 200; `status` is `degraded` when the database isn't reachable. Limit: 60/minute per IP.

### `POST /auth/register` — create an account

Body:

```json
{ "email": "person@company.co.uk", "password": "Str0ng!Passw0rd", "display_name": "Ada" }
```

| Field | Rules |
|---|---|
| `email` | Standards-based validation (corporate, university and country domains accepted); stored lower-case |
| `password` | 8–128 characters with lower-case, upper-case, a digit and a symbol |
| `display_name` | Optional, up to 120 characters |

201 → [Token response](#token-response). Creates the user and an empty profile, and records `account_created`.

| Status | `error_code` |
|---|---|
| 400 | `AUTH_INVALID_EMAIL`, `AUTH_WEAK_PASSWORD` (message explains the rule) |
| 409 | `AUTH_EMAIL_TAKEN` (case-insensitive) |
| 422 | `VALIDATION_ERROR` (missing or over-long fields) |
| 429 | `RATE_LIMITED` (5/minute per IP) |
| 503 | `DB_UNAVAILABLE` |

### `POST /auth/login` — sign in

Body: `{ "email": "...", "password": "..." }`. The email is matched case-insensitively.

200 → [Token response](#token-response).

| Status | `error_code` |
|---|---|
| 401 | `AUTH_INVALID_CREDENTIALS`. **Identical** for an unknown email, a wrong password, a temporarily locked account and a deleted account. |
| 422 | `VALIDATION_ERROR` |
| 429 | `RATE_LIMITED` (10/minute per IP) |
| 503 | `DB_UNAVAILABLE` |

After **5** consecutive failures, the account is locked for **15 minutes** (`config_file.json` → `auth`). During the lockout, even the correct password returns 401. A successful login resets the counter.

### `GET /users/me` — current user

Requires a Bearer token. 200 → [User](#user). Limit: 60/minute **per user**.

| Status | `error_code` |
|---|---|
| 401 | `AUTH_REQUIRED` (no token), `AUTH_INVALID_TOKEN` (bad signature, issuer or type, or the account was deleted), `AUTH_TOKEN_EXPIRED` |
| 429 | `RATE_LIMITED` |

### `POST /jobs/analyze` — start an investigation

Requires a Bearer token. Body:

```json
{ "url": "https://jobs.example.com/role/42", "job_description": "optional pasted text (≤ 30,000 chars)" }
```

202 `{ "investigation_id": "<uuid>", "status": "queued" }`. The investigation runs in the background; poll its status.

- The URL must be http(s) with a host and no `user:pass@`. Tracking parameters (`utm_*`, `gclid`, `fbclid`, …) and fragments are dropped to build the shared job key.
- Obvious internal targets (localhost, `*.local`, private or metadata IPs, ports other than 80/443) are rejected immediately with `URL_BLOCKED`. Every redirect and DNS answer is checked again at fetch time (see `SECURITY_PRIVACY.md` §2b).
- The user's current candidate profile and preferences are **copied into the investigation** (snapshots), so later edits don't change this report.
- `job_description` is stored on this investigation only.

| Status | `error_code` |
|---|---|
| 400 | `URL_INVALID`, `URL_BLOCKED` |
| 401 | `AUTH_REQUIRED` / `AUTH_INVALID_TOKEN` / `AUTH_TOKEN_EXPIRED` |
| 422 | `VALIDATION_ERROR` |
| 429 | `RATE_LIMITED` (5/minute per user) or `ANALYZE_QUOTA_EXCEEDED` (daily per-user quota, default 20) |

### `GET /jobs/{investigation_id}/status` — poll progress

Requires a Bearer token. 200:

```json
{
  "investigation_id": "…", "status": "analyzing", "stage": "analyzing",
  "stage_label": "Evaluating trust, fit and alignment", "progress_pct": 70,
  "report_id": null, "error_code": null, "error_message_public": null,
  "created_at": "…", "updated_at": "…"
}
```

`status` is one of `queued` → `fetching` → `extracting` → `researching` → `analyzing` → `scoring` → `completed`, or `failed` / `needs_manual_input` (plan §4.2). `report_id` is set when `completed`. Polling guidance: every 2 s, backing off to 5 s, and stop at `completed`, `failed` or `needs_manual_input`. Limit: 120/minute per user.

| `error_code` on `failed` | Meaning |
|---|---|
| `TIMEOUT` | The investigation exceeded `INVESTIGATION_TIMEOUT_SECONDS` |
| `PIPELINE_ERROR` | Unexpected processing error (details only in server logs) |
| `INTERRUPTED` | The server restarted during the analysis |
| `URL_BLOCKED` | The address (or a redirect or DNS answer) points to a private, local or otherwise forbidden network |

| `error_code` on `needs_manual_input` | Meaning |
|---|---|
| `RETRIEVAL_BLOCKED` | Sign-in wall, 401/403/429 or bot protection |
| `RETRIEVAL_NOT_FOUND` | 404/410: the advertisement may have been removed |
| `RETRIEVAL_FAILED` | Unreachable, timed out, too large or not a web page |
| `TOO_LITTLE_TEXT` | The page (or pasted text) didn't contain enough job content |

Errors: 401 (auth), 404 `INVESTIGATION_NOT_FOUND` (also for other users' ids), 422 (id isn't a UUID), 429.

### `POST /jobs/{investigation_id}/manual-input` — paste the description

For an investigation in `needs_manual_input`. Body: `{ "job_description": "…" }` (1–30,000 characters). It's stored on **this investigation only** and the analysis resumes from extraction. 202 `{ "investigation_id": "…", "status": "queued" }`; then poll the status again.

Errors: 404 `INVESTIGATION_NOT_FOUND`, 409 `MANUAL_INPUT_NOT_EXPECTED` (not waiting for input), 422 (empty or too long), 401, 429 (10/minute per user).

### `GET /reports/{investigation_id}` — report

Requires a Bearer token. 200 → [Report](#report). Errors: 404 `INVESTIGATION_NOT_FOUND`, 409 `REPORT_NOT_READY`, 401, 429 (60/minute per user).

### Career profile (Phase 6)

All endpoints below require a Bearer token and only ever act on the signed-in user.

| Endpoint | Body / response | Errors |
|---|---|---|
| `GET /profile` | → `{display_name, career_goals, candidate_profile, candidate_profile_version, candidate_profile_reviewed_at, preferences, preferences_version, cv, completeness: {has_cv, profile_reviewed, preferences_completed, percent}}` | 401, 429 (60/minute) |
| `PUT /profile` | `{display_name?, career_goals?, candidate_profile?}`, where `candidate_profile` is the full reviewed profile ([DATA_MODEL §4.1](DATA_MODEL.md)); bumps the version and sets `reviewed_at`. → profile | 422 `VALIDATION_ERROR` (unknown fields, **protected characteristics**), 429 (20/minute) |
| `GET /profile/questionnaire` | → catalogue `{version, sections: [{id, title, core, fields: [{id, label, type: multi/single/ranked/text_list/salary, options?, max_items?, exclusive?, currencies?, periods?, defaults?}]}]}` | 401 |
| `PUT /profile/preferences` | Preferences ([DATA_MODEL §4.2](DATA_MODEL.md)); replaces the saved answers. → profile | 422 (unknown option ids, too many entries, bad salary), 429 (20/minute) |
| `POST /profile/cv` | multipart `file` (PDF ≤ `CV_MAX_SIZE_MB`, ≤ `CV_MAX_PAGES` pages) → **202** `{id, original_filename, size_bytes, uploaded_at, status: "uploaded", parse_error: null}`; parsing runs in the background | 400 `CV_INVALID_TYPE` / `CV_TOO_LARGE` / `CV_EMPTY` / `CV_ENCRYPTED` / `CV_TOO_MANY_PAGES` / `CV_UNREADABLE`, 503 `STORAGE_UNAVAILABLE`, 429 (5/minute) |
| `GET /profile/cv` | → CV status (`uploaded` = analysing, `parsed`, `failed` + `parse_error`). Poll every 1.5–4 s after upload | 404 `CV_NOT_FOUND` |
| `DELETE /profile/cv` | → **204**; deletes all CV files and rows and the candidate profile | 404 `CV_NOT_FOUND`, 503 `STORAGE_UNAVAILABLE` |

## 3. Schemas

### Token response

```json
{
  "access_token": "<JWT>",
  "token_type": "bearer",
  "expires_in": 86400,
  "user": { "...": "User" }
}
```

The token is an HS256 JWT with claims `sub` (user id), `iat`, `exp`, `jti`, `iss` = `worthjob-api` and `typ` = `access`. Its lifetime is `JWT_ACCESS_TOKEN_TTL_MINUTES` (default 1440 minutes = 24 h). Refresh tokens are P1.

### User

```json
{
  "id": "36dc7352-c9be-4ea2-97fc-de222bb4561f",
  "email": "person@company.co.uk",
  "is_admin": false,
  "created_at": "2026-11-22T01:02:02.250511Z",
  "display_name": "Ada",
  "onboarding": { "has_cv": false, "preferences_completed": false }
}
```

### Report

Contract for PRD §11, stable from Phase 2. **From Phase 5:** `trust.availability = "available"` with real scores, findings, `critical_flags` (statements) and `verification_steps`; `recommendation.availability = "limited"` with a Trust-only `label`, `overall_score` (= trust score), `key_positives` / `key_concerns` and `confidence`; `is_placeholder = false`. Scoring rules: [SCORING_METHODOLOGY.md](SCORING_METHODOLOGY.md). **From Phase 7:** `fit.availability` is `available`, `limited` or `unavailable` (no profile), with `requirements: [{requirement, importance, state, evidence, note}]`, `matching_skills`, `missing_or_unverified`, `experience_gaps`, `relevant_experience`, `confidence` and `explanation` (always including the hiring-prediction disclaimer). `alignment.availability` is `available`, `limited` or `unavailable` (no preferences), with `dimensions: [{dimension, label, status: match|conflict|unknown, detail, evidence_ids, weight}]`, `matches` / `conflicts` / `unknowns` (readable strings), `dealbreakers: [{id, label, status: triggered|possible|clear|unknown, detail, evidence_ids}]`, `confidence` and `explanation`. Each engine section has `availability`: `available` | `limited` | `unavailable` | `not_implemented`.

```json
{
  "investigation_id": "…", "status": "completed", "is_placeholder": true,
  "created_at": "…", "completed_at": "…",
  "job": { "title": null, "company": null, "location": null, "employment_type": null, "work_mode": null,
           "salary": null, "original_url": "https://…", "domain": "jobs.example.com",
           "retrieval_method": "fetch", "investigation_date": "…" },
  "recommendation": { "availability": "not_implemented", "label": null, "overall_score": null,
                      "explanation": "…", "key_positives": [], "key_concerns": [], "confidence": null },
  "trust": { "availability": "not_implemented", "trust_score": null, "scam_risk": null, "ghost_job_risk": null,
             "transparency": null, "confidence": null, "critical_flags": [], "findings": [], "verification_steps": [] },
  "fit": { "availability": "not_implemented", "fit_score": null, "matching_skills": [], "missing_or_unverified": [], "...": "…" },
  "alignment": { "availability": "not_implemented", "alignment_score": null, "matches": [], "conflicts": [], "unknowns": [], "dealbreakers": [], "...": "…" },
  "community": null, "next_steps": [], "evidence": [],
  "evidence": [ { "id": "ev_0", "source_type": "job_page", "url": "https://…", "title": "…", "summary": "…", "reliability": "independent" } ],
  "disclosures": ["Placeholder report: …"],
  "engine_versions": { "pipeline": "stub-0.3", "extraction": "deterministic-0.1", "llm": "gemini:<model>", "research": "tavily" }
}
```

`label` is one of `strong_opportunity`, `worth_considering`, `proceed_with_caution`, `low_priority`, `do_not_apply`. `findings` follow the plan §4.3 contract (`type`: `verified_fact` | `ai_interpretation` | `community_opinion` | `unknown`).

### Plans (Phase 10)

`GET /users/me` includes `plan: {id, label, daily_limit, used_today, remaining_today, resets_at, features, upgrade_available, upgrade_label, upgrade_price_eur_month, upgrade_daily_limit}`. Tiers: **Free** (5 per UTC day, `features: ["trust"]`; Fit and Alignment come back with `availability: "locked"`), **Plus** (€1.99/month, 25 per day, all engines) and **Pro** (€3.99/month, unlimited, all engines). The list below predates Pro:
- **Free:** `daily_limit` 5 per UTC day.
- **Plus:** `daily_limit: null`, unlimited.

`POST /jobs/analyze` returns `429 ANALYZE_QUOTA_EXCEEDED` once today's analyses are used up; deleted reports still count. There's no payment endpoint yet. `users.plan` is set by an admin: `UPDATE worthjob.users SET plan = 'plus' WHERE email = '…';`.

### Public result contract: `EvidenceReportV1` (MCP plan, phase M2)

The public API (M3) and MCP tools (M4) return `EvidenceReportV1`, defined in `src/models/public_models.py` with its JSON Schema snapshot in `backend/tests/contract/investigation_v1.schema.json`. Its fields:
- `schema_version` (`"1"`), `investigation_id`, `status` (`queued`, `running`, `completed`, `needs_input`, `failed`), `mode`, `created_at`, `completed_at`.
- `job` (title, company, location, work mode, employment type, salary, dates, official domain, source URL).
- `trust`:
  - `basis` (`deterministic` in evidence mode) and `confidence`;
  - `trust_score` and `transparency` as `{score, band: limited|moderate|good}`;
  - `scam_risk` and `ghost_job_risk` as `{score, band: low|moderate|high}`;
  - `critical_flags` and `findings`, each citing evidence ids.
- `evidence` (`ev_0` is the advert; snippets of 300 characters or fewer), `unknowns`, `verification_steps`, `degradations`, `error` (`{code, message}`), `untrusted_content_notice`.

Within version 1, fields are only ever added.

### API keys and MCP usage (MCP plan, phase M1)

Owner endpoints, authenticated with the user's JWT (`Authorization: Bearer <access_token>`). The API keys they create are for the public API and the MCP server (phases M3–M4), not for these endpoints.

| Method and path | Purpose | Notes |
|---|---|---|
| `POST /api-keys` | Create a key: body `{name, scopes?}` | `201` with `{id, name, prefix, scopes, created_at, last_used_at, expires_at, revoked_at, active, secret}`. **`secret` is returned only here.** Requires a plan with MCP access (`403 MCP_PLAN_REQUIRED`); up to `plans.mcp.mcp.max_api_keys` active keys (`409 API_KEY_LIMIT`); `503 API_KEYS_UNAVAILABLE` when `API_KEY_PEPPER` isn't set |
| `GET /api-keys` | List keys, newest first | Never includes secrets or hashes. Revoked keys are listed with `active: false`. Works without MCP access, so keys can always be revoked |
| `DELETE /api-keys/{key_id}` | Revoke a key | `204`; revoking twice is harmless; another user's or a missing key is `404 API_KEY_NOT_FOUND` |
| `GET /api-keys/usage` | MCP usage | `{mcp_access, units_today, units_month, running, daily_units, monthly_units, max_concurrent, max_api_keys, resets_daily_at, resets_monthly_at}`. One unit per API/MCP investigation (`source = 'api'`), counted separately from extension analyses |

Scopes: `investigations:read`, `investigations:write` (default: both). Keys look like `wj_live_` followed by 43 URL-safe characters.

`GET /users/me → plan` also returns `mcp_access` (true only for the MCP plan; admins get it as the highest tier) and `mcp_limits` (`daily_units`, `monthly_units`, `max_concurrent`, `max_api_keys`). Pro's upgrade offer is now the **MCP** plan (€14.99/month: everything in Pro plus MCP access).

### "Analyze this page" (Phase 10)

`POST /jobs/analyze` accepts `{url, job_description, description_source}`:
- `description_source` is `"paste"` (default) or `"page"`. Use `"page"` when the extension read the text from the user's open tab.
- With a description, WorthJob **never fetches the URL**; it only records where the ad came from.
- `"page"` is refused for `retrieval.manual_only_domains` (`400 PAGE_CAPTURE_NOT_ALLOWED`).
- The report discloses "read from the page open in your browser".

### History, feedback, analytics and account deletion (Phase 9)

| Endpoint | Auth | Body / response | Errors |
|---|---|---|---|
| `GET /reports?limit=20&offset=0` | user | → `{items: [{investigation_id, status, label, overall_score, confidence, trust_score, fit_score, alignment_score, title, company, domain, created_at, completed_at}], total, limit, offset}`, newest first | 401 |
| `DELETE /reports/{id}` | user | → 204; hidden immediately, purged within 7 days | 404 `INVESTIGATION_NOT_FOUND` |
| `POST /reports/{id}/feedback` | user | `{useful, changed_decision?, inaccurate_finding?, finding_id?, comment? (≤ 500)}` → 201 `{investigation_id, saved, updated}` (replaces earlier feedback) | 404, 409 `REPORT_NOT_READY`, 422 |
| `POST /analytics/events` | optional | `{event_name: extension_installed / report_viewed / report_shared, anonymous_install_id?: uuid, properties?}` → 202 `{recorded}` | 422 (unknown name or fields), 429 (30/minute) |
| `GET /analytics/admin?include_test=false&window_days=30` | admin | → metrics ([ANALYTICS.md](ANALYTICS.md)) | 401, 403 `FORBIDDEN` |
| `DELETE /users/me` | user | `{"confirm": "DELETE"}` → 204; deletes the account, CV files and all data | 422 (missing confirmation), 503 `STORAGE_UNAVAILABLE` |

### Final report example (Phase 8)

```json
{
  "investigation_id": "3460fadd-…", "status": "completed", "is_placeholder": false,
  "created_at": "2026-11-22T06:00:00Z", "completed_at": "2026-11-22T06:00:09Z",
  "job": { "title": "Data Engineer", "company": "Acme Analytics", "location": "Berlin, DE", "employment_type": "full_time",
           "work_mode": "hybrid", "salary": { "minimum": 60000, "maximum": 70000, "currency": "EUR", "period": "annual" },
           "original_url": "https://jobs.example.com/de/1", "domain": "jobs.example.com", "retrieval_method": "fetch",
           "investigation_date": "2026-11-22T06:00:00Z" },
  "recommendation": { "availability": "available", "label": "worth_considering", "overall_score": 76.9, "confidence": "medium",
                      "explanation": "Worth Considering: overall 77/100 (Trust 91, Fit 70, Alignment 60).",
                      "key_positives": ["An official company website was found (acme.example)."],
                      "key_concerns": ["Required skill you said you don't have: Kubernetes"] },
  "trust": { "availability": "available", "trust_score": 91, "scam_risk": 5, "ghost_job_risk": 10, "transparency": 75,
             "confidence": "high", "critical_flags": [], "findings": [ { "id": "t_official_website_found", "type": "verified_fact", "…": "…" } ],
             "verification_steps": ["Confirm this vacancy on acme.example's careers page."] },
  "fit": { "availability": "available", "fit_score": 70, "confidence": "medium",
           "requirements": [ { "requirement": "Python", "importance": "must", "state": "confirmed_by_cv", "evidence": "skills: Python" } ],
           "matching_skills": ["Python"], "missing_or_unverified": ["Spark"], "experience_gaps": ["Kubernetes"],
           "explanation": "… A high fit score is not a prediction of hiring success." },
  "alignment": { "availability": "available", "alignment_score": 60, "confidence": "medium",
                 "dimensions": [ { "dimension": "salary", "label": "Salary", "status": "match", "detail": "…", "evidence_ids": ["ev_0"], "weight": 2.0 } ],
                 "dealbreakers": [ { "id": "no_salary_transparency", "label": "No salary transparency", "status": "clear", "detail": "A salary is stated.", "evidence_ids": [] } ] },
  "community": null,
  "next_steps": ["Confirm this vacancy on acme.example's careers page.", "If you have Spark, add it to your profile; it's currently unverified."],
  "explainability": { "attractive": [ { "text": "You have: Python", "source": "fit", "type": "verified_fact", "evidence_ids": [] } ],
                      "unsuitable": [], "risks": [], "unknowns": [], "counts_by_type": { "verified_fact": 2, "ai_interpretation": 0, "community_opinion": 0, "unknown": 1 } },
  "evidence": [ { "id": "ev_0", "source_type": "job_page", "url": "https://jobs.example.com/de/1", "reliability": "independent", "…": "…" } ],
  "disclosures": ["The recommendation combines Trust (40%), Candidate Fit (35%) and Personal Alignment (25%); a critical trust warning always overrides the other scores."],
  "engine_versions": { "pipeline": "pipeline-1.0", "trust": "trust-1.0", "fit": "fit-1.0", "alignment": "alignment-1.0", "recommendation": "recommendation-1.0", "…": "…" }
}
```

`recommendation.availability` is `available` when all three engines contributed, otherwise `limited` (the explanation says what was left out). The contract (top-level and recommendation keys) is pinned by `test_report_contract`.

## 4. Error-code catalogue

| Code | HTTP | Meaning |
|---|---|---|
| `BAD_REQUEST` | 400 | Generic invalid request |
| `AUTH_INVALID_EMAIL` | 400 | Email address is not valid |
| `AUTH_WEAK_PASSWORD` | 400 | Password doesn't meet the rules |
| `URL_INVALID` | 400 | Job URL is not an acceptable http(s) address |
| `URL_BLOCKED` | 400 | Job URL points to a local/private network or a non-standard port |
| `AUTH_REQUIRED` | 401 | No Bearer token sent |
| `AUTH_INVALID_CREDENTIALS` | 401 | Sign-in failed (any reason) |
| `AUTH_INVALID_TOKEN` | 401 | Token invalid, or the account no longer exists |
| `AUTH_TOKEN_EXPIRED` | 401 | Token expired; sign in again |
| `FORBIDDEN` | 403 | Authenticated but not allowed (for example non-admin) |
| `NOT_FOUND` | 404 | Unknown route or resource (also used for other users' resources) |
| `INVESTIGATION_NOT_FOUND` | 404 | No such investigation for this user |
| `METHOD_NOT_ALLOWED` | 405 | Wrong HTTP method |
| `AUTH_EMAIL_TAKEN` | 409 | Email already registered |
| `REPORT_NOT_READY` | 409 | Investigation not completed yet |
| `MANUAL_INPUT_NOT_EXPECTED` | 409 | The investigation isn't waiting for a pasted description |
| `RETRIEVAL_MANUAL_ONLY` | – (status) | The site's terms don't allow automated access (`retrieval.manual_only_domains`, for example LinkedIn): paste the description |
| `PAGE_CAPTURE_NOT_ALLOWED` | 400 | `description_source: "page"` for a manual-only site (LinkedIn): paste the description instead |
| `CV_INVALID_TYPE` | 400 | Not a PDF (name, content type or magic bytes) |
| `CV_TOO_LARGE` / `CV_TOO_MANY_PAGES` | 400 | Over the size or page limit |
| `CV_EMPTY` / `CV_ENCRYPTED` / `CV_UNREADABLE` | 400 | Empty, password-protected or corrupt PDF |
| `CV_NOT_FOUND` | 404 | No CV uploaded |
| `STORAGE_UNAVAILABLE` | 503 | CV storage unreachable or not configured |
| `VALIDATION_ERROR` | 422 | Body or parameters failed validation |
| `RATE_LIMITED` | 429 | Too many requests |
| `ANALYZE_QUOTA_EXCEEDED` | 429 | Daily analysis quota reached |
| `INTERNAL_ERROR` | 500 | Unexpected error (details only in server logs) |
| `DB_UNAVAILABLE` | 503 | Database not configured or unreachable |
| `MCP_PLAN_REQUIRED` | 403 | API and MCP access needs the MCP plan |
| `API_KEY_LIMIT` | 409 | Too many active API keys |
| `API_KEY_NOT_FOUND` | 404 | The key doesn't exist (or belongs to someone else) |
| `API_KEYS_UNAVAILABLE` | 503 | `API_KEY_PEPPER` isn't configured |
| `API_KEY_INVALID` | 401 | Public API / MCP: the presented key is unknown, revoked or expired (phases M3–M4) |
| `MCP_QUOTA_EXCEEDED` | 429 | Daily or monthly MCP units used up (phases M3–M4) |
| `MCP_CONCURRENCY_LIMIT` | 429 | Too many API investigations running at once (phases M3–M4) |

## 5. Planned endpoints

From PRD §16, added in later phases:

| Phase | Endpoints |
|---|---|
