# WorthJob — Known gaps

A living list of gaps found during implementation: things that are missing, deferred, unverified, or weaker than the plan or PRD intends. Each gap names its **owner** (who has to act) and **target** (when it should be closed). Close a gap by moving it to "Closed" with the date and the commit/phase that fixed it.

**Severity:** **High** = blocks a phase exit criterion or is a security/privacy risk · **Medium** = degrades quality or reliability · **Low** = polish or documentation.

Last updated: 2026-11-22 (Phase 10 in progress).

## Open

### Environment and operations

| ID | Gap | Severity | Owner | Target |
|---|---|---|---|---|
| G-002 | **GitHub Actions results are unverified.** The repository is private, so CI runs couldn't be inspected from the development environment; only the local equivalents (`scripts/ci_local.*`) were run. | Medium | Owner | Next push |
| G-003 | **Branch protection** with required checks isn't enabled (`documentation/CI_CD.md` §6). | Medium | Owner | Before inviting collaborators |
| G-004 | **Gemini and Tavily keys were shared in chat** and should be considered exposed until rotated. | High | Owner | Before Phase 4 |
| G-005 | The `v0.1.0`–`v0.3.0` **release tags** were never pushed, so `release.yml` has never run. | Low | Owner | Phase 10 at the latest |
| G-006 | Confirm in the Supabase dashboard that the `worthjob` schema is **not exposed** through the Data API (defence in depth on top of RLS). | Medium | Owner | When applying migrations |

### Backend

| ID | Gap | Severity | Owner | Target |
|---|---|---|---|---|
| G-010 | The investigation runner and rate limits are **in memory**. The API must run with `WORKERS=1`, and a restart interrupts running analyses (recovered as `INTERRUPTED`). Upgrade path: `arq` worker + Redis-backed limits. | Medium | Dev | P1 (Phase 11) |
| G-011 | **uvicorn's access log records client IPs and request paths.** Acceptable locally, but not for a public deployment (`SECURITY_PRIVACY.md` §4). | Medium | Dev | Phase 10 |
| G-012 | **No refresh tokens or "sign out everywhere".** Access tokens live 24 h and can't be revoked individually (deleting the account does revoke them). | Low | Dev | P1 (Phase 11) |
| G-014 | The CodeQL and `pip-audit` jobs are **advisory** (`continue-on-error`); dependency vulnerabilities don't fail CI yet. | Medium | Dev | Phase 10 |

### Retrieval (Phase 3)

| ID | Gap | Severity | Owner | Target |
|---|---|---|---|---|
| G-040 | `GuardedTransport` swaps httpx's **private** `_pool` attribute (httpx 0.28 has no public network-backend hook). An httpx upgrade could silently bypass the guard. Mitigated by a unit test asserting the guarded backend is in place; re-check on every httpx bump (Dependabot PRs). | High (on upgrade) | Dev | Every httpx upgrade |
| G-041 | **Extraction is heuristic for pages without JSON-LD:** title comes from `<title>` (often includes the site name), and company/location/salary are usually missing. Gemini normalization in Phase 4 should fill these. | Medium | Dev | Phase 4 |
| G-042 | JavaScript-rendered job boards (content loaded client-side) return little text and fall back to manual input. No headless browser by design (cost, attack surface); Apify is the optional P1 fallback. | Medium | Dev | P1 (Phase 11) |
| G-043 | Bot-challenge detection relies on a short list of vendor markers; unknown challenge pages may pass as "ok" and then fail the minimum-text rule (still safe, just a less precise message). | Low | Dev | Revisit with real-ad testing (Phase 10) |
| G-044 | Retrieval doesn't check `robots.txt`. Requests are single, user-initiated, and identified by User-Agent, but a robots policy decision should be documented before public launch. | Low | Owner | Phase 10 |
| G-045 | The `not_found` (404/410) outcome is a useful ghost-job signal, but it's only used to request manual input. Still open after Phase 5 (see G-063). | Medium | Dev | Phase 8 |
| G-046 | Shared job rows are refreshed only when older than 24 h, so a listing removed within that window still looks available to the next investigation. | Low | Dev | Phase 5 (ghost-job signals) |
| G-047 | A pasted description's title is only guessed from its first line (≤ 120 characters); otherwise the report has no title until Phase 4's Gemini normalization. | Low | Dev | Phase 4 |

