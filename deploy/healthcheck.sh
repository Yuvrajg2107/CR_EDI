#!/usr/bin/env bash
set -euo pipefail

curl -fsS --max-time 5 http://127.0.0.1:8000/api/v1/overview >/dev/null
curl -fsS --max-time 5 http://127.0.0.1:11434/api/tags >/dev/null
systemctl is-active --quiet chainreaction-forger.service
echo "HEALTHY"

