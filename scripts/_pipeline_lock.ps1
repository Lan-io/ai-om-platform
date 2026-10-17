# Shared exclusive pipeline lock for the four daily wrappers (LAN-130).
# CreateFileW FILE_SHARE_NONE, inheritable handle. Not a PID file.
# A second open fails while any handle is open, including a python child
# that inherited this handle after powershell.exe exits.
# Busy -> $null (caller exits 3). Other open errors -> "error" (caller exits 4).
# Do not parse settings.yaml here.

$script:AionLockSource = @"
using System;
using System.Runtime.InteropServices;
public class AionExclusiveLock {
    [StructLayout(LayoutKind.Sequential)]
    struct SECURITY_ATTRIBUTES {
        public int nLength;
        public IntPtr lpSecurityDescriptor;
        public bool bInheritHandle;
    }
    [DllImport("kernel32.dll", SetLastError=true, CharSet=CharSet.Unicode)]
    static extern IntPtr CreateFileW(
        string name, uint access, uint share, ref SECURITY_ATTRIBUTES sa,
        uint disp, uint flags, IntPtr template);
    [DllImport("kernel32.dll", SetLastError=true)]
    public static extern bool CloseHandle(IntPtr handle);
    public static int LastError;
    static readonly IntPtr INVALID = new IntPtr(-1);
    public static IntPtr TryOpen(string path) {
        LastError = 0;
        var sa = new SECURITY_ATTRIBUTES();
        sa.nLength = Marshal.SizeOf(typeof(SECURITY_ATTRIBUTES));
        sa.bInheritHandle = true;
        IntPtr handle = CreateFileW(
            path, 0x80000000u | 0x40000000u, 0, ref sa, 4, 0x80, IntPtr.Zero);
        if (handle == INVALID || handle == IntPtr.Zero) {
            LastError = Marshal.GetLastWin32Error();
            return IntPtr.Zero;
        }
        return handle;
    }
}
"@

function Enter-AionExclusiveLock {
    param([Parameter(Mandatory = $true)][string]$Path)
    $dir = Split-Path -Parent $Path
    if (-not (Test-Path -LiteralPath $dir)) {
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
    }
    if (-not ("AionExclusiveLock" -as [type])) {
        Add-Type -TypeDefinition $script:AionLockSource -Language CSharp
    }
    $handle = [AionExclusiveLock]::TryOpen($Path)
    if ($handle -eq [IntPtr]::Zero) {
        if ([AionExclusiveLock]::LastError -eq 32) {
            return $null
        }
        return "error"
    }
    return [PSCustomObject]@{
        Handle = $handle.ToInt64()
        Raw    = $handle
    }
}

function Close-AionExclusiveLock {
    param($Lock)
    if ($null -eq $Lock -or $Lock -eq "error") {
        return
    }
    [AionExclusiveLock]::CloseHandle($Lock.Raw) | Out-Null
}

function Write-AionLockSkip {
    param(
        [Parameter(Mandatory = $true)][string]$RepoRoot,
        [Parameter(Mandatory = $true)][string]$Stage,
        [Parameter(Mandatory = $true)][string]$LogPrefix,
        [Parameter(Mandatory = $true)][string]$Reason
    )
    $stamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    $day = Get-Date -Format "yyyy-MM-dd"
    $line = "[{0}] skip=lock reason={1} stage={2}" -f $stamp, $Reason, $Stage
    $skipDir = Join-Path $RepoRoot "temp\recovery"
    if (-not (Test-Path -LiteralPath $skipDir)) {
        New-Item -ItemType Directory -Path $skipDir -Force | Out-Null
    }
    Add-Content -LiteralPath (Join-Path $skipDir "pipeline-skips.log") -Value $line -Encoding utf8
    $hint = $env:AION_DATA_ROOT
    if (-not $hint) {
        $hint = $RepoRoot
    }
    $logDir = Join-Path $hint "logs"
    if (-not (Test-Path -LiteralPath $logDir)) {
        New-Item -ItemType Directory -Path $logDir -Force | Out-Null
    }
    $stageLog = Join-Path $logDir ("{0}-{1}.log" -f $LogPrefix, $day)
    Add-Content -LiteralPath $stageLog -Value $line -Encoding utf8
    Write-Host $line
}
