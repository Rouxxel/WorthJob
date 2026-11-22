# WorthJob — Security and privacy

**Version:** 3 (Phase 4). Updated in Phases 3 (SSRF), 4 (AI data flows), 6 (CVs), 9 (deletion) and 10 (final review). Baseline: plan §4.5 and PRD §17.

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
- [ ] Privacy notice disclosing processing and third-party AI (Phase 6, `user/PRIVACY_NOTICE.md`)
- [ ] Account, CV and report deletion, plus retention jobs (Phase 9)
- [ ] Review the Supabase, Google (Gemini) and Tavily data-processing terms before inviting real users (Phase 10)
