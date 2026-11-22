# Changelog

All notable changes to WorthJob are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow the root `VERSION` file.

## [Unreleased]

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
