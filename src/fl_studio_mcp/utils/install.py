"""Install the FL Studio controller script into FL's Hardware folder."""

from __future__ import annotations

from importlib import resources

from fl_studio_mcp.utils.midi_connection import get_fl_hardware_dir

CONTROLLER_NAME = "device_FLStudioMCP.py"
CONTROLLER_LABEL = "FL Studio MCP Controller"


def packaged_controller_text() -> str:
    return (
        resources.files("fl_studio_mcp.controller")
        .joinpath(CONTROLLER_NAME)
        .read_text(encoding="utf-8")
    )


def install_controller() -> dict:
    """Copy the packaged controller script into FL Studio's Hardware folder."""
    hardware_dir = get_fl_hardware_dir()
    hardware_dir.mkdir(parents=True, exist_ok=True)

    target = hardware_dir / CONTROLLER_NAME
    text = packaged_controller_text()
    target.write_text(text, encoding="utf-8")

    return {
        "installed": True,
        "path": str(target),
        "controller_name": CONTROLLER_LABEL,
        "next_steps": [
            "In FL Studio open Options > MIDI settings.",
            "Select the IAC Driver input port.",
            "Enable it and choose 'FL Studio MCP Controller' as the controller type.",
            "Click 'Refresh device list' if the controller does not appear yet.",
            "Then call fl_connect / fl_health from the MCP client.",
        ],
    }
