#!/usr/bin/env bash
# Sends the application logs to CloudWatch:  sudo bash cloudwatch.sh
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
curl -sfo /tmp/cwagent.deb https://amazoncloudwatch-agent.s3.amazonaws.com/ubuntu/amd64/latest/amazon-cloudwatch-agent.deb
dpkg -i -E /tmp/cwagent.deb
cp "$HERE/cloudwatch-agent.json" /opt/aws/amazon-cloudwatch-agent/etc/vendorshield.json
/opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl -a fetch-config -m ec2 -s -c file:/opt/aws/amazon-cloudwatch-agent/etc/vendorshield.json
echo "Logs will appear in CloudWatch under /vendorshield/ in a few minutes."
