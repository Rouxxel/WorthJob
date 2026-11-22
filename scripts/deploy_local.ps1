# Local deployment (CD target, ADR-012): build and start the API in Docker, connected to the
# Supabase project configured in backend\.env, apply migrations, optionally seed, check health.
# Usage: scripts\deploy_local.ps1 [-Seed] [-NoMigrate]
# Secret values from backend\.env are never printed.
param([switch]$Seed, [switch]$NoMigrate, [switch]$Yes)
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$EnvFile = "backend\.env"
$Compose = @("compose", "-f", "backend/docker-compose.yml")
function Run([scriptblock]$Block) { & $Block; if ($LASTEXITCODE -ne 0) { throw "Command failed (exit $LASTEXITCODE)" } }

Write-Host "==> Checking backend\.env"
if (-not (Test-Path $EnvFile)) { throw "Missing backend\.env. Copy backend\.env.example and fill it in (documentation\DEPLOYMENT.md)." }
$lines = Get-Content $EnvFile
foreach ($var in "JWT_SECRET", "DATABASE_URL") {
    if (-not ($lines | Where-Object { $_ -match "^$var=.+" })) { throw "$var is empty in backend\.env" }
}
if ($lines | Where-Object { $_ -match "^(DATABASE_URL|MIGRATIONS_DATABASE_URL)=.*<" }) {
    throw "DATABASE_URL / MIGRATIONS_DATABASE_URL still contain a <placeholder>"
}

Write-Host "==> Building and starting the API container"
Run { docker @Compose up -d --build api }

if (-not $NoMigrate) {
    # The migration guard prints the plan (target host, current -> head, pending revisions)
    # and refuses remote changes until confirmed; -Yes skips the question.
    Write-Host "==> Migration plan"
    $plan = (docker @Compose exec -T api alembic upgrade head 2>&1 | Out-String)
    $plan -split "`n" | Where-Object { $_ -match '^\[migrations\]|Refusing' } | ForEach-Object { Write-Host $_ }
    $match = [regex]::Match($plan, 'WORTHJOB_MIGRATE_TARGET=([^\s,]+)')
    if ($match.Success) {
        $target = $match.Groups[1].Value
        $answer = if ($Yes) { 'y' } else { Read-Host "Apply the pending migrations to $target? [y/N]" }
        if ($answer -match '^[yY]$') {
            Run { docker @Compose exec -T -e "WORTHJOB_MIGRATE_TARGET=$target" api alembic upgrade head }
        } else {
            Write-Host "==> Migrations skipped; the API may fail until the schema is up to date."
        }
    }
}

if ($Seed) {
    $seeds = Get-ChildItem "migrations\seeds\*.sql" -ErrorAction SilentlyContinue | Sort-Object Name
    if (-not $seeds) { Write-Host "==> No seed files in migrations\seeds\ yet" }
    $py = "import sys, psycopg; from src.core_specs.configuration.settings import get_settings; url = get_settings().sqlalchemy_migrations_url.replace('postgresql+psycopg', 'postgresql', 1); conn = psycopg.connect(url); conn.execute(sys.stdin.read()); conn.commit()"
    foreach ($file in $seeds) {
        Write-Host "==> Seeding $($file.Name)"
        Get-Content $file.FullName -Raw | docker @Compose exec -T api python -c $py
        if ($LASTEXITCODE -ne 0) { throw "Seeding $($file.Name) failed" }
    }
}

$portLine = $lines | Where-Object { $_ -match "^SERVER_PORT=\d+" } | Select-Object -First 1
$port = if ($portLine) { $portLine.Split("=")[1] } else { "8000" }
Write-Host "==> Waiting for http://127.0.0.1:$port/health"
for ($i = 0; $i -lt 30; $i++) {
    try {
        $health = Invoke-RestMethod -Uri "http://127.0.0.1:$port/health" -TimeoutSec 5
        $health | ConvertTo-Json -Compress | Write-Host
        if ($health.db -ne "ok") { Write-Warning "The API is up but the database is not reachable (check DATABASE_URL)" }
        Write-Host ""
        Write-Host "API ready. Load the extension: chrome://extensions -> Developer mode -> Load unpacked -> extension\"
        Write-Host "Then add its ID to ALLOWED_ORIGINS in backend\.env and re-run this script."
        exit 0
    } catch { Start-Sleep -Seconds 2 }
}
Write-Host "The API did not become healthy. Logs:"
docker @Compose logs --tail 50 api
exit 1
