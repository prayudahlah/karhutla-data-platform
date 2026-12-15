# Publish Gold + sync mart harian (Windows Task Scheduler).
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$env:DATABASE_DSN = "dbname=karhutla user=karhutla password=karhutla host=127.0.0.1 port=15432"
$env:PREFECT_API_URL = "http://127.0.0.1:14200/api"

$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { $python = "python" }

$logDir = Join-Path $root "logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$log = Join-Path $logDir ("gold-daily-" + (Get-Date -Format "yyyyMMdd") + ".log")

$ErrorActionPreference = "Continue"
& $python -m flows.batch_daily publish *>> $log
exit $LASTEXITCODE