### AI and research (Phase 4)

| ID | Gap | Severity | Owner | Target |
|---|---|---|---|---|
| G-051 | **No cost or quota tracking** per investigation (tokens, Tavily credits). Quota errors degrade gracefully but aren't surfaced to admins. | Medium | Dev | Phase 9 (admin analytics) |
| G-052 | **No caching of research results** across investigations of the same company (each run spends up to 6 queries). | Medium | Dev | P1 (Phase 11) |
| G-053 | The fake LLM only exercises the plumbing. Phase 5 added a synthetic eval set (12 fixtures); **real ads with recorded model outputs** are still missing (G-064). | Medium | Dev | After G-050 |
| G-054 | Evidence `published_at` isn't parsed from Tavily's `published_date` (kept only in memory); listing-age signals rely on JSON-LD `datePosted`. | Low | Dev | Phase 5 |
| G-055 | The vacancy-on-official-site check relies on the model reading search snippets; there's no dedicated careers-page fetch yet. | Medium | Dev | Phase 5 |

### Trust Engine (Phase 5)

| ID | Gap | Severity | Owner | Target |
|---|---|---|---|---|
| G-060 | **Thresholds and points are calibrated on 12 synthetic fixtures only.** They need recalibration with real advertisements (and real Gemini findings) before launch; false scam warnings are a PRD §24 risk. | High | Dev + Owner | Phase 10 (real-ad testing) |
| G-061 | Ad-text detectors are **English-only regexes**, so German or other-language ads miss deterministic scam signals (AI findings may still catch them). | Medium | Dev | P1 (Phase 11) |
| G-062 | `assess_trust` is one long function (pylint size checks disabled for it). Split it into per-dimension helpers when Phase 8 adds the recommendation engine. | Low | Dev | Phase 8 |
| G-063 | The 404/410 "advertisement removed" outcome (G-045) still isn't passed to the Trust Engine, because it's lost when the user pastes the description. | Medium | Dev | Phase 8 |
| G-064 | Recorded real-LLM outputs aren't part of the eval yet; fixtures inject AI analysis fields directly. | Medium | Dev | After G-050 (live keys) |

### Career profile (Phase 6)

| ID | Gap | Severity | Owner | Target |
|---|---|---|---|---|
| G-071 | **No OCR:** scanned or image-only CVs can't be parsed (clear message; the user can add skills manually). | Low | Dev | P1 (Phase 11) |
| G-073 | CV parsing uses FastAPI background tasks in the API process: a restart during parsing leaves the CV `uploaded` forever (the user can re-upload). Add startup recovery like investigations. | Medium | Dev | Phase 9 |
| G-074 | The onboarding and Settings UI isn't covered by automated browser tests (logic helpers are unit-tested); see G-021. | Medium | Dev | Phase 10 |
| G-075 | The privacy acknowledgement is stored only in the extension (`privacyAcknowledgedAt`), not server-side with a notice version; consent can't be proven later. | Medium | Dev + Owner | Phase 9 |
| G-076 | The questionnaire catalogue and UI are English-only; the free-text lists (titles, industries, locations) aren't normalized. | Low | Dev | P1 |
| G-077 | `pypdf` text order can be wrong for multi-column CVs, which may reduce extraction quality. | Low | Dev | Phase 10 (real CV testing) |

### Fit and Alignment (Phase 7)

| ID | Gap | Severity | Owner | Target |
|---|---|---|---|---|
| G-080 | The fairness and intent tests use **fake LLM outputs**; a periodic live check with real Gemini (same CV with different protected cues, management vs hands-on role) is still needed. | High | Dev | With G-050 |
| G-081 | Fit, alignment and value weights are **untuned**; calibrate with real ads and user feedback (Phase 9 feedback). | Medium | Dev | Phase 10 |
| G-082 | Requirement-to-skill matching relies on the model plus a whole-word override for "don't have"; synonyms (for example "k8s" vs "Kubernetes") aren't normalized. | Medium | Dev | P1 |
| G-083 | Hourly and daily salaries assume full-time hours (2080 h, 220 days), and there's no tax or region context; currencies are never converted, by design. | Low | Dev | P1 |
| G-085 | Name redaction only targets a leading name line (2–4 capitalised words in the first 3 lines); names elsewhere (references, signatures) still reach Gemini. | Medium | Dev | Phase 10 |

