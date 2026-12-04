<#
  Create / refresh the local non-admin account that runs the four AI-OM daily tasks on aiom.
  - aiomsvc: member of Users only; may log on as a batch job; denied local, RDP and network logon.
  - Program root, dev clone and C:\aiom-migration: Users read-only (no file creation anywhere below).
  - Write access only to the runtime dirs (raw data reports backups logs temp) of the program root.
  - raw/ and backups/ hold device output and full configs (plaintext SNMP communities etc.):
    inheritance is cut so only Administrators, SYSTEM and aiomsvc can read them (not Users).
    Exception (LAN-170): aionweb gets read-only on backups/ so the gated cockpit can return one .cfg as stored.
    raw/ stays closed to aionweb. setup_aion_web.ps1 adds the same grant (whichever script runs last).
  - C:\Users\aiomsvc\.ssh: aiomsvc + SYSTEM + Administrators only. Device keys go here at cutover.
  The account password is random, never shown; register_aiom_tasks.ps1 resets it when it registers tasks.
  Host-specific template for aiom; runbook: docs/ops-migrate-gw-to-vm.md.
  Usage (elevated, on aiom): powershell -NoProfile -ExecutionPolicy Bypass -File deploy\aiom\setup_aiomsvc.ps1
#>
$ErrorActionPreference = 'Continue'
$u = 'aiomsvc'; $repo = 'C:\ai-om-platform'
if (-not (Get-LocalUser -Name $u -ErrorAction SilentlyContinue)) {
  $chars = [char[]]'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!@#%^*-_=+'
  $rng = [Security.Cryptography.RandomNumberGenerator]::Create(); $b = New-Object byte[] 40; $rng.GetBytes($b)
  $p = 'Aa1!' + (-join ($b | ForEach-Object { $chars[$_ % $chars.Length] }))
  New-LocalUser -Name $u -Password (ConvertTo-SecureString $p -AsPlainText -Force) -PasswordNeverExpires -UserMayNotChangePassword -AccountNeverExpires -Description 'AI-OM daily tasks (non-admin)' | Out-Null
  Remove-Variable p
  'created aiomsvc'
}
$sid = (Get-LocalUser $u).SID.Value
$tmp = Join-Path $env:TEMP 'aiom-secpol-svc'; New-Item -ItemType Directory -Force $tmp | Out-Null
secedit /export /cfg "$tmp\cur.inf" /areas USER_RIGHTS | Out-Null
$lines = Get-Content "$tmp\cur.inf"
$out = @('[Unicode]','Unicode=yes','[Version]','signature="$CHICAGO$"','Revision=1','[Privilege Rights]')
foreach ($k in 'SeBatchLogonRight','SeDenyInteractiveLogonRight','SeDenyRemoteInteractiveLogonRight','SeDenyNetworkLogonRight') {
  $cur = ($lines | Where-Object { $_ -match "^$k\s*=" }) -replace "^$k\s*=\s*",''
  $set = @($cur -split ',' | Where-Object { $_ }); if (($set -notcontains "*$sid") -and ($set -notcontains $u)) { $set += "*$sid" }
  $out += "$k = " + ($set -join ',')
}
$out | Set-Content "$tmp\new.inf" -Encoding Unicode
secedit /configure /db "$tmp\new.sdb" /cfg "$tmp\new.inf" /areas USER_RIGHTS /quiet | Out-Null
Remove-Item -Recurse -Force $tmp
# Program roots: Users may read but not create files (the C:\ default lets any user add files in
# subfolders, e.g. a planted src\json.py that would shadow a stdlib module for every script run).
foreach ($r in $repo, 'C:\dev\ai-om-platform', 'C:\aiom-migration') {
  if (Test-Path $r) { icacls $r /inheritance:r /grant:r 'Administrators:(OI)(CI)F' 'SYSTEM:(OI)(CI)F' 'Users:(OI)(CI)RX' /Q | Out-Null }
}
if (Test-Path 'C:\aiom-migration\parity') { icacls 'C:\aiom-migration\parity' /grant "${u}:(OI)(CI)M" /Q | Out-Null }
foreach ($d in 'data','reports','logs','temp') {
  $p = Join-Path $repo $d; New-Item -ItemType Directory -Force $p | Out-Null
  icacls $p /grant "${u}:(OI)(CI)M" /Q | Out-Null
}
foreach ($d in 'raw','backups') {
  $p = Join-Path $repo $d; New-Item -ItemType Directory -Force $p | Out-Null
  # Protect the folder itself only; children then inherit. (/T with OI/CI grants leaves files with an empty DACL.)
  icacls $p /inheritance:r /grant:r 'Administrators:(OI)(CI)F' 'SYSTEM:(OI)(CI)F' "${u}:(OI)(CI)M" /Q | Out-Null
  if (Get-ChildItem $p -Force | Select-Object -First 1) { icacls "$p\*" /reset /T /C /Q | Out-Null }
}
# LAN-170: cockpit config-backup download. Read + list only; never write. raw/ is not granted.
if (Get-LocalUser -Name 'aionweb' -ErrorAction SilentlyContinue) {
  icacls (Join-Path $repo 'backups') /grant 'aionweb:(OI)(CI)RX' /Q | Out-Null
}
$ssh = "C:\Users\$u\.ssh"
if (Test-Path "C:\Users\$u") {
  New-Item -ItemType Directory -Force $ssh | Out-Null
  icacls $ssh /inheritance:r /grant:r 'Administrators:(OI)(CI)F' 'SYSTEM:(OI)(CI)F' "${u}:(OI)(CI)M" /Q | Out-Null
  if (Get-ChildItem $ssh -Force | Select-Object -First 1) { icacls "$ssh\*" /reset /T /C /Q | Out-Null }
} else {
  "profile C:\Users\$u not created yet: run register_aiom_tasks.ps1 -Test once, then re-run this script"
}
foreach ($d in 'raw','backups','data') { "$d :"; (icacls (Join-Path $repo $d)) | Select-Object -Skip 0 -First 5 }
