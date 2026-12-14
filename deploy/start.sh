#!/bin/bash
# Fresh Ubuntu 24.04 ECS only. Run as root from the checked-out repository.
set -euo pipefail
cd "$(dirname "$0")"
export DEBIAN_FRONTEND=noninteractive
apt-get -o Acquire::Retries=4 update
apt-get -o Acquire::Retries=4 install -y docker.io docker-compose-v2 curl openssl
systemctl enable --now docker
if [ ! -f .env ]; then
    ip=$(curl -4fsS --retry 5 --max-time 10 https://api.ipify.org)
    python3 -c 'import ipaddress,sys; assert ipaddress.IPv4Address(sys.argv[1]).is_global' "$ip"
    umask 077
    printf 'SITE=%s.sslip.io\nPG_PASS=%s\nSESSION_KEY=%s\n' "$ip" "$(openssl rand -hex 24)" "$(openssl rand -hex 32)" > .env.tmp
    mv .env.tmp .env
fi
for delay in 10 30 60; do
    if docker compose -p srdp up -d --build; then exit 0; fi
    sleep "$delay"
done
exit 1
