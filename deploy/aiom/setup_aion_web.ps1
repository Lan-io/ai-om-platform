<#
  AION cockpit on 443 for the collector VM (aiom).
  nginx :80/:443 -> access gate (demo_gate.py, 127.0.0.1:8767) -> cockpit API (serve_cockpit_api.py, 127.0.0.1:8766).
  All three run as the local non-admin account aionweb from startup tasks (AION-web-*). aionweb can read the
  program/data roots but cannot write them, cannot log on interactively, by RDP or over the network, and has no
  access to the collection account's SSH keys. Task password: random, given to Task Scheduler only, never shown.
  Re-run safe. TLS: private CA (name-constrained to this host) + 825-day server certificate.
  Host-specific template (paths, IPs) for aiom; runbook: docs/ops-migrate-gw-to-vm.md.
  Inputs: nginx-aion-aiom.conf next to this script; the signature-checked nginx zip in C:\ProgramData\aiom-setup\dl.
  Usage (elevated, on aiom): powershell -NoProfile -ExecutionPolicy Bypass -File deploy\aiom\setup_aion_web.ps1 [-RenewCert]
#>
param([switch]$RenewCert)
$ErrorActionPreference = 'Continue'
$setup = 'C:\ProgramData\aiom-setup'; $web = 'C:\aion-web'; $ng = "$web\nginx"; $gate = 'C:\ProgramData\aion-gate'
$repo = 'C:\ai-om-platform'; $py = "$repo\.venv\Scripts\python.exe"; $u = 'aionweb'; $ver = 'nginx-1.30.7'
$openssl = 'C:\Program Files\Git\ucrt64\bin\openssl.exe'

function New-RandomPassword {
  $chars = [char[]]'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!@#%^*-_=+'
  $rng = [Security.Cryptography.RandomNumberGenerator]::Create(); $b = New-Object byte[] 40; $rng.GetBytes($b)
  'Aa1!' + (-join ($b | ForEach-Object { $chars[$_ % $chars.Length] }))
}
function Set-Rights($name) {
  $sid = (Get-LocalUser $name).SID.Value
  $tmp = Join-Path $env:TEMP "aion-secpol-$name"; New-Item -ItemType Directory -Force $tmp | Out-Null
  secedit /export /cfg "$tmp\cur.inf" /areas USER_RIGHTS | Out-Null
  $lines = Get-Content "$tmp\cur.inf"
  $out = @('[Unicode]','Unicode=yes','[Version]','signature="$CHICAGO$"','Revision=1','[Privilege Rights]')
  foreach ($k in 'SeBatchLogonRight','SeDenyInteractiveLogonRight','SeDenyRemoteInteractiveLogonRight','SeDenyNetworkLogonRight') {
    $cur = ($lines | Where-Object { $_ -match "^$k\s*=" }) -replace "^$k\s*=\s*",''
    $set = @($cur -split ',' | Where-Object { $_ }); if (($set -notcontains "*$sid") -and ($set -notcontains $name)) { $set += "*$sid" }
    $out += "$k = " + ($set -join ',')
  }
  $out | Set-Content "$tmp\new.inf" -Encoding Unicode
  secedit /configure /db "$tmp\new.sdb" /cfg "$tmp\new.inf" /areas USER_RIGHTS /quiet | Out-Null
  Remove-Item -Recurse -Force $tmp
}

# 1. account
if (-not (Get-LocalUser $u -ErrorAction SilentlyContinue)) {
  $p = New-RandomPassword
  New-LocalUser -Name $u -Password (ConvertTo-SecureString $p -AsPlainText -Force) -PasswordNeverExpires -UserMayNotChangePassword -AccountNeverExpires -Description 'AION cockpit web (non-admin)' | Out-Null
  Remove-Variable p; 'created aionweb'
}
Set-Rights $u

# 2. nginx files
if (-not (Test-Path "$ng\nginx.exe")) {
  New-Item -ItemType Directory -Force $web | Out-Null
  Expand-Archive "$setup\dl\$ver.zip" -DestinationPath $web -Force
  Move-Item "$web\$ver" $ng
}
Copy-Item (Join-Path $PSScriptRoot 'nginx-aion-aiom.conf') "$ng\conf\nginx.conf" -Force
# Users read-only under C:\aion-web (the C:\ default would let any user create files there).
icacls $web /inheritance:r /grant:r 'Administrators:(OI)(CI)F' 'SYSTEM:(OI)(CI)F' 'Users:(OI)(CI)RX' /Q | Out-Null
foreach ($d in 'logs','temp') { New-Item -ItemType Directory -Force "$ng\$d" | Out-Null; icacls "$ng\$d" /grant "${u}:(OI)(CI)M" /Q | Out-Null }
# LAN-170: read-only on backups/ for /export/backup/<day>/<id>.cfg (setup_aiomsvc.ps1 adds the same). Never raw/.
if (Test-Path "$repo\backups") { icacls "$repo\backups" /grant "${u}:(OI)(CI)RX" /Q | Out-Null }

