# Backup harian Postgres + Iceberg untuk Windows Task Scheduler.
# Dijadwalkan oleh scripts/install_schedules.ps1 (atau manual `schtasks`).
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    $python = "python"
}

$logDir = Join-Path $root "logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$log = Join-Path $logDir ("backup-" + (Get-Date -Format "yyyyMMdd") + ".log")

& $python "scripts/backup.py" *>> $log
exit $LASTEXITCODE
