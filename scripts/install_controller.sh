#!/usr/bin/env bash
# Install the FL Studio MCP controller and piano-roll scripts into FL Studio.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${ROOT}/.venv/bin/python"

if [ ! -x "${PYTHON}" ]; then
  echo "Virtualenv not found at ${ROOT}/.venv"
  echo "Create it first: python3 -m venv .venv && .venv/bin/pip install -e ."
  exit 1
fi

"${PYTHON}" - <<'PY'
from fl_studio_mcp.utils.install import install_all

result = install_all()
controller = result["controller"]
piano_roll = result["piano_roll"]

print(f"Controller installed: {controller['path']}")
print(f"Piano roll script installed: {piano_roll['path']}")
print()
print("Next steps:")
print("1. FL Studio > Options > MIDI settings: enable the IAC Driver input")
print("   and choose 'FL Studio MCP Controller'.")
print("2. Open a channel's Piano roll and run Tools > Scripting > ComposeWithLLM once.")
print("3. Keep the piano roll focused; the MCP sends Cmd+Opt+Y to run it again.")
PY
