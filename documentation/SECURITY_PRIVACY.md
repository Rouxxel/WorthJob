# WorthJob — Security and privacy

**Version:** 5 (Phase 9). Updated in Phases 3 (SSRF), 4 (AI data flows), 6 (CVs), 9 (deletion) and 10 (final review). Baseline: plan §4.5 and PRD §17.

## 1. Data we hold (Phase 1)

| Data | Where | Protection |
|---|---|---|
| Email address | `worthjob.users.email` | Supabase (EU, `eu-west-1`), schema not exposed through the Data API, RLS on, backend-only access over SSL |
| Password | Only as an **Argon2id hash** | Never stored, logged or returned in plain text |
| Display name | `worthjob.user_profiles` | Same as above |
| Sign-in state | Login counters, lockout time, last login | Same as above |
| Analytics events | `worthjob.analytics_events` | Allowlisted event names; no personal data in `properties` |
| Access token | User's browser: `chrome.storage.local` | Never in `chrome.storage.sync`, never sent to anyone but the WorthJob API |

CVs, preferences and job investigations arrive in later phases. Each phase extends this table.

## 2. Authentication design (ADR-005)

- **Passwords:** Argon2id (argon2-cffi defaults), with transparent re-hashing when parameters change. Rules: 8–128 characters, upper- and lower-case, a digit and a symbol.
- **Tokens:** HS256 JWTs signed with `JWT_SECRET` (at least 43 random characters; UUIDs rejected at startup).
  - Claims: `sub`, `iat`, `exp`, `jti`, `iss=worthjob-api`, `typ=access`. Lifetime 24 h.
  - Decoding requires every claim, the correct issuer and the `HS256` algorithm, so `alg=none` and algorithm-confusion tokens are rejected.
  - `JWT_SECRET` must never be the Supabase JWT secret: tokens signed with it would also be trusted by Supabase.
- **Account enumeration resistance:**
  - Login returns one identical `AUTH_INVALID_CREDENTIALS` response for an unknown email, a wrong password, a locked account and a deleted account.
  - Unknown emails still run an Argon2 verification against a dummy hash, so timing is similar.
  - Registration necessarily reveals that an email is taken (`AUTH_EMAIL_TAKEN`); its rate limit (5/minute per IP) limits probing.
- **Brute-force protection:** a per-IP limit on login (10/minute), plus a per-account lockout (5 failures → 15 minutes).
- **Sessions:** deleting an account (`deleted_at`) immediately invalidates its tokens, because every request reloads the user.
- **Authorization:** `get_current_user` on protected routes and `require_admin` for admin-only routes. User-owned data is always read through `UserScopedRepository`, which filters by `user_id`. Other users' resources look exactly like missing ones (404).

### Token storage in the extension

The token lives in `chrome.storage.local`, which only this extension can read. It isn't synced to other devices, and it's removed on sign-out, on expiry and on any 401. The extension has no content scripts, so web pages can't reach it. Refresh tokens and "sign out everywhere" are P1.

## 2b. Job retrieval and SSRF protection (Phase 3)

The API fetches URLs supplied by users, so it must never become a way to reach internal systems (cloud metadata, the database, local services).

**Threat model:** a user submits a URL, or a URL that redirects or resolves, to a private, loopback, link-local or metadata address, a non-web port, or a non-HTTP scheme, hoping the server fetches it and reveals the response. Variants covered:
- IP encodings (`2130706433`, `0x7f.1`, `017700000001`)
- IPv4-mapped, IPv4-compatible, 6to4 and NAT64 IPv6
- DNS rebinding (the name resolves to a public address first, then a private one)
- mixed DNS answers
- redirects to forbidden targets
- environment proxies
- Unix sockets

**Controls:**

