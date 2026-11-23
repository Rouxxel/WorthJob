# WorthJob — Development guide

## 1. Prerequisites

| Tool | Version | Used for |
|---|---|---|
| Python | 3.12 | Backend |
| Node.js | 22 (≥ 22.2) | Extension tests, packaging, repository checks |
| Docker Desktop | recent | Test database, local deployment, image build |
| Google Chrome | recent | Extension (Manifest V3 side panel) |
| Git | recent | — |

## 2. Backend setup

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate            # Windows PowerShell/cmd
source .venv/bin/activate         # Unix / Git Bash: source .venv/Scripts/activate
pip install -r requirements-dev.txt
copy .env.example .env            # Unix: cp .env.example .env
```

Or run `start.bat` / `start.sh`, which do the same and then start the server.

### 2.1 Fill in `backend/.env`

`backend/.env` is gitignored. Never commit it, and never paste its values into chats or issues.

| Variable | Required now? | Where to get it |
|---|---|---|
| `JWT_SECRET` | **Yes** | `python -c "import secrets; print(secrets.token_urlsafe(64))"`. At least 43 characters; UUIDs are rejected. Not the Supabase JWT secret. |
| `JWT_ALGORITHM` | Keep `HS256` | — |
| `SUPABASE_PROJECT_REF` | Yes | The `<ref>` in `https://<ref>.supabase.co` |
| `DATABASE_URL` | Yes (for `db: ok`) | Supabase → **Connect** → **Session pooler** (host like `aws-0-eu-west-1.pooler.supabase.com`, user `postgres.<ref>`) |
| `MIGRATIONS_DATABASE_URL` | Yes, from Phase 1 | Supabase → **Connect** → **Direct connection** (`db.<ref>.supabase.co`; needs IPv6), or the session pooler string on IPv4-only networks |
| `LLM_PROVIDER` / `GEMINI_API_KEY` / `GEMINI_MODEL` | Optional (Phase 4+) | Google AI Studio. `fake` works fully offline; set `gemini` plus a key and a valid model id for real analysis |
| `RESEARCH_PROVIDER` / `TAVILY_API_KEY` | Optional (Phase 4+) | Tavily dashboard. `fake` returns synthetic `*.example` results |
| `STORAGE_BACKEND` / `LOCAL_STORAGE_ROOT` / `SUPABASE_STORAGE_S3_*` | Phase 6 | `local` (default) keeps CVs in `backend/data/storage/` (gitignored, excluded from Docker images). `supabase` needs the private `cv-documents` bucket and S3 keys from Storage → S3 configuration; the API logs at startup whether storage is reachable |
| `SUPABASE_STORAGE_S3_*` | From Phase 6 | Supabase → Storage → S3 configuration |
| `ALLOWED_ORIGINS` | Yes | Add `chrome-extension://<your extension id>` (from `chrome://extensions`) |
| `MCP_ENABLED` | No (default `false`) | Serve the MCP server at `/mcp` ([MCP_IMPLEMENTATION_PLAN.md](MCP_IMPLEMENTATION_PLAN.md)) |
| `INVESTIGATION_QUEUE` | No (default `memory`) | `postgres` uses the durable queue (`investigation_jobs`, migration 0012): investigations survive restarts and can run in separate workers |
| `RUN_MODE` | No (default `all`) | With the Postgres queue: `all` runs investigations in the API process too; `api` only queues them; run `python worker.py` for the workers |
| `MCP_OAUTH_ENABLED` | No (default `false`) | Accept Supabase OAuth tokens on `/mcp` and publish Protected Resource Metadata (ADR-0026) |
| `SUPABASE_AUTH_URL` | No | Supabase Auth issuer; defaults to `https://<SUPABASE_PROJECT_REF>.supabase.co/auth/v1` |
| `API_KEY_PEPPER` | For API keys; required when MCP is enabled in production | Random secret of at least 43 characters for hashing API keys. **Changing it invalidates every API key.** Generate with `python -c "import secrets; print(secrets.token_urlsafe(64))"` |
| `PUBLIC_BASE_URL` | When MCP is enabled in production | Public URL of the API, for example `https://worthjob.onrender.com`. Requests to `/mcp` with any other host get `421` |

