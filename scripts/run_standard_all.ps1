# Daily wrapper: collect.py --profile standard --all
# Invoked by Windows Task Scheduler. Independent of basic.
# Keys stay in the user's ~/.ssh via inventory ssh_key filenames.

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
$LogFile = Join-Path $LogDir ("standard-all-{0}.log" -f $Stamp)

$Header = "[{0}] start python={1} cwd={2} profile=standard --all" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Python, $RepoRoot
Add-Content -LiteralPath $LogFile -Value $Header -Encoding utf8

$Collect = Join-Path $RepoRoot "scripts\collect.py"
& $Python $Collect --profile standard --all 2>&1 | Tee-Object -FilePath $LogFile -Append
$Code = $LASTEXITCODE
if ($null -eq $Code) {
    $Code = 1
}

$Footer = "[{0}] exit={1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Code
Add-Content -LiteralPath $LogFile -Value $Footer -Encoding utf8
exit $Code
