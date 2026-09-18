# Daily wrapper: generate_daily_report.py --no-markdown
# Invoked by Windows Task Scheduler after standard daily batch.
# Formal output only: analysis.json + daily_inspection.html (no debug MD).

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
$LogFile = Join-Path $LogDir ("report-daily-{0}.log" -f $Stamp)

$Header = "[{0}] start python={1} cwd={2} generate_daily_report --no-markdown" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Python, $RepoRoot
Add-Content -LiteralPath $LogFile -Value $Header -Encoding utf8

$Report = Join-Path $RepoRoot "scripts\generate_daily_report.py"
& $Python $Report --no-markdown 2>&1 | Tee-Object -FilePath $LogFile -Append
$Code = $LASTEXITCODE
if ($null -eq $Code) {
    $Code = 1
}

$Footer = "[{0}] exit={1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Code
Add-Content -LiteralPath $LogFile -Value $Footer -Encoding utf8
exit $Code
