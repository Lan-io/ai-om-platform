#!/bin/sh
# /etc/letsencrypt/renewal-hooks/deploy/reload-nginx.sh  (LAN-156)
# IP certificates are short-lived (about 6 days); certbot renews them automatically.
systemctl reload nginx
