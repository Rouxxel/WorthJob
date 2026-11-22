#!/bin/bash
# Local deployment (CD target, ADR-012): build and start the API in Docker, connected to the
# Supabase project configured in backend/.env, apply migrations, optionally seed, check health.
# Usage: scripts/deploy_local.sh [--seed] [--no-migrate] [--yes]
# Migrations: the plan (target host, current -> head, pending revisions) is shown and you're
# asked before anything is applied; --yes skips the question (for scripted upgrades).
# Secret values from backend/.env are never printed.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
SEED=0; MIGRATE=1; YES=0
for arg in "$@"; do
  case "$arg" in
    --seed) SEED=1 ;;
    --no-migrate) MIGRATE=0 ;;
    --yes) YES=1 ;;
    *) echo "Unknown option: $arg"; exit 2 ;;
  esac
done
COMPOSE=(docker compose -f backend/docker-compose.yml)
ENV_FILE_PATH="backend/.env"

echo "==> Checking backend/.env"
[ -f "$ENV_FILE_PATH" ] || { echo "Missing backend/.env. Copy backend/.env.example and fill it in (documentation/DEPLOYMENT.md)."; exit 1; }
for var in JWT_SECRET DATABASE_URL; do
  grep -qE "^${var}=.+" "$ENV_FILE_PATH" || { echo "$var is empty in backend/.env"; exit 1; }
done
if grep -qE '^(DATABASE_URL|MIGRATIONS_DATABASE_URL)=.*<' "$ENV_FILE_PATH"; then
  echo "DATABASE_URL / MIGRATIONS_DATABASE_URL still contain a <placeholder>"; exit 1
fi

echo "==> Building and starting the API container"
"${COMPOSE[@]}" up -d --build api

if [ "$MIGRATE" -eq 1 ]; then
  echo "==> Migration plan"
  plan="$("${COMPOSE[@]}" exec -T api alembic upgrade head 2>&1 || true)"
  echo "$plan" | grep -E '^\[migrations\]|Refusing' || echo "$plan" | tail -5
  host="$(echo "$plan" | grep -oE 'WORTHJOB_MIGRATE_TARGET=[^ ,]+' | head -1 | cut -d= -f2 || true)"
  if [ -n "$host" ]; then
    answer="n"
    if [ "$YES" -eq 1 ]; then answer="y"; else read -r -p "Apply the pending migrations to $host? [y/N] " answer; fi
    if [[ "$answer" =~ ^[yY]$ ]]; then
      "${COMPOSE[@]}" exec -T -e WORTHJOB_MIGRATE_TARGET="$host" api alembic upgrade head
    else
      echo "==> Migrations skipped; the API may fail until the schema is up to date."
    fi
  fi
fi

if [ "$SEED" -eq 1 ]; then
  shopt -s nullglob
  seeds=(migrations/seeds/*.sql)
  if [ ${#seeds[@]} -eq 0 ]; then
    echo "==> No seed files in migrations/seeds/ yet"
  fi
  for f in $(printf '%s\n' "${seeds[@]}" | sort); do
    echo "==> Seeding $f"
    "${COMPOSE[@]}" exec -T api python -c "import sys, psycopg; from src.core_specs.configuration.settings import get_settings; url = get_settings().sqlalchemy_migrations_url.replace('postgresql+psycopg', 'postgresql', 1); conn = psycopg.connect(url); conn.execute(sys.stdin.read()); conn.commit()" < "$f"
  done
fi

PORT="$(grep -E '^SERVER_PORT=' "$ENV_FILE_PATH" | cut -d= -f2 || true)"
PORT="${PORT:-8000}"
echo "==> Waiting for http://127.0.0.1:${PORT}/health"
for _ in $(seq 1 30); do
  if body="$(curl -fsS "http://127.0.0.1:${PORT}/health" 2>/dev/null)"; then
    echo "$body"
    case "$body" in *'"db":"ok"'*) ;; *) echo "WARNING: the API is up but the database is not reachable (check DATABASE_URL)";; esac
    echo
    echo "API ready. Load the extension: chrome://extensions -> Developer mode -> Load unpacked -> extension/"
    echo "Then add its ID to ALLOWED_ORIGINS in backend/.env and re-run this script."
    exit 0
  fi
  sleep 2
done
echo "The API did not become healthy. Logs:"; "${COMPOSE[@]}" logs --tail 50 api; exit 1
