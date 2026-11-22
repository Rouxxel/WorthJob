# WorthJob — Testing guide

Strategy and gates: plan §4.9. This guide explains how to run and write tests.

## 1. Test layers

| Layer | Location | Marker / runner | Database | Network | In CI |
|---|---|---|---|---|---|
| Backend unit | `backend/tests/unit/` | `pytest -m unit` | none (mocked) | **blocked** (loopback only) | every push/PR |
| Backend integration | `backend/tests/integration/` | `pytest -m integration` | throwaway `supabase/postgres` container | local only | every push/PR |
| Extension unit | `extension/tests/*.test.mjs` | `npm test` (`node:test`) | — | mocked `fetch` | every push/PR |
| Evaluation | `backend/tests/eval/` (Phase 5) | `pytest -m eval` | — | none (recorded outputs) | nightly / manual |
| Live (optional) | `backend/tests/live/` | `pytest -m live` | your Supabase project | real Gemini/Tavily | **never** |
| Manual QA | checklist below | — | — | — | before each release tag |

The default `pytest` run is `not live and not eval`, i.e. unit plus integration. Integration tests are skipped automatically when `TEST_DATABASE_URL` is not set.

## 2. Running tests

```bash
cd backend
pytest -m unit --cov                                    # coverage gate: 80% overall

docker compose -f docker-compose.test.yml up -d --wait  # throwaway DB on 127.0.0.1:54329
# PowerShell: $env:TEST_DATABASE_URL="postgresql+psycopg://postgres:worthjob_test@127.0.0.1:54329/postgres"
# bash:       export TEST_DATABASE_URL=postgresql+psycopg://postgres:worthjob_test@127.0.0.1:54329/postgres
pytest -m integration
docker compose -f docker-compose.test.yml down          # data lives in tmpfs and is discarded

cd ../extension && npm test
```

Or run everything CI runs: `scripts\ci_local.ps1` / `scripts/ci_local.sh`.

## 3. Safety rules (enforced by `backend/tests/conftest.py`)

- `ENV_FILE=""`: **`backend/.env` is never read**, so tests can't reach your Supabase project or spend API quota.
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
- Async tests just use `async def` (`asyncio_mode = auto`). For DB integration tests, use `httpx.AsyncClient(transport=httpx.ASGITransport(app=...))` so the engine and the request share one event loop.
- Fixtures must be **synthetic**: no real CVs, names, emails or phone numbers. Trim saved job-ad HTML to what the test needs.
- Mock external HTTP with `respx` (Phase 3+). Freeze time with `freezegun` for listing-age or token-expiry logic.
- Every bug fix starts with a failing regression test.

## 5. Coverage gates

| Scope | Gate | Enforced |
|---|---|---|
| `backend/src` + `main.py` overall | ≥ 80% | `[tool.coverage.report] fail_under = 80` |
| `services/retrieval/url_guard.py`, `services/engines/`, `recommendation_service.py` | ≥ 90% | Added with those modules (Phases 3, 5, 7, 8) |

Phase 0 baseline: 71 unit tests, 94% coverage; 3 integration tests; 15 extension tests.

## 6. Manual QA checklist (before tagging a release)

- [ ] `scripts/deploy_local` completes, and `/health` shows `db: ok` against Supabase.
- [ ] The extension loads unpacked without errors (`chrome://extensions`, then check the service worker console).
- [ ] The side panel opens from the toolbar icon. **Connection diagnostics** shows the right server URL and "Connected · database ok".
- [ ] With the API stopped, diagnostics shows "Could not reach the WorthJob server".
- [ ] No secrets appear in the browser console, API logs or `docker logs`.
- Later phases add steps: login, analyze, report, onboarding, deletion.
