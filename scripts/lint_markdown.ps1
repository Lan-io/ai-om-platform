# Markdown lint wrapper. The logic lives in scripts/lint_markdown.py.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Error "Missing $py - create the venv and pip install pymarkdownlnt"
}
& $py scripts\lint_markdown.py
exit $LASTEXITCODE
