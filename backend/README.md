# WorthJob API (backend)

FastAPI service behind the WorthJob Chrome extension. It handles authentication, investigation orchestration, the Trust / Candidate Fit / Personal Alignment engines, and reports. Data lives in **Supabase** (PostgreSQL schema `worthjob`; CVs in a private Storage bucket from Phase 6).

> Phases 0–2: settings, health check, error model, CORS, rate limiting, the database schema, accounts, and investigations (analyze → background pipeline → status → placeholder report). Retrieval, engines, profile and CV arrive in Phases 3–9 ([plan](../documentation/IMPLEMENTATION_PLAN.md)).

## Quick start

```bash
python -m venv .venv
.venv\Scripts\activate                     # Unix: source .venv/bin/activate
pip install -r requirements-dev.txt
copy .env.example .env                     # Unix: cp .env.example .env, then fill it in
python main.py                             # http://127.0.0.1:8000/health · /docs
```

`start.bat` / `start.sh` do the same interactively. Full setup, including which Supabase strings go where: [DEVELOPMENT.md](../documentation/DEVELOPMENT.md).

## Structure

```
backend/
├── main.py                        create_app(): settings, CORS, limiter, error handlers, routers, lifespan
├── alembic.ini                    points to ../migrations/alembic (all SQL lives in the root migrations/ folder)
├── requirements.txt / -dev.txt    pinned dependencies (UTF-8)
├── pyproject.toml                 pytest markers, coverage gate, ruff config
├── DOCKERFILE                     multi-stage, non-root; build context = repository root
├── docker-compose.yml             local API container (+ optional Redis profile)
├── docker-compose.test.yml        throwaway Postgres for integration tests (127.0.0.1:54329)
├── src/
│   ├── api_endpoints/             root_endpoint.py, health_endpoint.py, routers/<group>/<endpoint>.py
│   ├── core_specs/configuration/  config_file.json + config_loader.py, settings.py (env + secrets)
│   ├── core_specs/data/           general_data.json + data_loader.py
│   ├── api_endpoints/routers/     auth/register.py, auth/login.py, users/get_me.py; dependencies.py
│   ├── models/                    Pydantic schemas (user_models, auth_models)
│   ├── services/                  auth, analytics, investigation (service, runner, pipeline), report, retrieval/
│   ├── resources/db/              engine.py, base.py, orm/ (tables), repositories/ (user-scoped access)
│   ├── resources/cache/           optional Redis client and cache helpers
│   └── utils/                     custom_logger, limiter (+ per-user key), request_limiter, errors, security, validators, secure_file_io
└── tests/                         unit/ (no network, no DB) · integration/ (test DB)
```

## Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/` | Liveness message |
| `GET` | `/health` | `{status, db, redis, version}`; `db` is `ok` / `unavailable` / `not_configured` |
| `POST` | `/auth/register` | Create an account, returns an access token |
| `POST` | `/auth/login` | Sign in, returns an access token |
| `GET` | `/users/me` | Current user and onboarding state (Bearer token) |
| `POST` | `/jobs/analyze` | Start an investigation (202) |
| `GET` | `/jobs/{investigation_id}/status` | Poll progress |
| `POST` | `/jobs/{investigation_id}/manual-input` | Paste the description when the page can't be read |
| `GET` | `/reports/{investigation_id}` | Report (placeholder until the engines exist) |
| `GET` | `/docs`, `/redoc`, `/openapi.json` | Interactive API documentation |

Full reference: [API.md](../documentation/API.md).

All errors use `{"error_code": "...", "message": "..."}`.

## Conventions

These are documented in [AGENTS.md](../AGENTS.md#backend-conventions): config-driven routers, one endpoint per file, the Pydantic model split, settings via `get_settings()`, services own persistence, `AppError` for errors, no personal data in logs, header docstrings, and tables in `worthjob` with RLS.

## Testing and linting

```bash
ruff check . && ruff format --check . && pylint main.py src
pytest -m unit --cov
docker compose -f docker-compose.test.yml up -d --wait
# PowerShell: $env:TEST_DATABASE_URL="postgresql+psycopg://postgres:worthjob_test@127.0.0.1:54329/postgres"
pytest -m integration
```

Tests never read `.env` and never touch Supabase or paid APIs. See [TESTING.md](../documentation/TESTING.md).

## Docker

```bash
# from the repository root
docker build -f backend/DOCKERFILE -t worthjob-api .
docker compose -f backend/docker-compose.yml up -d --build
```

The image contains `backend/`, `migrations/` and `VERSION`, never `.env`. For a full local deployment, including migrations, use `scripts/deploy_local` ([DEPLOYMENT.md](../documentation/DEPLOYMENT.md)).
