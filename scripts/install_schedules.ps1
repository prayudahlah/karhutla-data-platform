# Daftarkan jadwal backup + worker Prefect di Windows Task Scheduler.
# Jalankan sekali: powershell -ExecutionPolicy Bypass -File scripts\install_schedules.ps1
param(
    [string]$Time = "04:30",
    [string]$BackupTask = "Karhutla Backup",
    [string]$WorkerTask = "Karhutla Prefect Worker"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$backupScript = Join-Path $root "scripts\run_backup.ps1"
$workerScript = Join-Path $root "scripts\run_worker.ps1"
$goldScript = Join-Path $root "scripts\run_gold_daily.ps1"
$maintScript = Join-Path $root "scripts\run_gold_maintenance.ps1"

$backupAction = "powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$backupScript`""
$workerAction = "powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$workerScript`""
$goldAction = "powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$goldScript`""
$maintAction = "powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$maintScript`""

& schtasks.exe /Create /F /SC DAILY /ST $Time /TN $BackupTask /TR $backupAction
if ($LASTEXITCODE -ne 0) {
    throw "Gagal membuat scheduled task backup (kode $LASTEXITCODE)"
}

& schtasks.exe /Create /F /SC MINUTE /MO 15 /TN $WorkerTask /TR $workerAction
if ($LASTEXITCODE -ne 0) {
    throw "Gagal membuat scheduled task worker (kode $LASTEXITCODE)"
}

& schtasks.exe /Create /F /SC DAILY /ST 03:00 /TN "Karhutla Gold Daily" /TR $goldAction
if ($LASTEXITCODE -ne 0) {
    throw "Gagal membuat scheduled task gold daily (kode $LASTEXITCODE)"
}

& schtasks.exe /Create /F /SC WEEKLY /D SUN /ST 05:00 /TN "Karhutla Gold Maintenance" /TR $maintAction
if ($LASTEXITCODE -ne 0) {
    throw "Gagal membuat scheduled task gold maintenance (kode $LASTEXITCODE)"
}

$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable
foreach ($task in @($BackupTask, $WorkerTask, "Karhutla Gold Daily", "Karhutla Gold Maintenance")) {
    Set-ScheduledTask -TaskName $task -Settings $settings | Out-Null
}

Write-Output "Backup '$BackupTask' harian $Time."
Write-Output "Worker '$WorkerTask' dicek tiap 15 menit (anti-duplikat)."
Write-Output "Gold daily 03:00; Gold maintenance Minggu 05:00."
Write-Output "Jalankan sekarang:"
Write-Output "  schtasks /Run /TN `"$BackupTask`""
Write-Output "  schtasks /Run /TN `"$WorkerTask`""
