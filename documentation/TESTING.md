# WorthJob — Testing guide

Strategy and gates: plan §4.9. This guide explains how to run and write tests.

## 1. Test layers

| Layer | Location | Marker / runner | Database | Network | In CI |
|---|---|---|---|---|---|
| Backend unit | `backend/tests/unit/` | `pytest -m unit` | none (mocked) | **blocked** (loopback only) | every push/PR (fast, no gate) |
| Backend integration | `backend/tests/integration/` | `pytest -m integration` | throwaway `supabase/postgres` container, migrated with the real Alembic revisions | local only | every push/PR (with unit tests, **coverage gate**) |
| Extension unit | `extension/tests/*.test.mjs` | `npm test` (`node:test`) | — | mocked `fetch` | every push/PR |
| Evaluation | `backend/tests/eval/` (Phase 5) | `pytest -m eval` | — | none (recorded outputs) | nightly / manual |
| Live (optional) | `backend/tests/live/` | `pytest -m live` | none so far | real network (`example.com` fetch, private targets blocked); later Gemini/Tavily | **never** |
| Manual QA | checklist below | — | — | — | before each release tag |

The default `pytest` run is `not live and not eval`, i.e. unit plus integration. Integration tests are skipped automatically when `TEST_DATABASE_URL` is not set.

## 2. Running tests

```bash
cd backend
pytest -m unit                                          # fast, no database

docker compose -f docker-compose.test.yml up -d --wait  # throwaway DB on 127.0.0.1:54329
# PowerShell: $env:TEST_DATABASE_URL="postgresql+psycopg://postgres:worthjob_test@127.0.0.1:54329/postgres"
# bash:       export TEST_DATABASE_URL=postgresql+psycopg://postgres:worthjob_test@127.0.0.1:54329/postgres
pytest -m "unit or integration" --cov                  # what CI gates (80%)
docker compose -f docker-compose.test.yml down          # data lives in tmpfs and is discarded

cd ../extension && npm test
```

Or run everything CI runs: `scripts\ci_local.ps1` / `scripts/ci_local.sh`.

## 3. Safety rules (enforced by `backend/tests/conftest.py`)

- `ENV_FILE=""` (or `ENV_FILE=none`, required in PowerShell, which deletes empty variables): **`backend/.env` is never read**, so tests can't reach your Supabase project or spend API quota.
- `SUPABASE_*`, `GEMINI_*`, `TAVILY_*`, `APIFY_*`, `REDDIT_*`, `DATABASE_URL` and `MIGRATIONS_DATABASE_URL` are removed from the environment. Providers are forced to `fake`, storage to `local`, and Redis is off.
- A random `JWT_SECRET` is generated for each run.
- Tests marked `unit` that try to open a non-loopback socket fail immediately.
- Temporary files go to `backend/.pytest_tmp/` (gitignored).

## 4. Writing tests

- Put `pytestmark = pytest.mark.unit` (or `integration`) at the top of each module.
- Useful fixtures:
  - `client`: TestClient where server errors become 500 responses.
  - `app`: a fresh app.
  - `settings_env(**vars)`: change env vars and rebuild settings for one test.
  - `storage_root`: a temporary private folder.
  - `db_app`: app wired to the test database; integration only.
  - `api` (integration): async HTTP client for an app on the **migrated** test database. The whole schema is rebuilt with `alembic upgrade head` once per session, and every table is truncated after each test (`clean_db`).
  - `run_sql(url, sql)` (integration): run SQL directly, for example to assert stored rows or move a lockout into the past.
- Async tests just use `async def` (`asyncio_mode = auto`). For DB integration tests, use `httpx.AsyncClient(transport=httpx.ASGITransport(app=...))` so the engine and the request share one event loop.
- Fixtures must be **synthetic**: no real CVs, names, emails or phone numbers. Trim saved job-ad HTML to what the test needs.
- Mock external HTTP with `respx` (Phase 3+). Freeze time with `freezegun` for listing-age or token-expiry logic.
- Every bug fix starts with a failing regression test.

## 5. Coverage gates

| Scope | Gate | Enforced |
|---|---|---|
| `backend/src` + `main.py` overall, **unit + integration run** | ≥ 80% | `[tool.coverage.report] fail_under = 80`; greenlets are traced (`concurrency = ["greenlet", "thread"]`) so async SQLAlchemy paths count |
| `services/retrieval/url_guard.py`, `services/engines/`, `recommendation_service.py` | ≥ 90% | Added with those modules (Phases 3, 5, 7, 8) |

Phase 0 baseline: 71 unit tests, 94% coverage; 3 integration tests; 15 extension tests.

Phase 1: 97 unit + 17 integration tests, 96% combined coverage; 21 extension tests.

