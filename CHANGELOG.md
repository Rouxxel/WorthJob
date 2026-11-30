# Changelog

All notable changes to WorthJob are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow the root `VERSION` file.

## [Unreleased]

### Added (Phase 10, in progress)

- **Generic provider tuning names:** `LLM_TIMEOUT_SECONDS`, `LLM_MAX_RETRIES`, `RESEARCH_TIMEOUT_SECONDS` and `RESEARCH_MAX_QUERIES_PER_INVESTIGATION` replace the provider-specific names, since they tune whichever provider is active. `GEMINI_TIMEOUT_SECONDS`, `GEMINI_MAX_RETRIES`, `TAVILY_TIMEOUT_SECONDS` and `TAVILY_MAX_QUERIES_PER_INVESTIGATION` still work as deprecated aliases, so existing deployments don't break.
- **Wake on install (landing page):** clicking "Add to Chrome" (download or store listing) silently sends `GET /health` to the API, so a sleeping Render server is awake by the time the visitor signs up. It uses `no-cors`, sends no credentials and ignores errors. The address is set with `VITE_API_BASE_URL` (default Render; empty turns it off).
- **Wake on open:** the extension's side panel, Settings and onboarding send a silent `GET /health` as soon as they open, so Render's free tier starts waking up straight away. The logo-click ping stays, and both share the 5-second throttle. Errors are never shown.
- **Dismissible beta notice:** the Beta banner in the extension (side panel, Settings, onboarding) and on the landing page has a × button that hides it for good on that device. The **Beta** badge always stays. The choice is stored locally (extension storage / `localStorage`) and documented in COOKIES.md.
- **MCP plan audit follow-ups:**
  - **Suspension covers OAuth:** the admin suspension endpoint also revokes OAuth tokens (`oauth_tokens_revoked`).
  - **Admin metrics:** MCP figures gain units per day, anonymised top keys and the result-cache hit rate.
  - **Worker health:** `/health` reports `queue` (`ok`/`stalled`/`unavailable`) with the durable queue.
  - **Landing page:** an MCP guide link and an optional "Request early access" button (`VITE_EARLY_ACCESS_URL`).
  - **Docs:** a troubleshooting section in `MCP.md`; G-132, ROADMAP and the plan header updated.
- **Legal drafts** (`documentation/legal/`, gap G-030):
  - **Documents:** privacy policy v2, terms of service, sub-processors, cookies, imprint template and Chrome Web Store disclosures, written from what the code does, with an owner checklist.
  - **Website:** the footer links to them.
- **MCP layer, phase M8:** full mode on the caller's own LLM key (`mode=full`, key in the `X-LLM-Api-Key` header, REST and MCP).
  - **Providers:** Gemini, or any OpenAI-compatible API (a new provider; custom `base_url` must be public `https` and goes through the SSRF guard).
  - **Key handling:** held in memory only, never stored or logged.
  - **Result:** AI-assisted Trust and a `recommendation` block (additive to `EvidenceReportV1`).
  - **Deferred:** Fit and Alignment from the request (G-135).
- **MCP layer, phase M7:** a built-in OAuth 2.1 authorization server for MCP apps (ADR-0026, migration 0013).
  - **Discovery:** RFC 8414 and RFC 9728 documents, plus a `WWW-Authenticate` challenge with `resource_metadata`.
  - **Clients:** dynamic client registration.
  - **Sign-in:** a consent page served by the API (WorthJob email and password), with PKCE-S256 codes.
  - **Tokens:** rotating refresh tokens and revocation. Tokens are stored as HMACs.
  - **Default:** off (`MCP_OAUTH_ENABLED=false`); API keys keep working. The brief Supabase Auth variant was removed.
- **MCP layer, phase M6 (engineering):**
  - **Security:** failed API-key attempts are throttled per address (`API_KEY_ATTEMPTS`), and a gitleaks rule catches `wj_live_` keys.
  - **Cost:** research results are cached in Redis for 48 h.
  - **Abuse controls:** an MCP usage-burst alert, an admin endpoint to revoke an account's keys, and MCP numbers in admin metrics.
  - **Developer experience:** a "For developers" section on the landing page, draft API terms, and a privacy notice section on API and MCP data.
  - **Launch checklist:** recorded for the owner.
- **MCP layer, phase M5:** a durable Postgres job queue.
  - **Queue:** migration 0012 adds `investigation_jobs`; work is claimed with `FOR UPDATE SKIP LOCKED` and stale jobs are re-queued (after 3 attempts the investigation fails as `INTERRUPTED`).
  - **Modes:** the `INVESTIGATION_QUEUE=postgres` setting, `RUN_MODE=all|api`, and a separate `python worker.py`.
  - **Durability:** investigations survive restarts and sleeping hosts. Enqueueing happens in the same transaction as creation.
  - **Default:** unchanged (`memory`). Shared rate limits across instances are deferred (G-134).
