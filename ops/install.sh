#!/usr/bin/env bash
# JCA-DPRS – one-command installer for a fresh Ubuntu server (22.04 or newer).
#
#   curl -fsSL https://raw.githubusercontent.com/mascuud11456/jigjiga-city-district-performance-reporting-system/main/ops/install.sh -o install.sh
#   sudo bash install.sh                         # uses <server-ip>.sslip.io as the web address
#   sudo bash install.sh --domain dprs.example.et --email it@example.et
#
# Options:
#   --domain NAME     web address (its DNS A record must point to this server).
#                     Default: <ip-with-dashes>.sslip.io, which works with no DNS set-up.
#   --email ADDRESS   e-mail for Let's Encrypt expiry notices (optional).
#   --vercel URL      also allow a Vercel front-end at URL (e.g. https://name.vercel.app).
#   --dir PATH        install folder (default /opt/jca-dprs).
#
# What it does: swap file, Docker, firewall (22/80/443), downloads the code, makes new
# secrets and .env, gets a free HTTPS certificate, builds and starts everything, then
# creates the first System Administrator. Safe to run again: existing secrets and .env are kept.
set -euo pipefail

REPO_URL="https://github.com/mascuud11456/jigjiga-city-district-performance-reporting-system.git"
DIR=/opt/jca-dprs
DOMAIN=""
EMAIL=""
VERCEL=""

while [ $# -gt 0 ]; do
  case "$1" in
    --domain) DOMAIN="${2:?}"; shift 2 ;;
    --email)  EMAIL="${2:?}"; shift 2 ;;
    --vercel) VERCEL="${2%/}"; shift 2 ;;
    --dir)    DIR="${2:?}"; shift 2 ;;
    -h|--help) sed -n '2,18p' "$0"; exit 0 ;;
    *) echo "Unknown option: $1" >&2; exit 1 ;;
  esac
done

