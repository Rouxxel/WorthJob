# Export Alembic revisions to migrations/NNNN_<slug>.up.sql / .down.sql (see migrations/README.md)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Py = Join-Path $Root "backend\.venv\Scripts\python.exe"
if (-not (Test-Path $Py)) { $Py = "python" }
& $Py (Join-Path $Root "scripts/export_sql_migrations.py") @args
exit $LASTEXITCODE
