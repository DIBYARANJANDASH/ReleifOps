# Set up and run the demo: database migrations, synthetic data, web build, API and worker.
# Usage: .\scripts\demo.ps1 [-Port 8000] [-UseConfiguredModel] [-VenvDir <folder>]
# Safe to run again: existing demo data is left as it is. Ctrl+C stops the API and the worker.
param(
    [int]$Port = 8000,
    [switch]$UseConfiguredModel,
    [string]$VenvDir = "$env:LOCALAPPDATA\ReliefOps\demo-venv"
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot -Parent

function Invoke-Step([string]$What, [scriptblock]$Command) {
    Write-Host "== $What"
    & $Command
    if ($LASTEXITCODE -ne 0) { throw "$What failed (exit code $LASTEXITCODE)." }
}

foreach ($tool in 'python', 'npm.cmd') {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) { throw "$tool is not on PATH." }
}
# The portable database used in development. Any PostgreSQL + PostGIS works: set RELIEFOPS_DATABASE_URL.
if (Test-Path "$env:LOCALAPPDATA\ReliefOps\pgsql\bin\pg_ctl.exe") { & "$PSScriptRoot\db.ps1" start }

$python = "$VenvDir\Scripts\python.exe"
if (-not (Test-Path $python)) { Invoke-Step 'Create Python environment' { python -m venv $VenvDir } }
# The demo runs without an API key or network calls to a model unless you ask for it.
if (-not $UseConfiguredModel) { $env:RELIEFOPS_LLM_PROVIDER = 'fake' }

Push-Location "$repo\frontend"
try {
    Invoke-Step 'Install web packages' { npm.cmd ci --no-fund --no-audit }
    Invoke-Step 'Build web app' { npm.cmd run build }
} finally { Pop-Location }

$worker = $null
Push-Location "$repo\backend"
try {
    Invoke-Step 'Install backend' { & $python -m pip install --quiet --disable-pip-version-check -e . }
    Invoke-Step 'Migrate database' { & $python -m alembic upgrade head }
    Write-Host '== Demo data (you choose the password the first time)'
    Invoke-Step 'Seed demo data' { & $python -m app.cli seed-demo --skip-if-exists }

    $env:RELIEFOPS_STATIC_DIR = "$repo\frontend\dist"
    $worker = Start-Process $python -ArgumentList '-m', 'app.worker' -PassThru -NoNewWindow
    Write-Host "== Open http://localhost:$Port  (Ctrl+C to stop)"
    & $python -m uvicorn app.main:app --host 127.0.0.1 --port $Port --no-access-log
} finally {
    # /T also stops the child process that the virtual environment's launcher starts.
    if ($worker -and -not $worker.HasExited) { taskkill /T /F /PID $worker.Id | Out-Null }
    Pop-Location
}
