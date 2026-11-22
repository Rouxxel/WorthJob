# AGENTS.md — commands and conventions for WorthJob contributors

Read [documentation/IMPLEMENTATION_PLAN.md](documentation/IMPLEMENTATION_PLAN.md) first. Work phase by phase, and a phase is only done when its exit criteria and documentation are met (plan §5.4).

## Commands

All backend commands run from `backend/` with the virtualenv active (`.venv\Scripts\activate` on Windows, `source .venv/bin/activate` on Unix).

| Task | Command |
|---|---|
| Install | `pip install -r requirements-dev.txt` |
| Run API (dev) | `python main.py` (or `start.bat` / `start.sh`) |
| Lint | `ruff check .` · `ruff format --check .` · `pylint main.py src` |
| Format | `ruff format .` |
| Unit tests | `pytest -m unit --cov` (coverage gate 80%) |
| Test database | `docker compose -f docker-compose.test.yml up -d --wait` |
| Integration tests | `TEST_DATABASE_URL=postgresql+psycopg://postgres:worthjob_test@127.0.0.1:54329/postgres pytest -m integration` |
| New migration | `alembic revision --autogenerate --rev-id NNNN -m "<slug>"` |
| Export SQL | `python ../scripts/export_sql_migrations.py` (`--check` to verify) |
| Apply migrations | `alembic upgrade head` (uses `MIGRATIONS_DATABASE_URL`) |
| Extension tests | `cd extension && npm test && npm run check` |
| Package extension | `cd extension && npm run package` |
| All CI checks locally | `scripts/ci_local.ps1` (Windows) · `scripts/ci_local.sh` (Unix) |
| Local deployment | `scripts/deploy_local.ps1` · `scripts/deploy_local.sh` |

On Windows, use `127.0.0.1` rather than `localhost` for local Postgres: `localhost` tries IPv6 first, which hangs for about 2 minutes against Docker.

## Backend conventions

- **Config-driven routers:** each endpoint's prefix, tag, route and rate limit come from `src/core_specs/configuration/config_file.json`, never hard-coded:

  ```python
  _cfg = config_loader["endpoints"]["health_endpoint"]
  router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])

  @router.get(_cfg["endpoint_route"], response_model=HealthResponse, summary="…")
  @SlowLimiter.limit(f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}")
  async def health_endpoint(request: Request) -> HealthResponse: ...
  ```

- **One endpoint per file** under `src/api_endpoints/routers/<group>/`, registered in `main.py:create_app()`.
- **Pydantic model split** in `src/models/`: `*Base` (domain fields) → `*Create` (POST body) → `*Update` (PATCH, all optional) → `*<Entity>` (stored, with `id`) → `*Response` (API output). Every field uses `Field(..., description=...)`.
- **Settings:** secrets and per-machine values come from `get_settings()` (`settings.py`, env / `backend/.env`). Non-secret tunables go in `config_file.json`; static reference data goes in `general_data.json`.
- **Services own persistence and caching.** Routers call services. Use `redis_service.cache_get/cache_set` (optional Redis), never the Redis client directly.
- **Errors:** raise `AppError(status, "STABLE_CODE", "Safe message")`. Responses always look like `{"error_code", "message"}`, with no internals.
- **Logging:** use `log_handler`, never `print`. Never log CV text, emails, phone numbers, tokens, passwords, API keys or IP addresses.
- **File headers:** every Python file starts with the header block (`### @file`, `### @author`, `### @date`) and a module docstring. Functions have docstrings with `Parameters:` / `Returns:`.
- **Database:** tables in the `worthjob` schema with RLS enabled. Every schema change ships as an Alembic revision **plus** exported SQL in the root `migrations/` folder. `.sql` files never go anywhere else ([migrations/README.md](migrations/README.md)).

## Extension conventions

- Vanilla ES modules, no bundler, no npm runtime dependencies. MV3 CSP: no inline scripts or handlers, no remote code.
- `lib/` modules don't call `chrome.*` at import time, so they can be unit tested with `node:test` and `tests/mocks/chrome.js`.
- Render untrusted text with `textContent` only (ADR-011). Permissions are limited to `storage`, `sidePanel`, `activeTab`, `scripting` and `contextMenus` ("Analyze this page" reads only the tab where the user invokes WorthJob). There are no content scripts, and `host_permissions` contains only the backend origin (checked by `npm run check`).
- The extension never holds Supabase, Gemini or Tavily credentials.

## Repository rules

- **No template leftovers:** words like template/example/demo from the original templates must not return (`node scripts/check_no_template_refs.mjs`). Justified exceptions go in `scripts/template_refs_allowlist.txt`.
- **Tests never use real services:** `backend/.env` is ignored in tests (`ENV_FILE=""`), providers are `fake`, and unit tests block network access.
- **Dependencies:** pin exact versions, and only adopt releases at least 7 days old.
- **Docs:** update `CHANGELOG.md`, and the relevant `documentation/*.md`, in the same change.