Connection strings can be pasted as `postgresql://…`; the API converts them to `postgresql+psycopg://`, and adds `sslmode=require` for Supabase hosts. Percent-encode special characters in the password (`@` → `%40`, `#` → `%23`, `&` → `%26`).

**Not needed:** Supabase publishable/anon key, service_role/secret key, Supabase JWT secret.

If the configuration is invalid, the API refuses to start and lists the variable names (never the values), for example:

```
SettingsError: Invalid configuration: JWT_SECRET must be a random secret of at least 43 characters (not a UUID) ...
```

### 2.2 Run the API

```bash
python main.py                                         # uses config_file.json (port 8000)
uvicorn main:app --reload --loop asyncio:SelectorEventLoop   # hot reload
```

- Health: <http://127.0.0.1:8000/health>. `db: ok` means Supabase is reachable; `not_configured` means `DATABASE_URL` is empty.
- API docs: <http://127.0.0.1:8000/docs>

On Windows, always pass `--loop asyncio:SelectorEventLoop` to uvicorn (psycopg's async mode can't use the default Proactor loop). `main.py` and the start scripts already do this.

## 3. Extension setup

1. `chrome://extensions` → enable **Developer mode** → **Load unpacked** → select the `extension/` folder.
2. Copy the extension ID into `ALLOWED_ORIGINS` in `backend/.env` (`chrome-extension://<id>`) and restart the API.
3. Click the WorthJob toolbar icon to open the side panel → **Connection diagnostics** → **Check connection**.

To point the extension at another backend without rebuilding, open the side panel DevTools (right-click → Inspect) and run:

```js
chrome.storage.local.set({ backendBaseUrl: 'http://127.0.0.1:8000' })
```

## 4. Everyday commands

See [AGENTS.md](../AGENTS.md#commands) for the full table. The most common ones:

```bash
# backend/
ruff check . && ruff format --check . && pylint main.py src
pytest -m unit
docker compose -f docker-compose.test.yml up -d --wait
set TEST_DATABASE_URL=postgresql+psycopg://postgres:worthjob_test@127.0.0.1:54329/postgres   # PowerShell: $env:TEST_DATABASE_URL="..."
pytest -m "unit or integration" --cov

# extension/
npm test && npm run check

# repository root
scripts\ci_local.ps1            # or scripts/ci_local.sh — everything CI runs
```

Install the pre-commit hooks once: `backend\.venv\Scripts\pre-commit install`.

## 5. Database and migrations

The database is the Supabase project, and all SQL lives in the root `migrations/` folder. The workflow is in [migrations/README.md](../migrations/README.md). In short:

```bash
cd backend
alembic upgrade head            # applies 0001_initial_schema (and later revisions) to MIGRATIONS_DATABASE_URL
alembic revision --autogenerate --rev-id 0002 -m "<slug>"   # next schema change
python ../scripts/export_sql_migrations.py
```

## 6. Configuration files

| File | Edit when |
|---|---|
| `backend/.env.example` | Adding an environment variable (document it here as well) |
| `backend/src/core_specs/configuration/config_file.json` | Adding an endpoint (prefix, tag, route, rate limit) or a tunable |
| `backend/src/core_specs/data/general_data.json` | Static reference data |
| `VERSION` | Releasing (also update `extension/manifest.json` and `extension/package.json`; CI checks they match) |

## 7. Troubleshooting

| Symptom | Fix |
|---|---|
| `SettingsError: … JWT_SECRET …` | Generate a proper secret (section 2.1) |
| `… still contains a <placeholder>` | Replace `<ref>`, `<db-password>` and `<pooler-host>` in the URLs |
| `/health` shows `db: unavailable` | Check the password and host. From Docker or IPv4-only networks, use the **session pooler** string, not `db.<ref>.supabase.co`. |
| Local Postgres connections take about 2 minutes on Windows | Use `127.0.0.1` instead of `localhost` |
| `Psycopg cannot use the 'ProactorEventLoop'` | Run uvicorn with `--loop asyncio:SelectorEventLoop` |
| Sign-in always says "Invalid email or password" | The account may be locked for 15 minutes after 5 failures; seed accounts can never sign in (register your own) |
| Extension can't reach the API | Is the API running? Is the backend URL right (diagnostics shows it)? Does `host_permissions` match? |