| Layer | Control | Where |
|---|---|---|
| Submission | Format check (http/https, host, no credentials); obvious local targets (localhost, `*.local`, `*.internal`, private literal IPs, non-80/443 ports) → 400 `URL_BLOCKED` | `url_normalization.py`, `url_guard.check_url_shape` |
| Every redirect hop | Same shape check before the request is sent; at most `FETCH_MAX_REDIRECTS` (5) hops | `fetcher.py` |
| Every connection | DNS resolved inside a custom httpcore backend; **all** addresses must be public (`is_global`, not multicast, after unwrapping embedded IPv4); the socket connects to the **validated IP** (no second lookup, so rebinding is impossible); TLS still verifies the original hostname; ports 80/443 only; Unix sockets refused | `url_guard.GuardedNetworkBackend` / `GuardedTransport` |
| Client | `trust_env=False` (no environment proxies), no cookies sent or kept, no auth headers, honest User-Agent | `fetcher.py` |
| Resources | Connect/read timeout 10 s, total 20 s, body cap 2 MB (by header and while streaming), HTML/XHTML/plain-text only | `fetcher.py`, settings `FETCH_*` |
| Outcome | A blocked address at fetch time → investigation `failed` / `URL_BLOCKED` (the response is never read) | `investigation_pipeline.py` |

**Retrieval ethics:** no sign-in, no bypassing paywalls, login walls or bot protection. 401/403/429/451 responses, challenge pages and near-empty pages produce `needs_manual_input`, and the user can paste the description instead (PRD §17).

**Content handling:** page HTML is parsed with the standard-library parser and never executed or rendered. Only extracted text and fields are stored: on the shared `jobs` row for fetched pages, and on the investigation for pasted text. Pasted descriptions are never written to the shared job.

## 2c. Data sent to AI and research providers (Phase 4)

| Provider | Receives | Never receives |
|---|---|---|
| Google Gemini (`LLM_PROVIDER=gemini`) | Job advertisement text (≤ 20k characters), deterministic extraction fields, normalized job, evidence titles, URLs and snippets | CV text, candidate profile, preferences, email, name, tokens |
| Tavily (`RESEARCH_PROVIDER=tavily`) | Search queries built from company name and job title | Anything about the user |

- Integration-tested: a marker placed in the user's preferences and email never appears in any prompt or query.
- Keys are sent in headers (`x-goog-api-key`, `Authorization: Bearer`), never in URLs; error messages and logs never include keys, prompts or content.
- Prompts treat job content as untrusted (fenced and neutralized), and findings are validated in code (`AI_PROMPTS.md` §1).
- Vendor terms: review Google's and Tavily's data-use and retention terms before inviting real users (gap G-030). Free tiers may use inputs to improve services.

## 2c-bis. Retrieval fallback through Tavily Extract (Phase 10)

When a job board blocks WorthJob's own fetcher (`blocked` or `unreachable`) or returns too little text, the **advertisement URL** is sent to Tavily Extract, which fetches the public page from Tavily's servers.

- **What Tavily receives:** only the ad URL. No user data, CV or preferences, and no cookies or credentials, so there's no login bypass.
- **When it's skipped:** the URL must first pass the SSRF format check. Pages flagged `forbidden_address` or `not_found` never go to Tavily.
- **Rejected responses:** browser-check and access-denied pages (several languages) are discarded, and the user is asked to paste the description instead.
- **Disclosure:** the report says the text came through the research provider.

**Terms-of-service decision (2026-11-22): no automated access to LinkedIn.**

- **Why:** LinkedIn's User Agreement prohibits scraping and other automated access to its pages, and reading them through a third-party extractor is still automated access.
- **What it means:** `retrieval.manual_only_domains` = `["linkedin.com"]`. For these domains WorthJob never fetches the page, either directly or through Tavily. The status is `needs_manual_input` / `RETRIEVAL_MANUAL_ONLY`, and the user pastes the description. Integration-tested: there are zero fetch and zero extract calls.
- **Other boards:** they're read directly, then through the extract fallback, until their terms are reviewed (gap G-129). Add a domain to `manual_only_domains` to stop all automated access to it, or to `retrieval.extract_fallback.denied_domains` to keep direct fetching but skip the third-party extractor.
- **Research isn't affected:** Tavily web search for employer research is separate. Its search results can include LinkedIn company pages, which come from Tavily's search index, not from WorthJob fetching LinkedIn.

## 2c-ter. "Analyze this page" (Phase 10)

The extension reads the job ad from the tab the user has open, **only when the user asks**: the side-panel button, the toolbar icon on that tab, or the right-click menu entry "Analyze this job with WorthJob".

