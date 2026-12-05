<#
  Register the four AI-OM daily tasks to run as the local non-admin account aiomsvc
  ("run whether user is logged on or not"). S4U registration for another local account is
  refused on this host (E_ACCESSDENIED), so the tasks use a stored password: a fresh random
  password is generated here, handed only to Task Scheduler, and never shown or saved.
  Every run re-registers the four tasks (the password changes), keeping each task's current
  enabled/disabled state; a task that does not exist yet is created Disabled.
  Any other task that runs as aiomsvc (e.g. a hand-registered cleanup task) gets the new password too.
  The password change cannot be atomic: one failed registration does not stop the others, and the
  script ends with exit 1 listing the tasks still on the old password. Rerun it until it exits 0.
  -Test    : also run report/registration wrappers once as aiomsvc against a scratch data root.
  -Enable  : register all four enabled (cutover only, owner-approved).
  -Disable : register all four disabled (rollback).
  Host-specific template for aiom; runbook: docs/ops-migrate-gw-to-vm.md.
  Usage (elevated, on aiom): powershell -NoProfile -ExecutionPolicy Bypass -File deploy\aiom\register_aiom_tasks.ps1 [-Test] [-Enable|-Disable]
#>
param([switch]$Test, [switch]$Enable, [switch]$Disable, [string]$ScratchRoot = 'C:\aiom-migration\parity')
$ErrorActionPreference = 'Stop'
if ($Enable -and $Disable) { throw '-Enable and -Disable are exclusive' }
$repo = 'C:\ai-om-platform'; $user = "$env:COMPUTERNAME\aiomsvc"
$chars = [char[]]'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!@#%^*-_=+'
$rng = [Security.Cryptography.RandomNumberGenerator]::Create(); $b = New-Object byte[] 40; $rng.GetBytes($b)
$pw = 'Aa1!' + (-join ($b | ForEach-Object { $chars[$_ % $chars.Length] }))
Set-LocalUser -Name aiomsvc -Password (ConvertTo-SecureString $pw -AsPlainText -Force)
function Wrapper-Action($script, $extraEnv) {
  $ps1 = Join-Path $repo "scripts\$script"
  if ($extraEnv) { $arg = "-NoProfile -ExecutionPolicy Bypass -Command `"$extraEnv & '$ps1'; exit `$LASTEXITCODE`"" }
  else { $arg = "-NoProfile -ExecutionPolicy Bypass -File `"$ps1`"" }
  New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arg -WorkingDirectory $repo
}
try {
  if ($Test) {
    foreach ($w in 'run_report_daily.ps1','run_registration_daily.ps1') {
      $n = "AI-OM-TEST-$($w -replace '\.ps1$','')"
      Register-ScheduledTask -TaskName $n -Action (Wrapper-Action $w "`$env:AION_DATA_ROOT='$ScratchRoot';") -User $user -Password $pw -RunLevel Limited -Settings (New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 30)) -Force | Out-Null
      Start-ScheduledTask -TaskName $n; Start-Sleep 2
      while ((Get-ScheduledTask -TaskName $n).State -eq 'Running') { Start-Sleep 2 }
      "$n result=$((Get-ScheduledTaskInfo -TaskName $n).LastTaskResult)"
      Unregister-ScheduledTask -TaskName $n -Confirm:$false
    }
  }
  # Always re-register the real tasks: the password just changed.
  if ($true) {
    $defs = @(
      @{N='AI-OM-basic-daily';        S='run_basic_all.ps1';          T='02:30'; L=(New-TimeSpan -Hours 3);    D='AI-OM-Platform daily read-only basic --all'},
      @{N='AI-OM-standard-daily';     S='run_standard_all.ps1';       T='03:30'; L=(New-TimeSpan -Hours 4);    D='AI-OM-Platform daily read-only standard --all'},
      @{N='AI-OM-report-daily';       S='run_report_daily.ps1';       T='04:00'; L=(New-TimeSpan -Minutes 30); D='AI-OM-Platform daily inspection report (HTML + analysis.json, no markdown)'},
      @{N='AI-OM-registration-daily'; S='run_registration_daily.ps1'; T='04:15'; L=(New-TimeSpan -Minutes 30); D='AI-OM-Platform daily registration.xlsx then rebuild cockpit index (after report 04:00)'}
    )
    # LAN-172: a failure must not leave the remaining tasks on the old password.
    $stale = @()
    foreach ($d in $defs) {
      try {
        $set = @{ StartWhenAvailable=$true; AllowStartIfOnBatteries=$true; DontStopIfGoingOnBatteries=$true; ExecutionTimeLimit=$d.L }
        $existing = Get-ScheduledTask -TaskName $d.N -ErrorAction SilentlyContinue
        $keepOn = $existing -and $existing.State -ne 'Disabled'
        if ($Disable -or (-not $Enable -and -not $keepOn)) { $set.Disable = $true }
        $settings = New-ScheduledTaskSettingsSet @set
        Register-ScheduledTask -TaskName $d.N -Action (Wrapper-Action $d.S $null) -Trigger (New-ScheduledTaskTrigger -Daily -At $d.T) -Settings $settings -User $user -Password $pw -RunLevel Limited -Description $d.D -Force | Out-Null
      } catch { $stale += $d.N; "register failed: $($d.N): $($_.Exception.Message)" }
    }
    # Other tasks stored with the aiomsvc password (not created by this script): update the password in place.
    $own = $defs | ForEach-Object { $_.N }
    $others = Get-ScheduledTask | Where-Object { $_.Principal.UserId -match '(^|\\)aiomsvc$' -and $own -notcontains $_.TaskName }
    foreach ($t in $others) {
      try { Set-ScheduledTask -TaskName $t.TaskName -TaskPath $t.TaskPath -User $user -Password $pw | Out-Null; "password updated: $($t.TaskPath)$($t.TaskName)" }
      catch { $stale += "$($t.TaskPath)$($t.TaskName)"; "password update failed: $($t.TaskName): $($_.Exception.Message)" }
    }
    Get-ScheduledTask -TaskName 'AI-OM-*' | ForEach-Object { '{0,-26} {1,-9} {2} {3} {4}' -f $_.TaskName,$_.State,$_.Principal.UserId,$_.Principal.LogonType,$_.Principal.RunLevel }
    if ($stale.Count -gt 0) {
      "STALE PASSWORD (will fail to log on): $($stale -join ', '). Rerun this script."
      exit 1
    }
  }
} finally { Remove-Variable pw -ErrorAction SilentlyContinue }
