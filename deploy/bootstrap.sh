#!/usr/bin/env bash
set -euo pipefail

# Idempotent Ubuntu 24.04 ARM64 bootstrap for ChainReaction of Innovation
APP_USER="chainreaction"
OPT_DIR="/opt/chainreaction"
VAR_DIR="/var/lib/chainreaction"
ETC_DIR="/etc/chainreaction"

if ! id -u "$APP_USER" >/dev/null 2>&1; then
  sudo useradd --system --create-home --shell /bin/bash "$APP_USER"
fi

sudo apt-get update -y
sudo apt-get install -y python3 python3-venv python3-pip git sqlite3 curl logrotate

sudo mkdir -p "$OPT_DIR" \
  "$VAR_DIR"/{database,documents,cache,checkpoints,uploads,backups} \
  "$ETC_DIR"/{configuration,secrets}

sudo chown -R "$APP_USER:$APP_USER" "$OPT_DIR" "$VAR_DIR"
sudo chown -R root:"$APP_USER" "$ETC_DIR"
sudo chmod 750 "$ETC_DIR" "$ETC_DIR/secrets"

if [ ! -d "$OPT_DIR/.venv" ]; then
  sudo -u "$APP_USER" python3 -m venv "$OPT_DIR/.venv"
fi

if [ -f "$OPT_DIR/requirements.cloud.txt" ]; then
  sudo -u "$APP_USER" "$OPT_DIR/.venv/bin/pip" install --upgrade pip
  sudo -u "$APP_USER" "$OPT_DIR/.venv/bin/pip" install -r "$OPT_DIR/requirements.cloud.txt"
fi

echo "Ubuntu ARM64 bootstrap complete."

