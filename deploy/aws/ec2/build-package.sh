#!/usr/bin/env bash
# Builds VendorShield-EC2.zip, the file that is uploaded to the server. Run it after "npm run build" in frontend.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
TMP="$(mktemp -d)"; OUT="$TMP/vendorshield-ec2"; mkdir -p "$OUT/backend"
cp -r "$ROOT/frontend/dist" "$OUT/web"
(cd "$ROOT/backend" && tar c --exclude=__pycache__ app alembic alembic.ini scripts requirements.txt) | tar x -C "$OUT/backend"
cp "$ROOT"/deploy/aws/{nginx.conf,vendorshield.service,cloudwatch-agent.json} "$ROOT"/deploy/aws/ec2/{setup.sh,cloudwatch.sh} "$OUT/"
rm -f "$ROOT/VendorShield-EC2.zip"; (cd "$TMP" && zip -qr "$ROOT/VendorShield-EC2.zip" vendorshield-ec2)
rm -rf "$TMP"; echo "Created VendorShield-EC2.zip"