| Control | How |
|---|---|
| Scope | `activeTab`: temporary access to that one tab, granted by the user's click. There's no host access to other sites, no content scripts and no background reading |
| What is read | JSON-LD `JobPosting` fields, then the visible text of the page's main area (≤ 30,000 characters). The page isn't modified, and no cookies, form values or credentials are read |
| What is sent | That text, plus the page URL, to the WorthJob backend (the same as pasting), which never fetches the URL in this case |
| Terms of service | LinkedIn's terms prohibit browser plugins that scrape it, so capture is **refused for LinkedIn** in the extension and on the server (`PAGE_CAPTURE_NOT_ALLOWED`). Other boards: the user views the page normally and WorthJob reads what's shown, but terms review is still pending (G-129) |

## 2d. CV lifecycle (Phase 6)

```mermaid
graph LR
  U[Upload PDF] --> V{validate: .pdf, application/pdf, %PDF-, size, not encrypted, pages}
  V -->|reject| E[400, nothing stored]
  V --> S[private storage: cv/user_id/uuid.pdf]
  S --> R[cv_documents row: uploaded]
  R --> P[background parse: pypdf, bounded]
  P -->|no text| F[failed: clear message]
  P --> X[redact emails, phones, links, addresses]
  X --> G[Gemini cv_extraction.v1]
  G --> C[candidate_profiles: CandidateProfile, no protected fields]
  C --> UR[user reviews and corrects]
```