### Recommendation and report (Phase 8)

| ID | Gap | Severity | Owner | Target |
|---|---|---|---|---|
| G-090 | **The exit criterion "demonstrated on real URLs" isn't met yet:** every run so far used fake providers and fixtures. It needs live keys (G-050) and real advertisements. | High | Owner + Dev | Before Phase 10 |
| G-091 | The narrative pass is off by default and only tested with the fake LLM; its validation (ids, numbers) doesn't catch new qualitative claims without numbers. | Medium | Dev | Phase 10 (with live testing) |
| G-093 | Accessibility is covered by semantic markup and focus styles only; no automated a11y audit (axe/Lighthouse) or screen-reader test yet. | Medium | Dev | Phase 10 |
| G-094 | Labels, explanations and next steps are English-only. | Low | Dev | P1 |

### History, analytics and deletion (Phase 9)

| ID | Gap | Severity | Owner | Target |
|---|---|---|---|---|
| G-100 | No one-click **data export** (GDPR portability); data is available through the API but not as a download. | Medium | Dev | Phase 10 |
| G-101 | The purge job runs in the API process (startup and every 6 h); with the API stopped, purges are delayed until the next start. | Low | Dev | P1 (worker) |
| G-102 | Account deletion also deletes the user's analytics events, so historical admin metrics drop. Option: anonymize instead of delete. | Low | Owner | Phase 10 |
| G-103 | `report_shared` exists as an event, but there's no share or copy-summary feature yet (P1). | Low | Dev | Phase 11 |
| G-104 | Logs are rotated per process start; the 14-day retention isn't enforced automatically outside `pycache_n_logs_deleter.py`. | Low | Dev | Phase 10 |

### Phase 10: owner-gated launch items (blocking v1.0.0)

| ID | Gap | Severity | Owner | Target |
|---|---|---|---|---|
| G-110 | Production-like local deployment against **Supabase** (database + private bucket) not yet performed: needs G-001 / G-072 fixed. | High | Owner | v1.0.0 |
| G-111 | `pytest -m live` and **20+ real job ads** (threshold calibration, G-060 / G-090) need rotated Gemini and Tavily keys (G-004 / G-050). | High | Owner + Dev | v1.0.0 |
| G-112 | **Backup/restore drill** (`pg_dump` of `worthjob` + bucket download, restore into the test container) and the **Supabase exposure check** (anonymous `/rest/v1/users` must fail) need project access. | High | Owner | v1.0.0 |
| G-113 | **p50 < 60 s / p95 < 120 s** latency can only be measured with real providers. | Medium | Dev | With G-111 |
| G-114 | **`v1.0.0` tag and release** through `release.yml`, then deployment of that exact artifact; GitHub Actions results are still unverified (G-002). | High | Owner | v1.0.0 |
| G-115 | Local user testing with invited testers and feedback collection hasn't happened. | Medium | Owner | v1.0.0 |

| G-116 | **Gemini quota (partly mitigated):** switching to `gemini-2.5-flash` restored service, because free-tier quotas are per model. Earlier, the configured key hit `429 PROVIDER_QUOTA_EXCEEDED` after one full run (one CV plus two analyses, about 12 calls), which looks like free-tier limits. Runs then degrade (no normalization, so no research queries). It needs a paid tier or higher limits before user testing. | High | Owner | v1.0.0 |
| G-119 | Gemini sometimes leaves `title` null for ads with an obvious title (seen on the scam ad); the report then falls back to extracted fields. Consider a prompt tweak. | Low | Dev | Phase 10 |

| G-121 | LinkedIn **search-results** links (`/jobs/search-results/?currentJobId=…`) point at a list page, not the ad. They're now canonicalized to `/jobs/view/<id>/`, but that page is still blocked (G-120). | Low | Dev | With G-120 |

