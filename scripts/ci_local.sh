#!/bin/bash
# Run the same checks as GitHub Actions CI, locally (documentation/CI_CD.md).
# Usage: scripts/ci_local.sh [--skip-integration] [--skip-docker] [--skip-docs]
# Never reads backend/.env and never touches the Supabase project.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
SKIP_INTEGRATION=0; SKIP_DOCKER=0; SKIP_DOCS=0
for arg in "$@"; do
  case "$arg" in
    --skip-integration) SKIP_INTEGRATION=1 ;;
    --skip-docker) SKIP_DOCKER=1 ;;
    --skip-docs) SKIP_DOCS=1 ;;
    *) echo "Unknown option: $arg"; exit 2 ;;
  esac
done

PY="$ROOT/backend/.venv/bin/python"
[ -x "$PY" ] || PY="$ROOT/backend/.venv/Scripts/python.exe"
[ -x "$PY" ] || { echo "backend/.venv not found. Run backend/start.sh (or see documentation/DEVELOPMENT.md)."; exit 1; }

export ENV_FILE="" APP_ENV=test LLM_PROVIDER=fake RESEARCH_PROVIDER=fake STORAGE_BACKEND=local
JWT_SECRET="$("$PY" -c 'import secrets; print(secrets.token_urlsafe(48))')"
export JWT_SECRET
TEST_URL="postgresql+psycopg://postgres:worthjob_test@127.0.0.1:54329/postgres"

step() { echo; echo "==> $1"; }

step "Backend lint (ruff, pylint)"
(cd backend && "$PY" -m ruff check . && "$PY" -m ruff format --check . && "$PY" -m pylint main.py src)

step "Backend unit tests"
(cd backend && "$PY" -m pytest -m unit -q)

step "Trust Engine evaluation"
(cd backend && "$PY" -m pytest -m eval -q)

if [ "$SKIP_INTEGRATION" -eq 0 ]; then
  step "Start throwaway test database"
  docker compose -f backend/docker-compose.test.yml up -d --wait
  trap 'docker compose -f backend/docker-compose.test.yml down >/dev/null 2>&1 || true' EXIT

  step "Backend unit + integration tests with coverage gate"
  (cd backend && TEST_DATABASE_URL="$TEST_URL" "$PY" -m pytest -m "unit or integration" --cov -q)

  step "Migrations: upgrade / downgrade / upgrade"
  (cd backend && export MIGRATIONS_DATABASE_URL="$TEST_URL" && "$PY" -m alembic upgrade head && "$PY" -m alembic downgrade base && "$PY" -m alembic upgrade head)
fi

step "Exported SQL matches revisions; SQL only in migrations/"
"$PY" scripts/export_sql_migrations.py --check
outside="$(git ls-files '*.sql' | grep -v '^migrations/' || true)"
[ -z "$outside" ] || { echo "SQL files outside migrations/: $outside"; exit 1; }

step "Control characters in text files"
node scripts/check_control_chars.mjs

step "Template leftovers (§4.10)"
node scripts/check_no_template_refs.mjs

step "Extension: manifest checks + unit tests"
(cd extension && npm run -s check && npm test --silent)

if [ "$SKIP_DOCS" -eq 0 ]; then
  step "Docs: Markdown lint + links"
  npx --yes markdownlint-cli2@0.24.1 "**/*.md"
  node scripts/check_md_links.mjs
fi

if [ "$SKIP_DOCKER" -eq 0 ]; then
  step "Docker build (production image)"
  docker build -q -f backend/DOCKERFILE -t worthjob-api:ci-local . >/dev/null
  step "Docker image smoke test (app imports with runtime dependencies only)"
  docker run --rm --entrypoint python -e ENV_FILE=none -e APP_ENV=test -e LLM_PROVIDER=fake -e RESEARCH_PROVIDER=fake -e STORAGE_BACKEND=local -e REDIS_ENABLED=false -e "JWT_SECRET=$("$PY" -c 'import secrets; print(secrets.token_urlsafe(48))')" worthjob-api:ci-local -c "import main"
  found="$(docker run --rm --user root --entrypoint sh worthjob-api:ci-local -c 'find / -xdev -name ".env" -not -path "/proc/*" 2>/dev/null; true')"
  [ -z "$found" ] || { echo "Found .env in image: $found"; exit 1; }
fi

echo; echo "All local CI checks passed."
