# Daily wrapper: generate_registration.py then rebuild_cockpit_index.py (today).
# Invoked by Windows Task Scheduler after the daily HTML report (04:15).
# Does not collect. Does not call a model. Does not start the cockpit HTTP server.
# Does not register Task Scheduler. Rebuild is an extra step in this task, not a fifth daily job.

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
$LogFile = Join-Path $LogDir ("registration-{0}.log" -f $Stamp)

$Header = "[{0}] start python={1} cwd={2} generate_registration then rebuild_cockpit_index" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Python, $RepoRoot
Add-Content -LiteralPath $LogFile -Value $Header -Encoding utf8

$Entry = Join-Path $RepoRoot "scripts\generate_registration.py"
& $Python $Entry 2>&1 | Tee-Object -FilePath $LogFile -Append
$RegCode = $LASTEXITCODE
if ($null -eq $RegCode) {
    $RegCode = 1
}

$RebuildCode = 0
# Skip rebuild only on argument/config error before generation (exit 2).
# Registration operational failure (exit 1) still rebuilds.
if ($RegCode -eq 2) {
    $Skip = "[{0}] skip rebuild_cockpit_index (registration exit=2, generation not run)" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss")
    Add-Content -LiteralPath $LogFile -Value $Skip -Encoding utf8
} else {
    $Rebuild = Join-Path $RepoRoot "scripts\rebuild_cockpit_index.py"
    & $Python $Rebuild 2>&1 | Tee-Object -FilePath $LogFile -Append
    $RebuildCode = $LASTEXITCODE
    if ($null -eq $RebuildCode) {
        $RebuildCode = 1
    }
}

$Code = $RegCode
if ($RebuildCode -gt $Code) {
    $Code = $RebuildCode
}

$Footer = "[{0}] exit={1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Code
Add-Content -LiteralPath $LogFile -Value $Footer -Encoding utf8
exit $Code
