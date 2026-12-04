#!/bin/bash
# /opt/aion/app/deploy/cloud-demo/aion-healthcheck.sh  (LAN-158; run by aion-healthcheck.service)
# Daily read-only check of this project's cloud demo only. Results go to journald:
# "<3>ALERT ..." lines are logged at err priority and the unit exits 1 (systemctl --failed).
# Checks: certificate served on 443 (alert below AION_HC_CERT_DAYS days), aion-cockpit / aion-gate /
# nginx / fail2ban active, /_gate/ 200, unauthenticated /api/days 401. Other sites on this host are
# not checked. Needs nothing but systemctl, openssl, curl; makes no change.
set -u
CERT_DAYS="${AION_HC_CERT_DAYS:-3}"
BASE="${AION_HC_BASE:-https://127.0.0.1}"
TLS_HOST="${AION_HC_TLS:-127.0.0.1:443}"
failed=0

alert() { echo "<3>ALERT $*"; failed=1; }
ok() { echo "<6>ok $*"; }

for unit in aion-cockpit aion-gate nginx fail2ban; do
  state=$(systemctl is-active "$unit.service" 2>/dev/null)
  if [ "$state" = "active" ]; then ok "$unit active"; else alert "$unit is ${state:-unknown}"; fi
done

pem=$(echo | timeout 15 openssl s_client -connect "$TLS_HOST" 2>/dev/null | openssl x509 2>/dev/null)
if [ -z "$pem" ]; then
  alert "cannot read the certificate served on $TLS_HOST"
else
  end=$(printf '%s\n' "$pem" | openssl x509 -noout -enddate | cut -d= -f2)
  if printf '%s\n' "$pem" | openssl x509 -noout -checkend $((CERT_DAYS * 86400)) >/dev/null; then
    ok "certificate valid until $end"
  else
    alert "certificate expires within ${CERT_DAYS} day(s): $end (certbot renewal?)"
  fi
fi

code=$(curl -sk -o /dev/null -w '%{http_code}' --max-time 10 "$BASE/_gate/")
if [ "$code" = "200" ]; then ok "/_gate/ 200"; else alert "/_gate/ returned ${code:-no answer}, expected 200"; fi

code=$(curl -sk -o /dev/null -w '%{http_code}' --max-time 10 "$BASE/api/days")
if [ "$code" = "401" ]; then ok "unauthenticated /api/days 401"; else alert "unauthenticated /api/days returned ${code:-no answer}, expected 401"; fi

if [ "$failed" = 0 ]; then echo "<6>aion-healthcheck: all checks passed"; else echo "<3>aion-healthcheck: FAILED"; fi
exit "$failed"