# 3. TLS
$ca = "$setup\ca"; $tls = "$ng\conf\tls"
New-Item -ItemType Directory -Force $ca, $tls | Out-Null
icacls $ca /inheritance:r /grant:r 'Administrators:(OI)(CI)F' 'SYSTEM:(OI)(CI)F' /Q | Out-Null
if (-not (Test-Path "$ca\ca.crt")) {
  Set-Content "$ca\ca.cnf" -Encoding ascii -Value @(
    '[req]','distinguished_name=dn','x509_extensions=v3_ca','prompt=no','[dn]','CN=AION Local CA (aiom)','[v3_ca]',
    'basicConstraints=critical,CA:TRUE,pathlen:0','keyUsage=critical,keyCertSign,cRLSign','subjectKeyIdentifier=hash',
    'nameConstraints=critical,permitted;IP:172.16.18.246/255.255.255.255,permitted;IP:10.111.106.192/255.255.255.255,permitted;IP:127.0.0.1/255.255.255.255,permitted;DNS:localhost,permitted;DNS:WIN-2VGEO9OMJF1')
  & $openssl req -x509 -new -newkey rsa:3072 -nodes -keyout "$ca\ca.key" -out "$ca\ca.crt" -days 3650 -sha256 -config "$ca\ca.cnf" 2>$null | Out-Null
  if ($LASTEXITCODE -ne 0) { throw "CA creation failed rc=$LASTEXITCODE" }
  'created private CA'
}
if ($RenewCert -or -not (Test-Path "$tls\server.crt")) {
  Set-Content "$ca\server.ext" -Encoding ascii -Value @(
    'basicConstraints=CA:FALSE','keyUsage=critical,digitalSignature,keyEncipherment','extendedKeyUsage=serverAuth',
    'subjectAltName=IP:172.16.18.246,IP:10.111.106.192,IP:127.0.0.1,DNS:localhost,DNS:WIN-2VGEO9OMJF1')
  & $openssl req -new -newkey rsa:2048 -nodes -keyout "$ca\server.key" -out "$ca\server.csr" -subj '/CN=172.16.18.246' 2>$null | Out-Null
  if ($LASTEXITCODE -ne 0) { throw "CSR failed rc=$LASTEXITCODE" }
  & $openssl x509 -req -in "$ca\server.csr" -CA "$ca\ca.crt" -CAkey "$ca\ca.key" -CAcreateserial -out "$ca\server.crt" -days 825 -sha256 -extfile "$ca\server.ext" 2>$null | Out-Null
  if ($LASTEXITCODE -ne 0) { throw "signing failed rc=$LASTEXITCODE" }
  Copy-Item "$ca\server.crt","$ca\server.key" $tls -Force
  Remove-Item "$ca\server.key","$ca\server.csr"
  'issued server certificate'
}
icacls $tls /inheritance:r /grant:r 'Administrators:(OI)(CI)F' 'SYSTEM:(OI)(CI)F' "${u}:(OI)(CI)R" /Q | Out-Null
Copy-Item "$ca\ca.crt" "$web\aion-local-ca.crt" -Force
& $openssl x509 -in "$tls\server.crt" -noout -subject -enddate -ext subjectAltName 2>$null

# 4. gate state dir (code hash + session secret + lockout state)
New-Item -ItemType Directory -Force $gate | Out-Null
icacls $gate /inheritance:r /grant:r 'Administrators:(OI)(CI)F' 'SYSTEM:(OI)(CI)F' "${u}:(OI)(CI)M" /Q | Out-Null

# 5. firewall
Get-NetFirewallRule -DisplayName 'AIOM cockpit HTTPS 80/443 (trusted only)' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
New-NetFirewallRule -DisplayName 'AIOM cockpit HTTPS 80/443 (trusted only)' -Direction Inbound -Protocol TCP -LocalPort 80,443 -RemoteAddress 10.111.106.0/24,172.16.0.0/12 -Profile Any -Action Allow | Out-Null

# 6. startup tasks (all three re-registered together with one fresh password)
$p = New-RandomPassword
try {
  Set-LocalUser -Name $u -Password (ConvertTo-SecureString $p -AsPlainText -Force)
  $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
  $defs = @(
    @{N='AION-web-cockpit'; E=$py; A='scripts\serve_cockpit_api.py --port 8766'; W=$repo},
    @{N='AION-web-gate';    E=$py; A="scripts\demo_gate.py --config $gate\gate.json --state $gate\state.json serve --port 8767 --mode prod"; W=$repo},
    @{N='AION-web-nginx';   E="$ng\nginx.exe"; A="-p $($ng -replace '\\','/')/"; W=$ng}
  )
  foreach ($d in $defs) {
    Stop-ScheduledTask -TaskName $d.N -ErrorAction SilentlyContinue
    $trigger = New-ScheduledTaskTrigger -AtStartup; $trigger.Delay = 'PT30S'
    Register-ScheduledTask -TaskName $d.N -Action (New-ScheduledTaskAction -Execute $d.E -Argument $d.A -WorkingDirectory $d.W) -Trigger $trigger -Settings $settings -User "$env:COMPUTERNAME\$u" -Password $p -RunLevel Limited -Description 'AION cockpit web stack (127.0.0.1 upstreams behind nginx + access gate)' -Force | Out-Null
  }
} finally { Remove-Variable p -ErrorAction SilentlyContinue }
Get-Process nginx -ErrorAction SilentlyContinue | Stop-Process -Force
foreach ($n in 'AION-web-cockpit','AION-web-gate','AION-web-nginx') { Start-ScheduledTask -TaskName $n }
Start-Sleep 5
Get-ScheduledTask -TaskName 'AION-web-*' | ForEach-Object { '{0,-18} {1,-8} last={2}' -f $_.TaskName,$_.State,(Get-ScheduledTaskInfo -TaskName $_.TaskName).LastTaskResult }
netstat -ano | findstr LISTENING | findstr /R ":80 :443 :8766 :8767"
