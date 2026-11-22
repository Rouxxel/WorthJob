#!/bin/bash
# Export Alembic revisions to migrations/NNNN_<slug>.up.sql / .down.sql (see migrations/README.md)
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="$ROOT/backend/.venv/bin/python"
[ -x "$PY" ] || PY="$ROOT/backend/.venv/Scripts/python.exe"
[ -x "$PY" ] || PY=python3
exec "$PY" "$ROOT/scripts/export_sql_migrations.py" "$@"
