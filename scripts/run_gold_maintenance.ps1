# Maintenance Gold mingguan: expire snapshot, backup Iceberg, verify.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { $python = "python" }

$env:PREFECT_API_URL = "http://127.0.0.1:14200/api"

$logDir = Join-Path $root "logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$log = Join-Path $logDir ("gold-maintenance-" + (Get-Date -Format "yyyyMMdd") + ".log")

$ErrorActionPreference = "Continue"
& $python -m flows.batch_daily maintenance *>> $log
exit $LASTEXITCODE
