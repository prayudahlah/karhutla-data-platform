# Worker Prefect untuk Windows (host), dijalankan Task Scheduler berkala.
# Container worker dipakai di VPS/Linux; di Windows, katalog Iceberg lokal
# menyimpan path drive (D:\...) sehingga harus dibaca dari host, bukan container.
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$env:PREFECT_API_URL = "http://127.0.0.1:14200/api"
$env:DATABASE_DSN = "dbname=karhutla user=karhutla password=karhutla host=127.0.0.1 port=15432"

$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    $python = "python"
}

$logDir = Join-Path $root "logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

# Mutex menjaga hanya satu worker per mesin; otomatis lepas saat proses mati.
$mutex = New-Object System.Threading.Mutex($false, "Global\KarhutlaPrefectWorker")
if (-not $mutex.WaitOne(0)) {
    exit 0
}

try {
    Add-Content -Path (Join-Path $logDir "prefect-worker.log") -Value ("API=" + $env:PREFECT_API_URL)
    # Prefect menulis log ke stderr; jangan perlakukan itu sebagai error fatal.
    $ErrorActionPreference = "Continue"
    & $python -m prefect worker start --pool default *>> (Join-Path $logDir "prefect-worker.log")
} finally {
    $mutex.ReleaseMutex()
    $mutex.Dispose()
}