| G-124 | LinkedIn extract text sometimes starts with a page banner ("Get notified about new … jobs"), so the deterministic title is wrong when Gemini is unavailable. Normalization fixes it when the LLM works. | Low | Dev | Phase 11 |
| G-125 | Shared `jobs` rows aren't purged when no investigation references them any more (retention). | Low | Dev | Phase 11 |
| G-126 | **Gemini free-tier quota is the bottleneck:** `gemini-2.5-flash` ran out after about 15 calls on 2026-11-22, and runs then degrade (no normalization, Fit unavailable because the CV parse failed). Real-ad calibration (G-111) needs billing or a higher quota. | High | Owner | v1.0.0 |

| G-128 | Migration `0008` reached Supabase through an Alembic run on 2026-11-22 without an explicit request; the exact command couldn't be identified from the logs (no data was affected, and no downgrade or drop ran there). Mitigated by the migration guard (RUNBOOK §5b); there's no automated test of the guard itself yet (verified manually: read-only allowed, unconfirmed upgrade refused, downgrade refused, confirmed upgrade allowed). | Medium | Dev | Phase 11 |
| G-129 | Terms of the other boards (StepStone, InfoJobs, Indeed, Glassdoor, …) haven't been reviewed; they're still read directly and then through the extract fallback. Review them and add domains to `manual_only_domains` where automated access is prohibited. | Medium (before external users) | Owner | Phase 11 |

| G-130 | "Analyze this page" is covered by unit tests (fake DOM, mock `chrome`) and backend integration tests, but not yet checked in a real Chrome on InfoJobs, StepStone and Indeed pages. | Medium | Owner + Dev | Next manual test |

| G-135 | **Full mode (BYO key) covers Trust and the recommendation only:** Fit and Alignment from a candidate profile and preferences sent in the request aren't implemented yet (MCP plan M8 task 3). | Low | Dev | When an MCP customer asks for it |
| G-134 | **Rate limits aren't shared across API instances** (slowapi keeps counters in each process). Database quotas (MCP units, daily analyses, concurrency) are exact; per-minute limits are per instance. Configure slowapi's Redis storage before running more than one API instance. | Low | Dev | Before scaling out |
| G-133 | **MCP host compatibility not checked by a person:** the MCP endpoint is verified with the official SDK client (in memory and over Streamable HTTP), but not yet in MCP Inspector or a real MCP host (static bearer headers, revision 2026-07-28 support). | Medium | Owner | MCP M4 |
| G-132 | **MCP tier** (€14.99/month: everything in Pro plus MCP/API access with its own quota) is **built** (MCP plan M0–M8, off by default) but **not yet sold**. Still needed: payments (Stripe), the M6 launch checklist (testers, 50 or more real URLs, measured cost, final quota, legal review) and the real-host check (G-133). **Donations** are planned, not built. See [ROADMAP.md](ROADMAP.md) and [MCP_IMPLEMENTATION_PLAN.md](MCP_IMPLEMENTATION_PLAN.md). | Medium | Owner + Dev | MCP launch |
| G-131 | **Plus is display-only:** there's no payment provider (Stripe or similar), no subscription lifecycle (renewal, cancellation, failed payment) and no invoices or VAT handling; `users.plan` is set manually. The €1.99/month price is shown in the UI. | Medium | Owner + Dev | Phase 11 |

### Extension

| ID | Gap | Severity | Owner | Target |
|---|---|---|---|---|
| G-021 | **No automated browser tests** (Chrome APIs and real DOM). The extension's logic is unit-tested in Node with mocks, and the UI is covered by the manual QA checklist only. | Medium | Dev | Phase 10 (consider Playwright with the extension loaded) |
| G-022 | Report history isn't shown in the side panel; only the latest investigation is reachable. | Low | Dev | Phase 9 |

### Product and documentation

| ID | Gap | Severity | Owner | Target |
|---|---|---|---|---|
| G-030 | **Legal documents drafted** (2026-11-23, [legal/README.md](legal/README.md)): privacy policy, terms of service, sub-processors, cookies, imprint template, Chrome Web Store disclosures and API terms, written from the code. **Pending:** controller identity, DPAs and transfer mechanisms, the Render region decision, IP addresses in access logs, consent at sign-up, and **legal review** before real users. See the owner checklist in legal/README.md. | High (before real users) | Owner | Before public launch |
| G-031 | Open questions in plan §23 (authorship headers, Supabase plan and production project, report sharing, account model, distribution, scoring thresholds, admin access, languages, GHCR, Supabase Auth) are unanswered. | Medium | Owner | Before the phase that needs each answer |