- **MCP layer, phase M4:** the MCP server tools at `/mcp` ([MCP.md](documentation/MCP.md)).
  - **Tools:** `check_job_url`, `investigate_job` (waits for the result), `get_investigation`, `get_evidence`.
  - **Resources and prompt:** the Trust methodology and the result schema as resources, plus the `screen_jobs` workflow prompt.
  - **Access:** an API-key gate (`401` with `WWW-Authenticate: Bearer`), scopes, and the same quota and services as REST v1.
  - **Verified:** with the official SDK client over Streamable HTTP. A check in a real MCP host is pending (G-133).
- **MCP layer, phase M3:** the public REST API v1 ([API_V1.md](documentation/API_V1.md)), served when `MCP_ENABLED=true`.
  - **Endpoints:** `POST /v1/investigations` (evidence mode; reuse at 0 units), `GET /v1/investigations/{id}` (long-poll), `.../evidence`, `POST /v1/check-url` and the public `GET /v1/schema/investigation.json`.
  - **Access:** scoped API keys, rate limits per key, and the separate MCP quota. Only investigations created through the API are visible.
- **MCP layer, phase M2:** evidence-mode investigations (`analysis_mode = "evidence"`) for the public API and MCP.
  - **No LLM:** zero LLM calls; deterministic Trust with confidence capped at medium and no label.
  - **Contract:** `EvidenceReportV1` (scores with bands, evidence-cited flags, 300-character snippets, untrusted-content notice), snapshot-tested for additive-only changes.
  - **Reuse:** a recent result for the same job costs 0 units.
  - **Policy:** LinkedIn URLs need the caller's text; API results expire after 30 days.
- **MCP layer, phase M1** ([MCP_IMPLEMENTATION_PLAN.md](documentation/MCP_IMPLEMENTATION_PLAN.md)):
  - **MCP plan:** everything in Pro plus MCP access, €14.99/month, the highest tier. `config_file.json → plans.mcp` holds its separate quota (100 units a day, 2,000 a month, 3 at once and 5 keys; placeholders). Pro now upgrades to MCP, and admins get MCP as the highest tier.
  - **API keys:** `POST/GET /api-keys`, `DELETE /api-keys/{key_id}`. Keys are HMAC-hashed with `API_KEY_PEPPER`, shown once, scoped and revocable.
  - **Usage:** `GET /api-keys/usage`, plus `plan.mcp_access` and `plan.mcp_limits` on `/users/me`.
  - **Migration 0011:** `users.plan` accepts `mcp`; new `api_keys` table; `investigations.source`, `api_key_id` and `analysis_mode`. Extension analyses now count only `source = 'extension'`.
  - **Extension Settings:** an "API & MCP access" card (usage, create, copy once, revoke, MCP client snippet) and an MCP plan card.
- **MCP layer, phase M0** ([MCP_IMPLEMENTATION_PLAN.md](documentation/MCP_IMPLEMENTATION_PLAN.md)):
  - **Server:** the official MCP Python SDK v2 (`mcp==2.3.0`), with pinned transitive packages that are each at least 7 days old, is mounted in the API at `/mcp`. It uses Streamable HTTP and protocol 2026-07-28, and is off unless `MCP_ENABLED=true`.
  - **Preview tool:** `worthjob_status`.
  - **Host protection:** requests are accepted only for localhost and `PUBLIC_BASE_URL`'s host.
  - **Decisions:** ADR-0017 to ADR-0025.
- **MCP plan price:** €14.99/month (was €11.99), still everything in Pro plus MCP access, the highest tier.
- **Side-panel results:** after an analysis, the side panel shows the recommendation plus **Trust, Candidate Fit and Personal Alignment**, each with its score and a one-line takeaway.
  - Trust shows scam and ghost-job risk, or the number of critical warnings.
  - Candidate Fit shows matching and unverified skills; Personal Alignment shows matches and conflicts, or triggered dealbreakers.
  - Locked or unavailable engines say why.
  - A short note invites the user to open the full report for the evidence and next steps.
- **MCP plan redefined (planned):** everything in **Pro** plus MCP access, **€11.99/month**, the highest tier; Pro doesn't include MCP. Evidence-mode results return the Trust score **and** risk bands. Updated in ROADMAP, the MCP implementation plan and the landing page.
- `documentation/MCP_IMPLEMENTATION_PLAN.md`: a phase-by-phase plan (M0–M8) for the MCP plan and public API.
  - **Design:** API keys and a separate quota; an LLM-free evidence mode with the stable `EvidenceReportV1` contract; REST v1; an MCP server (Streamable HTTP, SDK v2); a durable job queue; then OAuth 2.1 and bring your own LLM key.
  - **Protocol basis:** MCP revision 2026-07-28, where sampling is deprecated, so the plan doesn't rely on it.
- **Plain-language error messages** (`extension/lib/errors.js`):
  - Every error shown in the side panel, Settings, onboarding and reports goes through one helper.
  - Messages the backend already writes for users pass through: sign-in, CV, plan limits, paste the description.
  - Technical or unexpected failures are replaced, for example "Is it running?", "HTTP 500", "The database is not available", "Invalid authentication token" and "private network, non-standard port". Instead users see messages like *"We can't reach WorthJob right now…"* or *"Something went wrong on our side…"*.
  - **Admins** (`ADMIN_EMAILS`) see the same message followed by the technical details: `[CODE · HTTP status · original message]`.
  - The landing page makes no backend calls, and its install and Get Chrome messages were already plain.

