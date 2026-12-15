# Pasang autostart worker Prefect di folder Startup user (tanpa admin).
# Worker akan hidup lagi setiap logon Windows.
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$startup = [Environment]::GetFolderPath("Startup")
$script = Join-Path $root "scripts\run_worker.ps1"
$target = Join-Path $startup "karhutla-prefect-worker.vbs"

$content = @"
Set WshShell = CreateObject("WScript.Shell")
WshShell.Run "powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File ""$script""", 0, False
"@

Set-Content -Path $target -Value $content -Encoding ASCII
Write-Output "Autostart worker ditulis: $target"
