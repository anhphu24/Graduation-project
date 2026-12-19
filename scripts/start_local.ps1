# Start the development API using this checkout and its integration database.
$ErrorActionPreference = 'Stop'
Push-Location (Join-Path $PSScriptRoot '..')
try {
    $python = '.\.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python)) {
        throw 'Project Python not found. Follow the backend README installation instructions.'
    }
    $env:FOOD_RESCUE_DB_TARGET = 'integration_dev'
    $env:FOOD_RESCUE_PG_NAME = 'food_rescue_integration_dev'
    & $python manage.py migrate --plan --check
    if ($LASTEXITCODE -ne 0) {
        throw 'Integration database preflight failed. Check connectivity and review the migration plan before starting Django.'
    }
    & $python manage.py seed_phase2 --status
    if ($LASTEXITCODE -ne 0) { throw 'Demo inventory status check failed.' }
    & $python manage.py runserver 127.0.0.1:8000
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
