#!/usr/bin/env bash
# Installs or updates VendorShield AI on Ubuntu 24.04:  sudo bash setup.sh YOUR_BUCKET_NAME
# Safe to run again, for example after the public IP changes. Data and accounts are kept.
set -euo pipefail
BUCKET="${1:-}"
REGION="${REGION:-us-east-1}"
MODEL="${MODEL:-us.amazon.nova-2-lite-v1:0}"
HERE="$(cd "$(dirname "$0")" && pwd)"
APP=/opt/vendorshield
ENV_FILE=/etc/vendorshield.env
say() { echo; echo "==> $*"; }

[ "$(id -u)" = 0 ] || { echo "Run it with sudo: sudo bash setup.sh YOUR_BUCKET_NAME"; exit 1; }
[[ "$BUCKET" =~ ^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$ ]] || { echo "Add your bucket name: sudo bash setup.sh YOUR_BUCKET_NAME"; exit 1; }
if [ -z "${PUBLIC_IP:-}" ]; then
  TOKEN=$(curl -sf -m 5 -X PUT http://169.254.169.254/latest/api/token -H "X-aws-ec2-metadata-token-ttl-seconds: 60" || true)
  PUBLIC_IP=$(curl -sf -m 5 -H "X-aws-ec2-metadata-token: $TOKEN" http://169.254.169.254/latest/meta-data/public-ipv4 || true)
fi
[[ "$PUBLIC_IP" =~ ^[0-9]+(\.[0-9]+){3}$ ]] || { echo "This server has no public IP address. Attach an Elastic IP, then run this again."; exit 1; }

say "Installing system packages"
export DEBIAN_FRONTEND=noninteractive
apt-get update -q >/dev/null
apt-get install -y -q python3-venv nginx openssl curl >/dev/null

say "Copying the application"
id vendorshield >/dev/null 2>&1 || useradd --system --home "$APP" --shell /usr/sbin/nologin vendorshield
mkdir -p "$APP/backend/data" /var/www/vendorshield
# systemd opens the log file before it creates LogsDirectory, so the folder must exist first
install -d -o vendorshield -g vendorshield -m 755 /var/log/vendorshield
rm -rf "$APP/backend/app" "$APP/backend/alembic" "$APP/backend/scripts"
cp -r "$HERE"/backend/. "$APP/backend/"
rm -rf /var/www/vendorshield/* && cp -r "$HERE"/web/. /var/www/vendorshield/
chmod -R a+rX "$APP/backend" /var/www/vendorshield

say "Installing Python packages (a few minutes)"
[ -d "$APP/backend/.venv" ] || python3 -m venv "$APP/backend/.venv"
"$APP/backend/.venv/bin/pip" install -q --disable-pip-version-check -r "$APP/backend/requirements.txt"

say "Writing settings"
SECRET=$(sed -n 's/^SECRET_KEY=//p' "$ENV_FILE" 2>/dev/null || true)
[ -n "$SECRET" ] || SECRET=$(openssl rand -hex 32)
umask 077
cat > "$ENV_FILE" <<EOF
ENVIRONMENT=production
SECRET_KEY=$SECRET
COOKIE_SECURE=true
CORS_ORIGINS=https://$PUBLIC_IP
STORAGE_BACKEND=${STORAGE:-s3}
S3_BUCKET=$BUCKET
S3_PREFIX=vendorshield
AI_PROVIDER=${AI:-bedrock}
BEDROCK_MODEL_ID=$MODEL
AWS_REGION=$REGION
EOF
umask 022

run() { (cd "$APP/backend" && set -a && . "$ENV_FILE" && set +a && .venv/bin/python -m "$@"); }
say "Preparing the database"
run scripts.init_db
if ! run scripts.has_users; then
  say "Create your admin account (nothing appears while you type the password)"
  until run scripts.create_admin; do echo "Try again."; done
fi
chown -R vendorshield:vendorshield "$APP/backend/data"
chmod 700 "$APP/backend/data"

say "Setting up HTTPS and the web server"
mkdir -p /etc/vendorshield-tls
if ! openssl x509 -in /etc/vendorshield-tls/cert.pem -noout -checkip "$PUBLIC_IP" 2>/dev/null | grep -q "does match"; then
  openssl req -x509 -newkey rsa:2048 -nodes -days 365 -subj "/CN=$PUBLIC_IP" -addext "subjectAltName=IP:$PUBLIC_IP" \
    -keyout /etc/vendorshield-tls/key.pem -out /etc/vendorshield-tls/cert.pem 2>/dev/null
  chmod 600 /etc/vendorshield-tls/key.pem
fi
sed -e "s#vendorshield\.example\.com;#$PUBLIC_IP;#" -e "s#ssl_certificate  .*#ssl_certificate     /etc/vendorshield-tls/cert.pem;#" \
    -e "s#ssl_certificate_key .*#ssl_certificate_key /etc/vendorshield-tls/key.pem;#" "$HERE/nginx.conf" > /etc/nginx/conf.d/vendorshield.conf
rm -f /etc/nginx/sites-enabled/default
nginx -t 2>/dev/null || nginx -t
cp "$HERE/vendorshield.service" /etc/systemd/system/vendorshield.service
[ "${REHEARSAL:-}" = 1 ] && exit 0
systemctl daemon-reload
systemctl enable -q vendorshield nginx
systemctl restart vendorshield nginx
for _ in $(seq 20); do curl -skf "https://127.0.0.1/api/v1/health" -H "Host: $PUBLIC_IP" >/dev/null && break; sleep 1; done
curl -skf "https://127.0.0.1/api/v1/health" -H "Host: $PUBLIC_IP" >/dev/null || { echo "The application did not start. Send the text below for help:"; systemctl status vendorshield --no-pager -l | head -20; tail -30 /var/log/vendorshield/api.log; exit 1; }

say "Checking AWS access"
run scripts.check_aws || echo "Fix the FAILED lines (IAM role, bucket name or model), then run this script again."

say "Finished. Open https://$PUBLIC_IP"
