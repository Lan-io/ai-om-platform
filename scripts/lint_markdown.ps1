# Markdown lint: pymarkdown (most rules) + line length aligned with .markdownlint.json MD013.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Error "Missing $py - pip install pymarkdownlnt"
}
$paths = @(
    "AGENTS.md", "CHANGELOG.md", "PROJECT.md", "PROGRESS.md", "docs"
) + @(
    if (Test-Path ".agents\skills") {
        Get-ChildItem ".agents\skills" -Recurse -Filter "*.md" |
            Where-Object { $_.Name -ne "SKILL.md" } |
            ForEach-Object { $_.FullName }
    }
) + @(
    Get-ChildItem "tests" -Recurse -Filter "*.md" | ForEach-Object { $_.FullName }
)
& $py -m pymarkdown -d MD013 scan @paths
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py scripts\check_markdown_line_length.py --width 120 @paths
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host "[ok] markdown lint passed"
