# Publish Gold + sync mart harian (Windows Task Scheduler).
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
# Muat environment dari .env agar password/DSN dan konfigurasi lain sinkron.
Get-Content (Join-Path $root ".env") | ForEach-Object {
    if ($_ -match '^\s*([A-Za-z_][A-Za-z0-9_]*)=(.*)$') {
        $name = $matches[1]
        $value = $matches[2].Trim().Trim('"')
        if (-not [Environment]::GetEnvironmentVariable($name)) {
            [Environment]::SetEnvironmentVariable($name, $value, "Process")
        }
    }
}

$pgPassword = $env:POSTGRES_PASSWORD
if (-not $pgPassword) { $pgPassword = "karhutla" }
$env:DATABASE_DSN = "dbname=karhutla user=karhutla password=$pgPassword host=127.0.0.1 port=15432"
$env:PREFECT_API_URL = "http://127.0.0.1:4200/api"

$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { $python = "python" }

$logDir = Join-Path $root "logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$log = Join-Path $logDir ("gold-daily-" + (Get-Date -Format "yyyyMMdd") + ".log")

$ErrorActionPreference = "Continue"
& $python -m flows.batch_daily publish *>> $log
exit $LASTEXITCODE
