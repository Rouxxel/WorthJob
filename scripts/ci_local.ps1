# Run the same checks as GitHub Actions CI, locally (documentation/CI_CD.md).
# Usage: scripts\ci_local.ps1 [-SkipIntegration] [-SkipDocker] [-SkipDocs]
# Never reads backend\.env and never touches the Supabase project.
param([switch]$SkipIntegration, [switch]$SkipDocker, [switch]$SkipDocs)
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Py = Join-Path $Root "backend\.venv\Scripts\python.exe"
if (-not (Test-Path $Py)) { throw "backend\.venv not found. Run backend\start.bat (or see documentation\DEVELOPMENT.md)." }

# PowerShell deletes variables set to "", so use the explicit "none" sentinel
$env:ENV_FILE = "none"; $env:APP_ENV = "test"; $env:LLM_PROVIDER = "fake"
$env:RESEARCH_PROVIDER = "fake"; $env:STORAGE_BACKEND = "local"
$env:JWT_SECRET = & $Py -c "import secrets; print(secrets.token_urlsafe(48))"
$TestUrl = "postgresql+psycopg://postgres:worthjob_test@127.0.0.1:54329/postgres"

function Step($Name) { Write-Host ""; Write-Host "==> $Name" -ForegroundColor Cyan }
function Run([scriptblock]$Block) { & $Block; if ($LASTEXITCODE -ne 0) { throw "Step failed (exit $LASTEXITCODE)" } }

try {
    Step "Backend lint (ruff, pylint)"
    Push-Location backend
    Run { & $Py -m ruff check . }
    Run { & $Py -m ruff format --check . }
    Run { & $Py -m pylint main.py src }

    Step "Backend unit tests"
    Run { & $Py -m pytest -m unit -q }

    Step "Trust Engine evaluation"
    Run { & $Py -m pytest -m eval -q }
    Pop-Location

    if (-not $SkipIntegration) {
        Step "Start throwaway test database"
        Run { docker compose -f backend/docker-compose.test.yml up -d --wait }
        Push-Location backend
        Step "Backend unit + integration tests with coverage gate"
        $env:TEST_DATABASE_URL = $TestUrl
        Run { & $Py -m pytest -m "unit or integration" --cov -q }
        Step "Migrations: upgrade / downgrade / upgrade"
        $env:MIGRATIONS_DATABASE_URL = $TestUrl
        Run { & $Py -m alembic upgrade head }
        Run { & $Py -m alembic downgrade base }
        Run { & $Py -m alembic upgrade head }
        Pop-Location
    }

    Step "Exported SQL matches revisions; SQL only in migrations/"
    Run { & $Py scripts/export_sql_migrations.py --check }
    $outside = git ls-files "*.sql" | Where-Object { $_ -notmatch "^migrations/" }
    if ($outside) { throw "SQL files outside migrations/: $outside" }

    Step "Control characters in text files"
    Run { node scripts/check_control_chars.mjs }

    Step "Template leftovers (plan section 4.10)"
    Run { node scripts/check_no_template_refs.mjs }

    Step "Extension: manifest checks + unit tests"
    Push-Location extension
    Run { npm run -s check }
    Run { npm test --silent }
    Pop-Location

    if (-not $SkipDocs) {
        Step "Docs: Markdown lint + links"
        Run { npx --yes markdownlint-cli2@0.24.1 "**/*.md" }
        Run { node scripts/check_md_links.mjs }
    }

    if (-not $SkipDocker) {
        Step "Docker build (production image)"
        Run { docker build -q -f backend/DOCKERFILE -t worthjob-api:ci-local . | Out-Null }
        Step "Docker image smoke test (app imports with runtime dependencies only)"
        $smokeSecret = & $Py -c "import secrets; print(secrets.token_urlsafe(48))"
        Run { docker run --rm --entrypoint python -e ENV_FILE=none -e APP_ENV=test -e LLM_PROVIDER=fake -e RESEARCH_PROVIDER=fake -e STORAGE_BACKEND=local -e REDIS_ENABLED=false -e "JWT_SECRET=$smokeSecret" worthjob-api:ci-local -c "import main" }
        $found = docker run --rm --user root --entrypoint sh worthjob-api:ci-local -c 'find / -xdev -name ".env" -not -path "/proc/*" 2>/dev/null; true'
        if ($found) { throw "Found .env in image: $found" }
    }

    Write-Host ""; Write-Host "All local CI checks passed." -ForegroundColor Green
}
finally {
    Set-Location $Root
    $ErrorActionPreference = "Continue"
    if (-not $SkipIntegration) { cmd /c "docker compose -f backend/docker-compose.test.yml down >nul 2>&1" }
    Remove-Item Env:TEST_DATABASE_URL, Env:MIGRATIONS_DATABASE_URL -ErrorAction SilentlyContinue
}
