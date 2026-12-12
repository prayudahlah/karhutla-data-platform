# Daftarkan jadwal backup harian di Windows Task Scheduler.
# Jalankan sekali: powershell -ExecutionPolicy Bypass -File scripts\install_schedules.ps1
param(
    [string]$Time = "04:30",
    [string]$TaskName = "Karhutla Backup"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$script = Join-Path $root "scripts\run_backup.ps1"
$action = "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$script`""

& schtasks.exe /Create /F /SC DAILY /ST $Time /TN $TaskName /TR $action
if ($LASTEXITCODE -ne 0) {
    throw "Gagal membuat scheduled task (kode $LASTEXITCODE)"
}

Write-Output "Scheduled task '$TaskName' dibuat, harian $Time."
Write-Output "Uji sekarang: schtasks /Run /TN `"$TaskName`""