Phase 2: 125 unit + 28 integration tests, 96.7% combined coverage; 32 extension tests.

Phase 3: 264 backend tests (unit + integration), 96.7% combined coverage, `url_guard.py` 100%; 3 live tests; 32 extension tests. Phase 9: history pagination and ownership, soft delete and purge, failed-investigation retention, feedback upsert, anonymous events with PII scrubbing, admin metrics on seeded data (test accounts excluded, non-admin 403), account deletion (storage and rows removed, other users unaffected), and historical-report immutability (PRD §21.13). 43 extension tests.

Phase 8: recommendation decision table, narrative validation, next steps and explainability unit tests; integration safety-gate and report-contract tests; 42 extension tests.

Phase 7: 435 backend tests (96.7%) and 41 extension tests, including the intent fixture (same CV, two goal sets, management vs hands-on role) and the fairness test (name, age, gender and nationality cues don't change the profile or fit).

Phase 6: 401 backend tests (96.9%) and 40 extension tests. CV tests use real PDFs built by `tests/pdf_factory.py` (text, blank/scanned-like, multi-page, encrypted); storage uses a temporary local folder or a fake S3 client.

Phase 5: Trust Engine unit tests (one per signal and guardrail) and the **eval harness**.

### Eval harness

- Run `cd backend && pytest -m eval -s`. It prints per-fixture scores and the agreement, and runs in `ci-backend`, nightly (`eval.yml`) and in `scripts/ci_local`.
- Fixtures live in `backend/tests/eval/trust_fixtures.json`: synthetic ads with `text`, `normalized`, optional `extracted` dates and `source`, `research` (`official`, `careers`, `coverage`), `analysis` (identity, vacancy), and `expected`.
- **Labelling guide:**
  - Each `expected` key lists the *acceptable* bands or labels (ranges, not single values) for scam, ghost and transparency (low < 35, medium 35–64, high ≥ 65), plus `labels`, `critical` and optionally `confidence`.
  - Label from what a careful human would conclude from the ad and evidence alone, never from the current engine output.
  - Keep every kind represented (legit, scam, ghost, sparse) and use only reserved domains (`*.example`) and invented companies.
  - When a fixture disagrees, decide whether the engine or the label is wrong, and record threshold changes in `SCORING_METHODOLOGY.md`.

Phase 4: 303 backend tests at 97.2% combined coverage. Providers are tested with `respx` (no real API calls); integration tests use the fake providers and cover research and LLM outages and the data-minimization guarantee.

Integration tests replace page retrieval with `FakeFetch` (autouse `fake_fetch` fixture; `fake_fetch.respond(outcome, fixture)`), so they never touch the network. Job-page fixtures are synthetic: `backend/tests/fixtures/jobs/`. Autouse fixtures set the stub stage delay to 0 and give each test a fresh runner; tests call `await get_runner().wait_idle()` before asserting results.

## 6. Manual QA checklist (before tagging a release)

- [ ] `scripts/deploy_local` completes, and `/health` shows `db: ok` against Supabase.
- [ ] The extension loads unpacked without errors (`chrome://extensions`, then check the service worker console).
- [ ] The side panel opens from the toolbar icon. **Connection diagnostics** shows the right server URL and "Connected · database ok".
- [ ] With the API stopped, diagnostics shows "Could not reach the WorthJob server".
- [ ] Create an account in the side panel, close and reopen it (still signed in), sign out, and sign in again.
- [ ] A wrong password shows the generic error; after 5 failures even the right password fails for 15 minutes.
- [ ] Paste a job URL → **Analyze**: the progress bar moves through the stages, then **Open report** shows the placeholder report with its banner.
- [ ] Close the panel during an analysis and reopen it: progress resumes.
- [ ] An invalid URL (for example `ftp://…`) shows an inline error; **Settings** opens the options page.
- [ ] A real job advertisement URL shows the extracted title and company in the report.
- [ ] A page that needs sign-in (or `https://example.com/`) asks for the description; pasting it completes the analysis.
- [ ] `http://localhost:5432/` is rejected immediately with a "private or local network" message.
- [ ] Registering opens onboarding. Upload a text PDF CV and the extracted skills appear; mark one as "don't have", add one, save, then reopen Settings → Edit profile and both changes are still there.
- [ ] Upload a scanned or image PDF and you get the "couldn't read text" message. A `.docx` renamed to `.pdf` is rejected.
- [ ] Skip every questionnaire section, and the side panel still works and shows the completeness hint. Complete the core sections and the hint updates.
- [ ] Settings → Delete my CV removes it; the profile shows "No CV uploaded."
- [ ] No secrets appear in the browser console, API logs or `docker logs`.
- Later phases add steps: login, analyze, report, onboarding, deletion.
