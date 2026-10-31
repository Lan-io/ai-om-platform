# Shared helper for run_*.ps1 (LAN-72).
# Resolves the data root via scripts/_print_data_root.py -> aion.config.resolve_data_root.
# Do not parse settings.yaml in PowerShell. Unconfigured -> program (repo) root.

function Get-AionDataRoot {
    param(
        [Parameter(Mandatory = $true)][string]$RepoRoot,
        [Parameter(Mandatory = $true)][string]$Python
    )
    $Printer = Join-Path $RepoRoot "scripts\_print_data_root.py"
    $Output = @(& $Python $Printer)
    $Code = $LASTEXITCODE
    if ($null -eq $Code) {
        $Code = 1
    }
    if ($Code -ne 0) {
        exit $Code
    }
    $Last = $Output | Select-Object -Last 1
    $Text = ("$Last").Trim()
    if (-not $Text) {
        return $RepoRoot
    }
    return $Text
}
