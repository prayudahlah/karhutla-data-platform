# Worker Prefect untuk Windows (host), dijalankan Task Scheduler berkala.
# Container worker dipakai di VPS/Linux; di Windows, katalog Iceberg lokal
# menyimpan path drive (E:\...) sehingga flow harus dibaca dari host, bukan
# container. Mutex menjaga hanya satu worker host yang hidup.
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

# Muat .env agar DSN/PostgreSQL dan konfigurasi lokal sinkron.
$dotenv = Join-Path $root ".env"
if (Test-Path $dotenv) {
    Get-Content $dotenv | ForEach-Object {
        if ($_ -match '^\s*([A-Za-z_][A-Za-z0-9_]*)=(.*)$') {
            $name = $matches[1]
            $value = $matches[2].Trim().Trim('"')
            if (-not [Environment]::GetEnvironmentVariable($name)) {
                [Environment]::SetEnvironmentVariable($name, $value, "Process")
            }
        }
    }
}

$env:PREFECT_API_URL = "http://127.0.0.1:4200/api"
$pgPassword = $env:POSTGRES_PASSWORD
if (-not $pgPassword) { $pgPassword = "karhutla" }
$env:DATABASE_DSN = "dbname=karhutla user=karhutla password=$pgPassword host=127.0.0.1 port=15432"
$env:GOLD_PUBLISH_ROOT = "data/gold/published"
$env:ICEBERG_ROOT = "data/gold/_iceberg"
$env:GOLD_CATALOG_ROOT = "data/gold/_catalog"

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
    $logPath = Join-Path $logDir "prefect-worker.log"
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::AppendAllText($logPath, "API=" + $env:PREFECT_API_URL + [Environment]::NewLine, $utf8NoBom)
    # Prefect menulis log ke stderr; jangan perlakukan itu sebagai error fatal.
    # cmd /c meredireksi output mentah secara live; PYTHONIOENCODING membuat
    # stdout/stderr (termasuk flow subprocess) tetap UTF-8 JSON lines.
    $env:PYTHONIOENCODING = "utf-8"
    $env:PYTHONUNBUFFERED = "1"
    $ErrorActionPreference = "Continue"
    $line = '"{0}" -m prefect worker start --pool default >> "{1}" 2>&1' -f $python, $logPath
    & cmd.exe /c $line
} finally {
    $mutex.ReleaseMutex()
    $mutex.Dispose()
}
