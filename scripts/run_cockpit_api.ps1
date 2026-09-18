# LAN-68: rebuild data/cockpit.sqlite then serve on 127.0.0.1 (default 8766).
# Usage (from repo root):
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run_cockpit_api.ps1
# Does not register Task Scheduler. Index-in-daily-batch is LAN-70.
# Does not collect, does not call a model, does not invoke Node.
# Host is loopback only. No --host. Does not revive the withdrawn LAN-45 listener.

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $RepoRoot

$VenvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (Test-Path -LiteralPath $VenvPython) {
    $Python = $VenvPython
} else {
    $Python = "python"
}

. (Join-Path $PSScriptRoot "_data_root.ps1")
$DataRoot = Get-AionDataRoot -RepoRoot $RepoRoot -Python $Python
$LogDir = Join-Path $DataRoot "logs"
if (-not (Test-Path -LiteralPath $LogDir)) {
    New-Item -ItemType Directory -Path $LogDir | Out-Null
}
$Stamp = Get-Date -Format "yyyy-MM-dd"
$LogFile = Join-Path $LogDir ("cockpit-api-{0}.log" -f $Stamp)

$Header = "[{0}] start python={1} cwd={2} rebuild_cockpit_index then serve_cockpit_api 127.0.0.1:8766" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Python, $RepoRoot
Add-Content -LiteralPath $LogFile -Value $Header -Encoding utf8

$Rebuild = Join-Path $RepoRoot "scripts\rebuild_cockpit_index.py"
& $Python $Rebuild 2>&1 | Tee-Object -FilePath $LogFile -Append
$Code = $LASTEXITCODE
if ($null -eq $Code) {
    $Code = 1
}
if ($Code -ne 0) {
    $Footer = "[{0}] rebuild exit={1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Code
    Add-Content -LiteralPath $LogFile -Value $Footer -Encoding utf8
    exit $Code
}

$Serve = Join-Path $RepoRoot "scripts\serve_cockpit_api.py"
& $Python $Serve 2>&1 | Tee-Object -FilePath $LogFile -Append
$Code = $LASTEXITCODE
if ($null -eq $Code) {
    $Code = 1
}

$Footer = "[{0}] exit={1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Code
Add-Content -LiteralPath $LogFile -Value $Footer -Encoding utf8
exit $Code