## Closed

| ID | Gap | Closed | How |
|---|---|---|---|
| G-900 | Rate limits never applied (the template's `"5/m"` was silently ignored by slowapi). | 2026-11-22 | Phase 1: limits use `"minute"`, and a test parses every configured limit |
| G-901 | `scripts/ci_local.ps1` could read the real `backend/.env` (PowerShell deletes empty variables). | 2026-11-22 | Phase 1: `ENV_FILE=none` sentinel |
| G-902 | `.env` would have been baked into Docker images (template `.dockerignore`). | 2026-11-22 | Phase 0: root `.dockerignore`, plus a CI check that the image has no `.env` |
| G-903 | The template's test-file ignore patterns would have excluded the test suite from git. | 2026-11-22 | Phase 0 |
| G-070 | Names weren't redacted from CV text sent to Gemini. | 2026-11-22 | Phase 7: `strip_leading_name` removes the leading name line, including hyphenated names (bug found by the fairness test). Remaining cases are in G-085 |
| G-050 | Gemini and Tavily had never been called with real keys. | 2026-11-22 | Live tests added (`tests/live/test_providers_live.py`) and passing. The first live run found that Gemini **rejected 4 of 5 output schemas** ("too many states", and `title` fields stripped from schemas), so every call fell back to schema-less JSON and CV extraction failed validation. Fixed in `inline_json_schema`, with a unit test |
| G-007 | The `GEMINI_MODEL` id was unverified. | 2026-11-22 | Verified through the models API; see G-117 for availability |
| G-122 | Board tracking and search parameters (`eBP`, `refId`, `rltr`, `applicationOrigin`, …) made the same ad count as different jobs. | 2026-11-22 | Fixed: canonical URLs for LinkedIn (`/jobs/view/<id>/`), StepStone, InfoJobs, Indeed and Glassdoor (query dropped), plus more tracking parameters; unit-tested with the real links |
| G-117 | `gemini-3.8-flash` was overloaded (503) and timing out. | 2026-11-22 | `GEMINI_MODEL=gemini-2.5-flash`: all 6 live tests pass |
| G-118 | End-to-end latency was unmeasured (68 s on the first live run). | 2026-11-22 | Live run with fixed schemas: legitimate ad 34 s, scam ad 41 s, CV parse 9 s, all under the p50 60 s target; p95 over 20+ ads is still in G-111 |
| G-127 | Tavily Extract returned InfoJobs' browser-check page, which was analysed as an ad. | 2026-11-22 | `looks_like_block_text` rejects access and browser-check pages (EN/ES/DE) and `min_chars` was raised to 800; integration-tested with the real page text |
| G-123 | LinkedIn ToS: automated access through the extract fallback. | 2026-11-22 | Decided: no automated access to LinkedIn at all (`manual_only_domains`); users paste the description. See SECURITY_PRIVACY §2c-bis |
| G-120 | Major job boards block server-side reading (InfoJobs blocks Tavily too, with a JavaScript check). | 2026-11-22 | **"Analyze this page"**: the extension reads the ad from the user's open tab (activeTab), unit- and integration-tested. LinkedIn is excluded by the ToS decision; a manual check in Chrome on InfoJobs is pending (G-130) |
| G-001 | Supabase `.env` (project ref, pooler URLs, password, JWT secret) was invalid. | 2026-11-22 | Fixed: session pooler `aws-0-eu-west-1`, migrations `0001`–`0007` applied (14 tables, all with RLS), `/health` reports `db: ok` |
| G-072 | Supabase Storage had only been tested with a fake S3 client. | 2026-11-22 | Verified live: CV upload, parse and account deletion against the private `cv-documents` bucket; no leftover objects |
| G-020 | The extension ID wasn't stable. | 2026-11-22 | Phase 10: fixed manifest `key`, ID `jlibbdlndcpddiihjdmeffmgoplcgmad` |
| G-904 | `scripts/export_sql_migrations.ps1` pointed to a mangled path (an escape character instead of `\e`). | 2026-11-22 | Phase 6: fixed and verified; a repository-wide control-character scan found no other cases |
