#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

# Python venv with project dependencies (idempotent).
if [[ ! -d .venv ]]; then
  python3 -m venv .venv
fi
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
.venv/bin/pip install pyright

# Placeholder SSH key files for inventory path-resolution tests (no real credentials).
mkdir -p "${HOME}/.ssh"
chmod 700 "${HOME}/.ssh"
for key in nmclaw_rsa nmclaw_ecdsa; do
  if [[ ! -f "${HOME}/.ssh/${key}" ]]; then
    touch "${HOME}/.ssh/${key}"
    chmod 600 "${HOME}/.ssh/${key}"
  fi
done

echo "[cloud-agent-install] Python $(.venv/bin/python --version)"
echo "[cloud-agent-install] Dependencies installed in ${ROOT}/.venv"