step() { printf '\n\033[1;32m==> %s\033[0m\n' "$*"; }
fail() { printf '\n\033[1;31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || fail "Run as root:  sudo bash install.sh"
. /etc/os-release
[ "${ID:-}" = "ubuntu" ] || fail "This installer is for Ubuntu (found: ${PRETTY_NAME:-unknown})."
export DEBIAN_FRONTEND=noninteractive

# ---------------------------------------------------------------------------------------
step "1/9  Swap file (extra memory for building)"
if [ "$(swapon --show --noheadings | wc -l)" -eq 0 ]; then
  fallocate -l 4G /swapfile || dd if=/dev/zero of=/swapfile bs=1M count=4096
  chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile
  grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
  echo "4 GB swap added."
else
  echo "Swap already present."
fi

# ---------------------------------------------------------------------------------------
step "2/9  System updates and Docker"
apt-get update -q
apt-get install -y -q ca-certificates curl git openssl ufw
if ! docker compose version >/dev/null 2>&1; then
  if ! apt-get install -y -q docker.io docker-compose-v2; then
    echo "Ubuntu packages not available – installing Docker from docker.com"
    curl -fsSL https://get.docker.com | sh
  fi
fi
systemctl enable --now docker
docker compose version >/dev/null || fail "Docker Compose is not working."
docker --version

# ---------------------------------------------------------------------------------------
step "3/9  Firewall: allow SSH (22), HTTP (80), HTTPS (443)"
ufw allow 22/tcp >/dev/null
ufw allow 80/tcp >/dev/null
ufw allow 443/tcp >/dev/null
ufw --force enable >/dev/null
ufw status | head -8

# ---------------------------------------------------------------------------------------
step "4/9  Download the application to $DIR"
if [ -d "$DIR/.git" ]; then
  git -C "$DIR" pull --ff-only
else
  git clone --depth 1 "$REPO_URL" "$DIR"
fi
cd "$DIR"

# ---------------------------------------------------------------------------------------
step "5/9  Web address"
IP="$(curl -fsS -4 https://api.ipify.org 2>/dev/null || hostname -I | awk '{print $1}')"
[ -n "$IP" ] || fail "Could not find this server's IP address."
[ -n "$DOMAIN" ] || DOMAIN="$(echo "$IP" | tr . -).sslip.io"
echo "Server IP:   $IP"
echo "Web address: https://$DOMAIN"

# ---------------------------------------------------------------------------------------
step "6/9  Secrets and settings (.env)"
mkdir -p /srv/jca-backups
if [ ! -f secrets/pg_superuser_password ]; then
  GEN="$(bash ops/gen-secrets.sh)"
else
  echo "secrets/ already exists – keeping it."
  GEN=""
fi
if [ ! -f .env ]; then
  [ -n "$GEN" ] || fail "secrets/ exists but .env is missing – restore .env from your safe copy."
  ORIGINS="https://$DOMAIN"
  [ -z "$VERCEL" ] || ORIGINS="$ORIGINS,$VERCEL"
  umask 077
  cp .env.example .env
  set_env() { grep -v "^$1=" .env > .env.new || true; printf '%s=%s\n' "$1" "$2" >> .env.new; mv .env.new .env; }
  for k in DJANGO_SECRET_KEY POSTGRES_PASSWORD JCA_FILE_ENCRYPTION_KEY; do
    set_env "$k" "$(echo "$GEN" | sed -n "s/^$k=//p")"
  done
  set_env DJANGO_ALLOWED_HOSTS "$DOMAIN"
  set_env DJANGO_CSRF_TRUSTED_ORIGINS "$ORIGINS"
  set_env JCA_PUBLIC_BASE_URL "https://$DOMAIN"
  set_env BACKUP_HOST_DIR /srv/jca-backups
  set_env OFFSITE_REMOTE ""
  # No mail server yet: e-mails go to the backend log. Set EMAIL_* and change this later.
  set_env DJANGO_EMAIL_BACKEND django.core.mail.backends.console.EmailBackend
  chmod 600 .env
  echo ".env written."
else
  echo ".env already exists – keeping it."
fi

# ---------------------------------------------------------------------------------------
step "7/9  Free HTTPS certificate (Let's Encrypt)"
if docker compose run --rm --no-deps --entrypoint test certbot -f /etc/letsencrypt/live/dprs/fullchain.pem 2>/dev/null; then
  echo "Certificate already present."
else
  docker compose stop nginx >/dev/null 2>&1 || true
  # A temporary web server answers the Let's Encrypt check on port 80.
  docker compose run -d --rm --no-deps --name jca-acme -p 80:80 --entrypoint sh nginx -c \
    'printf "events{} http{server{listen 80; location /.well-known/acme-challenge/ {root /var/www/certbot;}}}" > /tmp/a.conf && exec nginx -c /tmp/a.conf -g "daemon off;"' >/dev/null
  sleep 3
  if [ -n "$EMAIL" ]; then MAIL=(--email "$EMAIL"); else MAIL=(--register-unsafely-without-email); fi
  set +e
  docker compose run --rm --no-deps --entrypoint certbot certbot certonly --webroot -w /var/www/certbot \
    -d "$DOMAIN" --cert-name dprs --agree-tos --non-interactive "${MAIL[@]}"
  rc=$?
  set -e
  docker stop jca-acme >/dev/null 2>&1 || true
  [ $rc -eq 0 ] || fail "Could not get a certificate for $DOMAIN. Check that port 80 is open and the address points to $IP, then run this script again."
fi

# ---------------------------------------------------------------------------------------
step "8/9  Build and start (first time takes 10–20 minutes)"
docker compose build
docker compose up -d
echo "Waiting for the application to become healthy..."
for _ in $(seq 1 60); do
  if [ "$(docker inspect -f '{{.State.Health.Status}}' jca-dprs-backend-1 2>/dev/null)" = "healthy" ]; then break; fi
  sleep 10
done
docker compose ps

# ---------------------------------------------------------------------------------------
step "9/9  First System Administrator account"
HAS_ADMIN="$(docker compose exec -T backend python manage.py shell -c '
from apps.accounts.models import User
from apps.common.dbctx import system_context
with system_context():
    print("yes" if User.objects.filter(role="admin").exists() else "no")' 2>/dev/null | tail -1)"
if [ "$HAS_ADMIN" = "yes" ]; then
  echo "An administrator account already exists."
else
  echo "Choose a user name and a strong password (at least 12 characters)."
  echo "The password is NOT shown while you type – that is normal."
  read -r -p "Administrator user name [admin]: " ADMIN_USER </dev/tty
  ADMIN_USER="${ADMIN_USER:-admin}"
  docker compose exec backend python manage.py create_user --username "$ADMIN_USER" --role admin
fi

cat <<DONE

====================================================================================
 JCA-DPRS is installed.

   Open:   https://$DOMAIN
   Log in with the administrator account. At first login you set up the
   authenticator app (Google Authenticator / Microsoft Authenticator).

 IMPORTANT – keep these safe (copy them to a USB stick kept in a locked safe):
   $DIR/.env
   $DIR/secrets/
 Without JCA_FILE_ENCRYPTION_KEY (in .env) and secrets/backup_passphrase the
 encrypted files and backups can never be opened.

 Districts, sectors and indicators are NOT loaded yet: send the official list first.
====================================================================================
DONE
