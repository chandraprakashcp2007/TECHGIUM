#!/usr/bin/env bash
# Prepare an Ubuntu 24.04 server and start HEALTHHALO with HTTPS. Safe to run again: it never
# replaces settings, keys or data. Run as root from a clone: bash deploy/server/setup.sh
#   HH_SITE   web address; default: the server's public IP as <ip>.sslip.io
#   HH_ADMIN  username that becomes administrator; default: owner
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run this as root."; exit 1; }
app=$(cd "$(dirname "$0")/../.." && pwd)
cd "$app"

if ! docker compose version >/dev/null 2>&1; then
  apt-get update -q
  DEBIAN_FRONTEND=noninteractive apt-get install -yq docker.io docker-compose-v2 docker-buildx curl openssl
fi

# Building needs more memory than the smallest servers have.
if [ "$(awk '/MemTotal/ {print $2}' /proc/meminfo)" -lt 4000000 ] && [ "$(wc -l < /proc/swaps)" -lt 2 ]; then
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap -q /swapfile && swapon /swapfile
  echo "/swapfile none swap sw 0 0" >> /etc/fstab
fi

# Oracle's Ubuntu images block every port except SSH inside the server too.
if [ -f /etc/iptables/rules.v4 ] && ! grep -q "dport 443" /etc/iptables/rules.v4; then
  for port in 443 80; do
    iptables -I INPUT 1 -p tcp --dport "$port" -m conntrack --ctstate NEW -j ACCEPT
    sed -i "0,/^-A INPUT/s//-A INPUT -p tcp -m conntrack --ctstate NEW -m tcp --dport $port -j ACCEPT\n-A INPUT/" /etc/iptables/rules.v4
  done
fi

if [ ! -f .env ]; then
  if [ -z "${HH_SITE:-}" ]; then
    ip=$(curl -fsS --retry 5 https://checkip.amazonaws.com)
    HH_SITE="${ip//./-}.sslip.io"
  fi
  umask 077
  cat > .env <<EOF
HEALTHHALO_SECRET_KEY=$(openssl rand -base64 32 | tr '+/' '-_')
HEALTHHALO_SIGNIN=app
HEALTHHALO_INVITE=$(openssl rand -hex 16)
HEALTHHALO_ADMIN_USER=${HH_ADMIN:-owner}
HEALTHHALO_PUBLIC_URL=https://$HH_SITE
HEALTHHALO_HOSTS=$HH_SITE
HH_SITE=$HH_SITE
HH_TAG=none
EOF
  umask 022
fi

# The proxy needs both web ports. Another program may hold one for a moment while a server starts.
if [ -z "$(docker ps -q --filter name=healthhalo-caddy)" ]; then
  busy() { ss -Hltnp "( sport = :80 or sport = :443 )"; }
  for _ in $(seq 30); do [ -z "$(busy)" ] && break; sleep 2; done
  if [ -n "$(busy)" ]; then
    echo "Port 80 or 443 is used by another program. Stop it, then run this again:"
    busy
    exit 1
  fi
fi

ln -sf "$app/deploy/server/hh" /usr/local/bin/hh
install -d -m 700 /var/backups/healthhalo
for unit in backup watch; do
  when=$([ $unit = backup ] && echo "OnCalendar=daily" || echo "OnUnitActiveSec=5min")
  printf '[Unit]\nDescription=HEALTHHALO %s\n[Service]\nType=oneshot\nExecStart=/usr/local/bin/hh %s\n' $unit $unit \
    > /etc/systemd/system/healthhalo-$unit.service
  printf '[Unit]\nDescription=HEALTHHALO %s\n[Timer]\nOnBootSec=15min\n%s\nPersistent=true\n[Install]\nWantedBy=timers.target\n' $unit "$when" \
    > /etc/systemd/system/healthhalo-$unit.timer
done
systemctl daemon-reload
hh deploy "$(git rev-parse HEAD)"
systemctl enable --now healthhalo-backup.timer healthhalo-watch.timer
hh status
echo "Run 'sudo hh invite' to see the invitation code. It is needed to open the first account."
