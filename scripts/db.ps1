# Start, stop or check the local development database (no Windows service).
# Usage: .\scripts\db.ps1 start|stop|status
param([Parameter(Mandatory)][ValidateSet('start', 'stop', 'status')][string]$Action)

$root = "$env:LOCALAPPDATA\ReliefOps"
$pgctl = "$root\pgsql\bin\pg_ctl.exe"
$data = "$root\data"
if (-not (Test-Path $pgctl)) { throw "PostgreSQL not found in $root. See docs/LOCAL_DATABASE.md." }

& $pgctl status -D $data | Out-Null
$running = $LASTEXITCODE -eq 0

switch ($Action) {
    'start' {
        if ($running) { 'Already running.'; return }
        # Started detached so the database does not hold this terminal open.
        Start-Process $pgctl -ArgumentList "start -D `"$data`" -l `"$root\postgres.log`"" -WindowStyle Hidden
        foreach ($i in 1..30) {
            Start-Sleep 1
            & "$root\pgsql\bin\pg_isready.exe" -h localhost -p 5432 | Out-Null
            if ($LASTEXITCODE -eq 0) { 'Running on localhost:5432.'; return }
        }
        throw "Did not start. Check $root\postgres.log."
    }
    'stop' { if ($running) { & $pgctl stop -D $data -m fast } else { 'Not running.' } }
    'status' { if ($running) { 'Running.' } else { 'Not running.' } }
}
