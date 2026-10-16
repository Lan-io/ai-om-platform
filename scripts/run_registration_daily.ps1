# Daily wrapper: generate_registration.py then rebuild_cockpit_index.py (today).
# Invoked by Windows Task Scheduler after the daily HTML report (04:15).
# Does not collect. Does not call a model. Does not start the cockpit HTTP server.
# Does not register Task Scheduler. Rebuild is an extra step in this task, not a fifth daily job.
# Windows PowerShell 5.1: $ErrorActionPreference Stop plus native stderr in a
# 2>&1 pipeline is a terminating NativeCommandError. The helpers below break
# that combination for the Python call only. Exit 1 still rebuilds; exit 2 does not.

$ErrorActionPreference = "Stop"

function Invoke-AionPythonLogged {
    param(
        [Parameter(Mandatory = $true)][string]$Python,
        [Parameter(Mandatory = $true)][string[]]$ArgumentList,
        [Parameter(Mandatory = $true)][string]$LogFile
    )
    # Continue only for this call. python -u flushes progress while the process
    # is alive. Header, body, and exit= all use Add-Content -Encoding utf8.
    # Windows PowerShell 5.1 Tee-Object has no -Encoding and writes UTF-16.
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    if (Get-Variable -Name PSNativeCommandUseErrorActionPreference -ErrorAction SilentlyContinue) {
        $PSNativeCommandUseErrorActionPreference = $false
    }
    try {
        & $Python -u @ArgumentList 2>&1 | ForEach-Object {
            $text = $_
            if ($_ -is [System.Management.Automation.ErrorRecord]) {
                $text = $null
                if ($_.FullyQualifiedErrorId -eq "NativeCommandError") {
                    $text = [string]$_.TargetObject
                }
                if ([string]::IsNullOrEmpty([string]$text)) {
                    $text = $_.Exception.Message
                }
                if ([string]::IsNullOrEmpty([string]$text)) {
                    $text = $_.ToString()
                }
            }
            $text = [string]$text
            Add-Content -LiteralPath $LogFile -Value $text -Encoding utf8
            Write-Host $text
        }
    } finally {
        $ErrorActionPreference = $prev
    }
    $code = $LASTEXITCODE
    if ($null -eq $code) {
        $code = 1
        $fail = "python did not start: $Python"
        if ($Error.Count -gt 0 -and $null -ne $Error[0].Exception -and $Error[0].Exception.Message) {
            $fail = [string]$Error[0].Exception.Message
        }
        Add-Content -LiteralPath $LogFile -Value $fail -Encoding utf8
        Write-Host $fail
    }
    return [int]$code
}

function Invoke-AionWrapperStep {
    param(
        [Parameter(Mandatory = $true)][string]$Python,
        [Parameter(Mandatory = $true)][string]$ScriptPath,
        [Parameter(Mandatory = $true)][string[]]$ArgumentList,
        [Parameter(Mandatory = $true)][string]$LogFile
    )
    $pythonReady = $false
    if (Test-Path -LiteralPath $Python) {
        $pythonReady = $true
    } elseif (Get-Command -Name $Python -CommandType Application -ErrorAction SilentlyContinue) {
        $pythonReady = $true
    }
    if (-not $pythonReady) {
        $msg = "python not found: {0}" -f $Python
        Add-Content -LiteralPath $LogFile -Value $msg -Encoding utf8
        Write-Host $msg
        return 1
    }
    if (-not (Test-Path -LiteralPath $ScriptPath)) {
        $msg = "script not found: {0}" -f $ScriptPath
        Add-Content -LiteralPath $LogFile -Value $msg -Encoding utf8
        Write-Host $msg
        return 1
    }
    return (Invoke-AionPythonLogged -Python $Python -ArgumentList $ArgumentList -LogFile $LogFile)
}

$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $RepoRoot

# Pipeline lock before any stage Python and before the start line.
# Conflict exits 3 with skip=lock. The registration/rebuild steps below are unchanged.
. (Join-Path $PSScriptRoot "_pipeline_lock.ps1")
$PipelineLock = Enter-AionExclusiveLock -Path (Join-Path $RepoRoot "temp\recovery\pipeline.lock")
if ($PipelineLock -eq "error") {
    Write-AionLockSkip -RepoRoot $RepoRoot -Stage "registration" -LogPrefix "registration" -Reason "lock_error"
    exit 4
}
if ($null -eq $PipelineLock) {
    Write-AionLockSkip -RepoRoot $RepoRoot -Stage "registration" -LogPrefix "registration" -Reason "pipeline_busy"
    exit 3
}

try {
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
$RegCode = Invoke-AionWrapperStep -Python $Python -ScriptPath $Entry -ArgumentList @($Entry) -LogFile $LogFile

$RebuildCode = 0
# Skip rebuild only on argument/config error before generation (exit 2).
# Registration operational failure (exit 1) still rebuilds.
if ($RegCode -eq 2) {
    $Skip = "[{0}] skip rebuild_cockpit_index (registration exit=2, generation not run)" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss")
    Add-Content -LiteralPath $LogFile -Value $Skip -Encoding utf8
} else {
    $Rebuild = Join-Path $RepoRoot "scripts\rebuild_cockpit_index.py"
    $RebuildCode = Invoke-AionWrapperStep -Python $Python -ScriptPath $Rebuild -ArgumentList @($Rebuild) -LogFile $LogFile
}

$Code = $RegCode
if ($RebuildCode -gt $Code) {
    $Code = $RebuildCode
}

$Footer = "[{0}] exit={1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Code
Add-Content -LiteralPath $LogFile -Value $Footer -Encoding utf8
exit $Code
} finally {
    Close-AionExclusiveLock -Lock $PipelineLock
}