- The side panel's **Connection diagnostics** (server URL and *Check connection*) is shown only to admins (`ADMIN_EMAILS`). Regular users no longer see it.
- **Visible ivory accent:** the previous ivory (`#f4efe1` / `#fffff0`) was indistinguishable from the white body text on dark backgrounds. The accent is now an ivory-gold (`--accent: #e2cf9a`, `--accent-strong: #ecdcb0`), with stronger accent borders, in both the extension and the landing page (`--color-ivory`).
- **"Any" option in the questionnaire:** added to employment type, work mode, willingness to relocate and every company preference (size, stage, culture, management style, team structure, hierarchy).
  - It's exclusive: selecting it makes the other options inactive until it's deselected, and the API rejects combining it with others.
  - The alignment engine treats it as no preference, except relocation "Any", which counts as open to relocating.
- **Simpler onboarding skills editor:**
  - The "don't have" action and the "Skills you don't have" list are removed, because skills you don't list are already treated as unverified, never assumed.
  - The "Add a skill" field now sits above "Skills you have".
  - Saving clears any previously marked lacking skills.

- **Silent health check:** clicking the logo or the WorthJob name and slogan in the extension header sends `GET /health` to the active backend, with no visual feedback. It wakes a sleeping Render instance before an analysis. Throttled to once per 5 s (`lib/health_ping.js`).
- **Admins get the highest tier:** accounts in `ADMIN_EMAILS` always get Pro (unlimited, all scores). It's computed at request time (`plan_service.effective_plan_id`); the stored `users.plan` isn't changed, so removing an email from `ADMIN_EMAILS` reverts that account to its own plan.
- **Live:** the API on Render (`https://worthjob.onrender.com`) and the landing page on Vercel (`https://worth-job.vercel.app`). The downloadable extension now defaults to the Render backend, with localhost kept for Developer mode.
- `documentation/ROADMAP.md`, covering the planned **MCP tier** (€9.99/month: Free plus MCP/API access with its own quota, evidence-first, the caller's own LLM), **Stripe** payments and **donations**. The landing page has "Coming soon" and donation sections.
- **Three tiers** (migration `0010` adds `pro`):

  | Plan | Price | Analyses per day | Scores |
  |---|---|---|---|
  | **Free** | €0 | 5 | Trust only |
  | **Plus** | €1.99/month | 25 | Trust, Fit and Alignment |
  | **Pro** | €3.99/month | Unlimited | Everything in Plus |

  - Free-plan analyses skip the Fit and Alignment AI calls (fewer tokens). The report marks those sections as locked (`availability: "locked"`) and the recommendation is labelled "Based on Trust only (Free plan)", with no confidence penalty.
  - Each investigation records its `plan` and `features`, so reports never change after an upgrade.
  - `/users/me` exposes `features` and the next tier's offer.
  - Extension Settings shows three plan cards, with upgrade buttons only for higher tiers ("coming soon"). The landing page pricing shows three tiers.
- Authorization matrix over every route (no token, invalid token, other user, owner, admin); a new route fails the test until it's classified.
- Failure-mode suite: Gemini timeout, quota, invalid JSON and auth; Tavily down; storage down; job page 403; pipeline crash; malformed input. Each ends in a clear message with no leaked internals.
- Full-flow log audit (with fuzzed PDFs), plus rate-limit checks on analyze and client events.
- `pip-audit`: no known vulnerabilities in `requirements.txt` (2026-11-22).
- **Stable extension ID** via a fixed manifest `key`: `jlibbdlndcpddiihjdmeffmgoplcgmad` (`ALLOWED_ORIGINS` in `.env.example`).
- Docs: `RUNBOOK.md`, `DEMO_SCRIPT.md`, `user/RECRUITMENT_DRAFT.md` (not posted).
- **Tavily Extract retrieval fallback:** when a board blocks direct reading (blocked or unreachable) or the page has too little text, the ad URL is read through Tavily Extract.
  - Access and browser-check pages are rejected, with one retry.
  - Configured in `retrieval.extract_fallback` (enabled, outcomes, `denied_domains`, `min_chars`, attempts).
  - Stored as `retrieval_method = extract` (migration `0008`), and the report discloses it.
- Canonical job-board URLs: LinkedIn `/jobs/view/<id>/`; StepStone, InfoJobs, Indeed and Glassdoor drop their query strings.
- Live provider tests (`tests/live/test_providers_live.py`) that load only the provider settings from `.env`.

- **No automated access to LinkedIn** (ToS decision): `retrieval.manual_only_domains = ["linkedin.com"]`. These pages are never fetched or extracted; the status is `RETRIEVAL_MANUAL_ONLY` and the user pastes the description.
- **Migration guard:** Alembic refuses to change a non-local database without `WORTHJOB_MIGRATE_TARGET=<host>`, and refuses downgrades there without `WORTHJOB_ALLOW_REMOTE_DOWNGRADE=1`. It always prints the plan (host, current → head, pending revisions) first. `scripts/deploy_local` shows the plan and asks before applying (`--yes` / `-Yes` to skip).

- **"Analyze this page"** (G-120): reads the job ad from the tab the user already has open, so boards that block server-side readers (InfoJobs, StepStone, Indeed…) work.
  - Two ways to start it: the side-panel button, or right-click → "Analyze this job with WorthJob".
  - JSON-LD `JobPosting` data comes first, then the main visible text (≤ 30,000 characters).
  - Permissions: `activeTab` (only the tab where the user invokes WorthJob), `scripting` and `contextMenus`. No content scripts and no other host access.
  - `POST /jobs/analyze` accepts `description_source: "page"`; the report discloses it, and WorthJob never fetches the URL in that case.
  - **LinkedIn is excluded** (its terms prohibit extensions scraping it): refused in the extension and with `400 PAGE_CAPTURE_NOT_ALLOWED` on the server. The user's own pasted text is always allowed.

- **Token optimization:** about 34% fewer Gemini input tokens per analysis on a typical captured page, and more on long pages.
  - The ad text goes in full only to `job_normalization` (≤ 12k chars). `evidence_analysis` gets ≤ 6k and `alignment_signals` ≤ 5k, cut at paragraph or sentence boundaries. `fit_mapping` and `narrative` work from structured data only.
  - Repeated page lines (menus, cookie banners, footers) are dropped.
  - "Analyze this page" sends only the JSON-LD `JobPosting` description when it's complete.
  - Gemini token usage is logged per call. No HTML is ever sent: page text is captured as plain visible text.

- **Plans:** **Free** has 5 analyses per UTC day, and **Plus** is unlimited at €1.99/month, shown for display only (there's no payment yet).
  - `users.plan` (`free` / `plus`) was added in migration `0009`, with a check constraint. Plans are configured in `config_file.json` → `plans`.
  - The limit is enforced in `POST /jobs/analyze` (`429 ANALYZE_QUOTA_EXCEEDED`, with a message mentioning Plus). Deleted reports still count toward the day.
  - `GET /users/me` returns `plan` with `daily_limit`, `used_today`, `remaining_today`, `resets_at` and the upgrade offer.
  - Extension: the side panel shows "3 of 5 free analyses left today · Go unlimited". Settings has a **Your plan** card comparing Free and Plus; **Upgrade to Plus** says payments are coming soon.
  - The old `ANALYZE_DAILY_QUOTA_PER_USER` setting was removed (replaced by the plan limits).

- **Landing page** (`frontend/`, React 19 + Vite 8 + Tailwind 4 + TypeScript, static, for Vercel):
  - Content: the slogan "Jobs worth your while", the three questions, how it works, why WorthJob, pricing (Free / Plus coming soon) and a report preview.
  - The "Add to Chrome" button opens the Chrome Web Store listing once `VITE_CHROME_WEB_STORE_URL` is set; until then it downloads the zip and shows the "Load unpacked" steps.
  - Non-Chromium browsers are redirected to the Chrome download page; phones get a "desktop only" message.
- The backend listens on `$PORT` when the host provides one (Render, Railway).

- **Developer mode (admins only):** a Settings card where admins switch the extension between the **deployed** backend, **local** (`http://localhost:8000`) or a custom URL.
  - Custom URLs are limited to the hosts in the manifest's `host_permissions`.
  - Switching signs you out, because accounts are separate per backend.
  - The card also has *Check connection* (`/health`) and *Open API docs*, and shows the extension version, ID and reachable hosts.
  - The side panel shows a "Developer mode · <url>" badge whenever a non-default backend is active, and the card stays visible then, so you can always switch back.
- Release builds (`npm run package -- --backend <url>`) keep `localhost:8000` and `127.0.0.1:8000` in `host_permissions`, so switching to local works.
- Admin status now follows `ADMIN_EMAILS` on every sign-in, granted or revoked, not only at registration.


- Headings are back in the normal font with regular capitalisation. BBH Bogle (all capitals) is now used only for the app title and score numbers.
- **Side-panel cards were still glued together:** they sit inside `#homeView`, which didn't get the 14px gap. Fixed.
- **Buttons now match:** every button uses the same font, height and alignment, and the brand font is kept for headings only.
- **"Delete my account":**
  - The label now reads "Type DELETE to confirm", with a placeholder and a hint.
  - Any letter case is accepted, autofilled text is cleared, and the button state stays in sync.
  - The button is styled as a danger action.
- **Palette:** the gray surfaces and green actions stay. An **ivory accent** (`--accent: #f4efe1`, `--accent-strong: #fffff0`) is used for headings and titles, score values, links and source chips, focus rings, secondary buttons, the current onboarding step and card edges.
- **Onboarding layout:**
  - Card titles are now larger than the question labels, and labels have space above their inputs.
  - Steps are separated from the header, and the file picker is styled.
  - The salary row is a responsive grid, so the Period field no longer overflows.
  - Buttons keep their size, and "Skip for now" no longer wraps.
- **Brand font BBH Bogle** (SIL OFL 1.1, bundled in `extension/assets/fonts/` with `OFL.txt`) for headings, titles, labels and scores. Body text stays in the system font, because BBH Bogle is a single condensed weight.
- **UI polish (from user testing):**
  - Citations show readable source chips ("job ad", "worldsoftware.com") instead of `[ev_0]`, and the evidence list is now "Sources checked", with "independent source" / "official company source".
  - Feedback form: Yes/No buttons are styled, the "inaccurate" checkbox sits on its own line, and the comment field is full width with a label.
  - Words are no longer broken mid-word (`word-break: break-all` removed).
  - The side panel has consistent spacing and an "or paste a link" divider, and empty status lines no longer leave gaps.
  - "Recent reports" (side panel) and "Your reports" (Settings) can be expanded and collapsed.
- The right-click entry "Analyze this job with WorthJob" was only created on install or update, so it could be missing after Chrome restarted the service worker. It's now registered on every service-worker start (and on `onStartup`), and also appears on links.
- The extract fallback logged nothing when Tavily returned too little text, so InfoJobs looked as if it had never been tried. It now logs why it gave up. The browser-check detection also recognises InfoJobs' Spanish JavaScript-check page.
- **Real CVs failed AI extraction** (`LLM_OUTPUT_INVALID` after the repair attempt): Gemini doesn't receive length limits, so long CVs produced fields over the limits and the whole profile was rejected. LLM output models now **trim** over-long text and lists (`ClampedModel`) while unknown keys, types and protected-characteristic checks stay strict. Validation failures now log field paths and error types only, never values, and a live test with a long two-page CV was added.
- `python main.py` with a global Python crashed with `KeyError: 'asyncio:SelectorEventLoop'` (an older uvicorn). `main.py` now checks the key package versions against `requirements.txt` and stops with instructions to use the project virtualenv.
- Running the local CI scripts **stopped the deployed API**: both compose files shared the project name `backend`, so tearing down the test database also took down the API. The files now use separate project names (`worthjob`, `worthjob-test`).
- **The production image couldn't start:** `httpx` (used by the fetcher, Gemini and Tavily) was only in `requirements-dev.txt`, so the container crashed with `ModuleNotFoundError`. CI only *built* the image. Moved to `requirements.txt`, and CI now runs an **image smoke test** (imports the app inside the built image). Found by the first `deploy_local` run.
- Gemini rejected 4 of 5 response schemas (size constraints, and stripped `title` fields), so calls fell back to schema-less JSON and CV extraction failed. Found by the first live run.

## [0.10.0] - History, feedback, analytics and data deletion (Phase 9)

### Added

- `GET /reports` (paginated history with label and scores) and `DELETE /reports/{id}` (soft delete).
- A **retention purge** at startup and every 6 h: deleted reports after 7 days, failed investigations after 30. Purging cascades to assessments, evidence, feedback and snapshots.
- `POST /reports/{id}/feedback` (PRD §18; upsert per user and report; `feedback_submitted`). New `investigation_feedback` table (migration `0007`, RLS on).
- `POST /analytics/events`: client events `extension_installed`, `report_viewed`, `report_shared`. Works anonymously with a random install id; personal keys are dropped and contact details scrubbed.
- `GET /analytics/admin` (admin only): users, active users, scans, completion rate, CV uploads, onboarding completion, returning users, shares, views, installs and usefulness. Test accounts are excluded by default.
- `DELETE /users/me` with typed confirmation `{"confirm": "DELETE"}`: CV files are deleted from storage first, then everything else cascades.
- Extension:
  - The install event from `background.js`, and `report_viewed` plus a feedback widget on the report.
  - "Recent reports" in the side panel.
  - Full report history with delete, and "Delete my account and data", in Settings.
- `documentation/ANALYTICS.md`.

### Changed

- Version 0.10.0.

## [0.9.0] - Recommendation engine and full report (Phase 8)

### Added

- **Recommendation service** (`recommendation_service.py`, `recommendation-1.0`), the only place the engines meet:
  - Overall score = Trust 40 % + Fit 35 % + Alignment 25 %, rebalanced when Fit or Alignment can't be scored, with confidence lowered one level per missing engine.
  - **Safety gate:** a critical flag or trust < 25 gives Do Not Apply.
  - Caps: a triggered dealbreaker gives at most Low Priority; a high trust concern or low confidence gives at most Proceed With Caution.
  - Gates applied, weights used, key positives and concerns are stored in `analysis.recommendation` and `weights_used`.
- **Full report:**
  - Recommendation `available` when all three engines contribute.
  - Suggested next steps built only from verification steps, possible or unknown dealbreakers, unknown key preferences and unverified must-haves.
  - **Explainability block** (PRD §10.4): attractive / unsuitable / risks / unknowns with evidence and counts by finding type.
- **Optional narrative pass** (`narrative.v1`, off by default): every sentence must cite item ids and may not introduce new numbers; otherwise the template explanation is used.
- Extension:
  - Report: three always-visible score cards, colour-coded label with confidence, expandable explainability sections with evidence links, a disclaimer, keyboard focus styles.
  - Side panel: the result card shows the label, all three scores and the top concern ("Open full report").
- Docs: `user/USER_GUIDE.md` v1, the recommendation decision table, the final pipeline and the final report schema.

### Changed

- Pipeline version `pipeline-1.0`; the interim Trust-only label is replaced by the combined recommendation.
- Version 0.9.0.

## [0.8.0] - Candidate Fit and Personal Alignment engines (Phase 7)

### Added

- **Candidate Fit Engine** (`src/engines/fit_engine.py`, `fit-1.0`):
  - Requirement states: confirmed by CV, confirmed by you, partially met, explicitly lacking, not mentioned (**unverified**, counted at 30 % weight).
  - Must-haves weighted 3, unknown importance 2, nice-to-haves 1; seniority adjustment.
  - The user's "don't have" always wins over the model. Unavailable without a profile; limited for manual-only profiles or when the ad has no requirements.
  - Always states that a high fit score is not a prediction of hiring success.
- **Personal Alignment Engine** (`src/engines/alignment_engine.py`, `alignment-1.0`):
  - Deterministic salary (period normalization, **no currency conversion**), work mode, employment type, location and relocation.
  - Soft dimensions from validated LLM signals: anything without evidence becomes **unknown**, never inferred. Company size and stage are separate.
  - Role intent compares the role with the user's career goals (PRD §7.2).
  - Dealbreakers are triggered, possible, clear or unknown.
  - Score over known dimensions only, weighted by the user's value priorities; confidence is the share of known dimensions.
- Prompts `fit_mapping.v1` and `alignment_signals.v1` (fake-LLM support for offline tests). The engines run on the **snapshots**, never the live profile.
- **Leading-name redaction** before CV analysis (closes G-070); found by the fairness test to need hyphenated-name support.
- The preferences snapshot now includes `career_goals`.
- Migration `0006`: `fit_assessments.requirements`, `alignment_assessments.status` (+ check) and `alignment_assessments.dimensions`.
- Report Fit and Alignment sections with per-requirement states and per-dimension results.
- Extension: matched, unverified and gap chips; an alignment table with explicit "Unknown"; dealbreaker badges.
- `documentation/user/FAQ.md` (draft).

### Changed

- The Trust-only recommendation explains that Fit and Alignment are shown separately until Phase 8 combines them.
- Ruff: E501 is ignored in tests (long fixture lines).
- Version 0.8.0.

## [0.7.0] - Career profile: CV and preferences (Phase 6)

### Added

- **CV upload** (`POST /profile/cv`, multipart):
  - Validates the extension, content type, `%PDF-` magic bytes, size, encryption and page count.
  - Stores the file under a random key in **private storage**: Supabase S3 via `boto3` (path-style), or a local folder for tests and offline use. Replacing a CV deletes the previous file.
- **Background CV parsing:** bounded `pypdf` text extraction → **redaction** of emails, phone numbers, links and addresses → Gemini `cv_extraction.v1` → `CandidateProfile`. Scanned PDFs get a clear message.
- **Candidate profile schema with no protected characteristics** (`extra="forbid"`, explicit protected-key rejection) and the skill states from PRD §6.2 (confirmed / explicitly lacking). User-added and "don't have" skills survive a CV replacement.
- **Questionnaire catalogue** (`questionnaire_catalogue.json`): every option in PRD §8 with stable ids (company size and stage kept separate; salary defaults to EUR annual gross). The `Preferences` model is validated against the catalogue.
- Endpoints:
  - `GET/PUT /profile`, with completeness indicators.
  - `GET /profile/questionnaire`, `PUT /profile/preferences` (`preferences_completed` event emitted once).
  - `GET/DELETE /profile/cv`. Deleting removes the files, the rows and the candidate profile.
- A redacting log filter (emails and phone numbers) on the application logger.
- Storage reachability check at startup.
- Migration `0005`: `cv_documents.parse_error`.
- **Extension:**
  - `onboarding.html`: privacy disclosure, CV upload with parse progress, profile review (skill chips with remove and "don't have", add skill, career goals), multi-step questionnaire (chips, ranked values, salary with currency and period).
  - Settings page: edit links and CV deletion. Side-panel completeness hint; onboarding opens after registration.
  - `api.upload` for multipart requests.
- Docs: `user/PRIVACY_NOTICE.md` (draft for legal review), plus CV lifecycle, profile schemas and endpoints.

### Fixed

- `scripts/export_sql_migrations.ps1` pointed to a mangled path (an escape character instead of `\e`) since Phase 0; found by a repository-wide control-character scan.

### Changed

- New pinned dependencies (each at least 7 days old): `pypdf==7.1.0`, `boto3==1.44.3`, `python-multipart==0.0.33`.
- Version 0.7.0.

## [0.6.0] - Trust Engine (Phase 5)

### Added

- **Trust Engine** (`src/engines/trust_engine.py`, `trust-1.0`):
  - Deterministic scam, ghost-job and transparency scores, and the trust score (`0.5/0.25/0.25`).
  - Detectors for upfront payments, sensitive-data requests, messaging-app or personal-email contact, no-interview hiring, unrealistic pay and contact-domain mismatch.
  - Listing-age, expiry and conflicting-date signals; careers-page and vacancy checks.
  - PRD guardrails G1–G4 encoded and unit-tested.
  - Confidence from evidence coverage, evidence-backed critical flags, and verification steps generated from real risks and unknowns.
- **Interim trust-only recommendation:** safety gate (critical flag or trust < 25 → Do Not Apply); high concern or **low confidence** caps the label at Proceed With Caution.
- `risk_reports` rows persisted. The report's Trust section shows real scores, findings, critical flags and verification steps; the recommendation is `limited` ("Trust-only assessment").
- Extension: Trust sub-scores with plain-language bands, a critical-warning banner, findings grouped by type with evidence links (`[ev_n]`), and "Verify before you apply" steps.
- **Evaluation harness** (`tests/eval`): 12 labelled synthetic ads, run in CI, nightly and in `scripts/ci_local`; agreement 12/12.
- `documentation/SCORING_METHODOLOGY.md` v1 with a worked example.

### Changed

- Configuration `scoring` section (weights, bands, thresholds, points).
- Version 0.6.0.

## [0.5.0] - AI and research providers, evidence store (Phase 4)

### Added

- **Provider layer** (ADR-007, ADR-016):
  - `GeminiProvider` (REST, JSON schema, jittered retries on 429/5xx/timeouts, quota mapping, schema-rejection fallback, one repair attempt for invalid JSON).
  - `TavilyProvider` (REST search, snippets only).
  - Deterministic `FakeLLMProvider` / `FakeResearchProvider`, and a factory driven by `LLM_PROVIDER` / `RESEARCH_PROVIDER`.
- **Versioned prompts** (`src/prompts/job_normalization.v1.md`, `evidence_analysis.v1.md`) with fenced untrusted content and neutralization of fence-tag look-alikes (prompt-injection defence).
- Structured output schemas (`JobNormalization`, `EvidenceAnalysis`); **code-level finding validation**: `verified_fact` needs evidence, and `critical` needs evidence and at least medium confidence.
- **Research service:** bounded query plan (≤ `TAVILY_MAX_QUERIES_PER_INVESTIGATION`), parallel searches, classification (`official_site`, `careers_page`, `job_page`, `search_result`), deduplication, and evidence rows with stable ids `ev_<n>` (`ev_0` = the advertisement).
- **Pipeline:** AI normalization in `extracting`, research in `researching`, evidence analysis in `analyzing`. Provider failures degrade the run instead of failing it (recorded in `analysis.degradations` and disclosed in the report). `prompt_versions` and `engine_versions.llm` / `research` are recorded.
- Report: real `evidence` list, fields from the AI normalization, research-coverage disclosures.
- Migration `0004`: `investigations.analysis`.
- Docs: `AI_PROMPTS.md`, ADR-016; provider and degradation sections in ARCHITECTURE and SECURITY_PRIVACY.

### Changed

- Version 0.5.0.

## [0.4.0] - Safe job retrieval and extraction (Phase 3)

### Added

- **SSRF guard** (`services/retrieval/url_guard.py`):
  - Only http/https, ports 80/443, no credentials, no local hostnames.
  - Every resolved address must be public. IPv4-mapped, IPv4-compatible, 6to4 and NAT64 forms are unwrapped, and mixed DNS answers are rejected.
  - Connections are pinned to the validated IP through a custom httpcore network backend (DNS-rebinding safe), environment proxies are ignored, and Unix sockets are refused.
- **Fetcher** (`services/retrieval/fetcher.py`): manual redirects re-validated per hop, connect/read and total timeouts, streamed 2 MB cap, HTML/text-only content types, no cookies, honest User-Agent, and detection of login walls, 401/403/429 and bot challenges.
- **Deterministic extraction** (`services/job_extraction_service.py`): JSON-LD `JobPosting` (title, organization, location, remote flag, salary, `datePosted`, `validThrough`), meta/OpenGraph, and readable text (scripts, styles, navigation and hidden content removed; 30k cap). Pasted text is supported. Standard library only.
- **Pipeline:** real `fetching` and `extracting` stages; shared jobs are reused when fetched within 24 h; `needs_manual_input` (`RETRIEVAL_BLOCKED`, `RETRIEVAL_NOT_FOUND`, `RETRIEVAL_FAILED`, `TOO_LITTLE_TEXT`); `failed` / `URL_BLOCKED` when the guard blocks at fetch time.
- `POST /jobs/{investigation_id}/manual-input` resumes with a pasted description. `POST /jobs/analyze` rejects obvious SSRF targets with 400 `URL_BLOCKED`.
- Migration `0003`: `investigations.extracted_job` (per-investigation job details used by the report).
- Extension: a manual-input step (textarea with character counter) that resumes polling; the report shows the extracted job details.
- `documentation/GAPS.md`: a living list of known gaps.
- Tests: an SSRF suite (encodings, IPv6 forms, rebinding, redirects to private targets), fetcher limits, extraction fixtures, integration flows; live smoke tests (`pytest -m live`).

### Changed

- Version 0.4.0.

## [0.3.0] - Investigation walking skeleton (Phase 2)

### Added

- `POST /jobs/analyze` (202, per-user rate limit, daily quota `ANALYZE_DAILY_QUOTA_PER_USER`), `GET /jobs/{investigation_id}/status`, `GET /reports/{investigation_id}`. Other users' investigations return 404.
- Job URL normalization (http/https only, no credentials, tracking parameters removed); one shared `jobs` row per normalized URL.
- Candidate-profile and preference snapshots frozen into each investigation.
- In-process investigation runner (semaphore, timeout, safe failure messages) and startup recovery (`failed` / `INTERRUPTED`). Stub pipeline through every PRD §14 stage, each stage in its own DB session.
- Full report contract (PRD §11) with per-section `availability`; placeholder reports are explicit (`is_placeholder`, `not_implemented`, disclosures).
- Migration `0002`: `investigations.manual_job_description` (pasted text stays per investigation, never on the shared job).
- Extension: analyze form, live progress bar, result card, polling with backoff that resumes when the panel is reopened (`lib/poller.js`), `report.html` with safe rendering (`lib/render.js`), `options.html` placeholder, settings link.
- Docs: `EXTENSION.md`; pipeline, state machine and runner sections in `ARCHITECTURE.md`; investigation endpoints in `API.md`.

### Changed

- Version 0.3.0.

## [0.2.0] - Database, authentication and users (Phase 1)

### Added

- ORM models for all 12 MVP tables in the `worthjob` schema, with named CHECK constraints, cascading ownership and JSONB defaults (`backend/src/resources/db/orm/`).
- Alembic revision `0001_initial_schema` with RLS enabled on every table, including `alembic_version`, exported to `migrations/0001_initial_schema.up.sql` / `.down.sql`; synthetic seed `migrations/seeds/0001_dev_test_accounts.sql` (accounts that cannot sign in).
- Argon2id password hashing and HS256 access tokens (`src/utils/security.py`); `UserScopedRepository` enforcing per-user access; analytics service with an event allowlist that never breaks requests.
- `POST /auth/register`, `POST /auth/login` (generic failures, dummy-hash timing, 5-failure/15-minute lockout), `GET /users/me`; `get_db`, `get_current_user`, `require_admin` dependencies; per-user rate-limit key (T5).
- Extension: `lib/auth.js` (token in `chrome.storage.local`, expiry handling), sign-in / create-account / signed-in views, sign-out, automatic sign-out on 401.
- Docs: `DATA_MODEL.md`, `API.md`, `SECURITY_PRIVACY.md`.

### Fixed

- **Rate limits never applied:** `"5/m"`-style limits from the template are not valid for the `limits` library, and slowapi skipped them silently. All limits now use `"minute"`, and a test parses every configured limit.
- Code coverage now traces greenlets (SQLAlchemy async), so database code paths are counted.
- `scripts/ci_local.ps1` could read the developer's real `backend/.env`, because PowerShell deletes variables set to `""`. `ENV_FILE=none` now also disables dotenv loading, and the script uses it.
- The Markdown link checker ignores inline code spans.

### Changed

- CI enforces the 80% coverage gate on the combined unit + integration run; the unit job gives fast feedback without a gate.
- `TEST_ACCOUNT_DOMAINS` defaults to `example.com` (email validation rejects special-use domains such as `.local`).
- Version 0.2.0 (`VERSION`, extension manifest and package).

## [0.1.0] - Foundation (Phase 0)

### Added

- `backend/` (renamed from the Python API template) with typed, validated settings (`settings.py`). It refuses to start on a missing or weak `JWT_SECRET`, a real provider without its key, or placeholder URLs, and never prints values.
- `GET /health` reporting database (Supabase), Redis and version status; CORS limited to configured origins; global error handlers returning `{error_code, message}` without internals.
- Lazy async SQLAlchemy + psycopg engine for Supabase: URLs normalized to `postgresql+psycopg`, `sslmode=require` for remote hosts, `search_path` set to the `worthjob` schema.
- Root `migrations/` folder with the Alembic environment, a deterministic SQL export script (`scripts/export_sql_migrations.py`) and rules for RLS and schema placement.
- Backend test harness: `unit`/`integration`/`eval`/`live` markers, network blocked in unit tests, `.env` never read by tests, 80% coverage gate. 71 unit and 3 integration tests.
- `extension/` (renamed from the side panel template): WorthJob branding and icons, `lib/config.js`, `lib/storage.js`, `lib/api.js`, a connection diagnostic, `node:test` unit tests, a manifest/permission checker and a dependency-free packager.
- CI/CD: `ci-backend`, `ci-extension`, `ci-docs`, `security`, `eval` and `release` workflows; Dependabot with a 7-day cooldown; PR template; pre-commit hooks; `scripts/ci_local` and `scripts/deploy_local` (Windows and Unix).
- Documentation: README, AGENTS.md, ARCHITECTURE, ADR-0001 to ADR-0015, DEVELOPMENT, TESTING, CI_CD, DEPLOYMENT, and the backend, extension and migrations READMEs.

### Changed

- `requirements.txt` re-encoded from UTF-16 to UTF-8, with dependencies updated and pinned (T1).
- Email validation is now standards-based (accepts corporate, university and country domains), and validators no longer log personal data (T3, T4).
- Config and data loaders resolve paths from any working directory (T6). The rate-limit handler uses the standard error shape and doesn't log IP addresses.
- The Docker build context is the repository root; the image includes `migrations/` and `VERSION`, runs as non-root, and excludes `.env` (T12).

### Removed

- Template example routers, models, service, demo data, placeholder config entries, unused RSA utilities and `E_*` variables, template banners, and per-folder ignore files (T7, T8, T10, T13).
