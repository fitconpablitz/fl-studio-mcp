#!/usr/bin/env bash
# Install the FL Studio MCP controller script into FL Studio's Hardware folder.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${ROOT}/.venv/bin/python"

if [ ! -x "${PYTHON}" ]; then
  echo "Virtualenv not found at ${ROOT}/.venv"
  echo "Create it first: python3 -m venv .venv && .venv/bin/pip install -e ."
  exit 1
fi

"${PYTHON}" - <<'PY'
from fl_studio_mcp.utils.install import install_controller

result = install_controller()
print(f"Installed: {result['path']}")
print("Next: FL Studio > Options > MIDI settings > select the IAC Driver input,")
print("enable it and choose 'FL Studio MCP Controller'.")
PY
