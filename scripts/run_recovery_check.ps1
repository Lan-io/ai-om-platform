# Bounded recovery check. NOT registered with Task Scheduler by this script.
# Do not enable catch-up on the four daily tasks. Do not pass a historical date
# override or an all-days switch.
# The Python coordinator takes the coordinator lock and, only while running a
# stage, the pipeline lock. This wrapper does not take the pipeline lock.

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $RepoRoot

$VenvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (Test-Path -LiteralPath $VenvPython) {
    $Python = $VenvPython
} else {
    $Python = "python"
}

$Entry = Join-Path $RepoRoot "scripts\recovery_check.py"
& $Python -u $Entry --watch
$code = $LASTEXITCODE
if ($null -eq $code) {
    $code = 1
}
exit $code
