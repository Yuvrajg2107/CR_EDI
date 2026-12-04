#!/usr/bin/env bash
set -euo pipefail

# Install official Ollama ARM64 and bind strictly to loopback 127.0.0.1:11434
if ! command -v ollama >/dev/null 2>&1; then
  curl -fsSL https://ollama.com/install.sh | sh
fi

sudo mkdir -p /etc/systemd/system/ollama.service.d
cat <<'EOF' | sudo tee /etc/systemd/system/ollama.service.d/override.conf >/dev/null
[Service]
Environment="OLLAMA_HOST=127.0.0.1:11434"
Environment="OLLAMA_MAX_LOADED_MODELS=1"
Environment="OLLAMA_NUM_PARALLEL=1"
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now ollama

ollama pull qwen3:4b
ollama pull qwen2.5:1.5b
ollama list