| Stage | Control |
|---|---|
| Upload | Extension, content type and magic-byte checks; size (`CV_MAX_SIZE_MB`, default 5) checked while reading; encrypted, corrupt and over-long PDFs rejected; filename sanitized (display only) |
| Storage | Random key `cv/{user_id}/{uuid}.pdf`, validated against a strict pattern (local storage can't escape its root); Supabase bucket `cv-documents` is **private**, accessed only with backend S3 keys, no public URLs or ACLs |
| Parsing | Page cap and 40k-character cap; runs after the response in a worker thread; the **CV text is never stored or logged**; only the structured profile is stored |
| Before the LLM | `redact_contact_details`: emails, phone numbers, URLs and street addresses become placeholders (tested with realistic German and UK formats). Names aren't removed yet (gap G-070) |
| Model output | `CandidateProfile` forbids unknown fields and rejects protected characteristics at any depth; the prompt tells the model to ignore them |
| Replacement | The previous file is deleted immediately and its row marked inactive; user-added and "don't have" skills are kept |
| Deletion | `DELETE /profile/cv` removes **all** CV files, CV rows and the candidate profile. Snapshots inside past investigations remain until those reports are deleted (Phase 9) |
| Logs | A redacting filter on the application logger masks emails and phone numbers in every message (defence in depth) |

**Protected characteristics policy:**
- Age, date of birth, gender, nationality, citizenship, ethnicity/race, religion, marital or family status, children, disability, health, pregnancy, sexual orientation, photos and political views are never stored in the profile and never used in scoring.
- Fit scoring (Phase 7) compares skills and experience only.

**Retention:** the CV and profile are kept until you replace or delete them. The draft user-facing notice is [user/PRIVACY_NOTICE.md](user/PRIVACY_NOTICE.md).

## 2e. Retention, deletion and data subject rights (Phase 9)

| Data | Retention | Mechanism |
|---|---|---|
| Deleted report | Hidden immediately; purged after 7 days (`retention.deleted_report_days`) | `DELETE /reports/{id}` soft delete, then the purge job (startup and every 6 h) |
| Failed investigation | 30 days (`retention.failed_investigation_days`) | Purge job |
| Investigation data (assessments, evidence, feedback, snapshots) | With its investigation | FK `ON DELETE CASCADE` |
| CV file and profile | Until replaced or deleted | `DELETE /profile/cv` or account deletion |
| Account and everything else | Until account deletion | `DELETE /users/me`: storage objects first (503 and nothing deleted if storage is down), then the user row cascades |
| Logs | 14 days (`retention.log_days`) | Log rotation |

**Data subject requests (GDPR arts. 15–21):**
- **Access and portability:** `GET /users/me`, `GET /profile`, `GET /reports` and each report. A one-click export is gap G-100.
- **Rectification:** profile and preferences editing.
- **Erasure:** report, CV and account deletion (self-service).
- **Objection, restriction or other requests:** handled by email to the controller within one month (address in the privacy notice).

## 2f. API keys (MCP plan, phase M1, ADR-0020)

- **Format:** `wj_live_` plus 32 random bytes (URL-safe base64), generated with `secrets`.
- **Storage:** only the first 12 characters (`prefix`, for recognising a key) and `HMAC-SHA256(API_KEY_PEPPER, key)`. A database leak doesn't expose usable keys; **rotating `API_KEY_PEPPER` invalidates every key.**
- **Shown once:** the secret is returned only by `POST /api-keys`. It isn't listed, logged or stored; the log audit test checks this.
- **Who can create keys:** plans with MCP access (and admins). Anyone can list and revoke their own keys; another user's key looks like a missing one (`404`).
- **Limits:** at most `plans.mcp.mcp.max_api_keys` active keys per user. Keys are scoped (`investigations:read` / `investigations:write`) and revocable; `last_used_at` is updated at most once a minute.
- **Downgrades:** if the owner loses MCP access, their keys stop authenticating (`403 MCP_PLAN_REQUIRED`) but stay revocable.

## 2g. Callers' own LLM keys (MCP plan phase M8)

- **How the key arrives:** only in the `X-LLM-Api-Key` header, never in bodies, tool arguments or URLs.
- **How long it's kept:** in process memory (`byok_service`) until the investigation's pipeline picks it up, or at most 15 minutes. It's never written to the database or the queue, never logged, and never returned. Provider errors carry status codes only. Tests check the logs and the stored investigation row.
- **Custom endpoints:** `base_url` must be `https` and pass the SSRF guard, both before the request and on every connection (`GuardedTransport`).
- **Restarts:** because the key never leaves memory, a restart fails the investigation (`LLM_KEY_UNAVAILABLE`) instead of keeping the key.

## 3. Supabase posture (ADR-015)

- The backend is the only client. The extension holds no Supabase URL or key; the anon/publishable and service_role keys aren't used at all.
- All tables live in `worthjob`, which must **not** be in the Data API's exposed schemas (check in the dashboard).
- RLS is enabled on every table, including `alembic_version`, with no policies. CI fails if a table lacks RLS or appears in `public`.
- Connections require SSL (`sslmode=require` is added automatically). The pool is small (`DB_POOL_SIZE=5`).
- Database credentials and Storage S3 keys exist only in `backend/.env`, which is gitignored and excluded from Docker images (CI checks the image).

## 4. Logging rules

- Never log email addresses, phone numbers, passwords, tokens, API keys, CV content, request bodies or client IPs. Validators and the 429 handler follow this, and tests assert it for validators.
- Errors returned to clients carry only `error_code` and a safe message; stack traces stay in server logs.
- Settings errors name variables but never print their values.
- Known gap: uvicorn's own access log includes the client IP and request path (no bodies or headers). This is acceptable for local deployment, and is reviewed in Phase 10 before any public deployment (option: `--no-access-log`, or a filtered access logger).

## 5. Secrets handling

| Secret | Location | Never |
|---|---|---|
| `JWT_SECRET`, DB password, Supabase S3 keys, Gemini/Tavily keys | `backend/.env` (local), CI uses generated throwaway values | Committed, logged, shipped in the extension or the Docker image, pasted into chats or issues |

Safeguards: `.gitignore`, `.dockerignore`, gitleaks in pre-commit and CI, startup validation, `SecretStr` (masked in `repr`).

If a secret is exposed: **rotate it first** (Supabase password reset, new API keys, new `JWT_SECRET`, which signs everyone out), then remove it from history if it was committed.

## 6. GDPR checklist (status)

- [x] EU hosting region (Supabase `eu-west-1`)
- [x] Data minimization for accounts (email, optional name, password hash only)
- [x] Personal data excluded from logs and analytics properties
- [x] Privacy notice drafted (`user/PRIVACY_NOTICE.md`, pending legal review) and onboarding disclosure of third-party AI processing
- [x] Account, CV and report deletion, plus retention jobs (Phase 9)
- [ ] Review the Supabase, Google (Gemini) and Tavily data-processing terms before inviting real users (Phase 10)
