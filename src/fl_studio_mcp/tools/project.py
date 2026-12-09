"""Connection, installation and project file tools."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP


def register_project_tools(mcp: "FastMCP") -> None:
    from fl_studio_mcp.utils import host
    from fl_studio_mcp.utils.connection import get_connection, reset_connection
    from fl_studio_mcp.utils.install import install_controller

    @mcp.tool()
    def fl_connect() -> dict:
        """Open (or reopen) the MIDI bridge to FL Studio."""
        reset_connection()
        connection = get_connection()
        try:
            connection.ensure_connected()
        except Exception as exc:  # noqa: BLE001
            return {"connected": False, "error": str(exc)}
        return {
            "connected": True,
            "port_name": connection.get_status().get("port_name"),
        }

    @mcp.tool()
    def fl_connection_status() -> dict:
        """Return the MIDI bridge status, ports and controller install state."""
        connection = get_connection()
        try:
            connection.ensure_connected()
        except Exception:
            pass
        return connection.get_status()

    @mcp.tool()
    def fl_health() -> dict:
        """Full diagnostic: MIDI port, controller install and script response."""
        connection = get_connection()
        try:
            connection.ensure_connected()
        except Exception:
            pass
        status = connection.get_status()
        health = {
            "midi_port_open": status.get("connected", False),
            "port_name": status.get("port_name"),
            "available_ports": status.get("available_ports", []),
            "controller_installed": status.get("controller_installed", False),
            "controller_path": (
                f"{status.get('hardware_dir')}/device_FLStudioMCP.py"
            ),
            "fl_running": host.fl_is_running(),
        }

        if not health["midi_port_open"]:
            health["bridge"] = "not connected"
            health["error"] = status.get("error")
            return health

        ping = connection.send_command("ping", timeout=3.0)
        if ping.get("success"):
            health["bridge"] = "ok"
            health["fl_version"] = ping.get("version")
            health["ticks_per_bar"] = ping.get("ticks_per_bar")
            health["ticks_per_beat"] = ping.get("ticks_per_beat")
        else:
            health["bridge"] = "no response"
            health["error"] = ping.get("error")
        return health

    @mcp.tool()
    def fl_install_controller() -> dict:
        """Install the FL Studio controller script into FL's Hardware folder."""
        try:
            return install_controller()
        except Exception as exc:  # noqa: BLE001
            return {"error": str(exc)}

    @mcp.tool()
    def fl_project_save() -> dict:
        """Save the current project (macOS Cmd+S via AppleScript)."""
        return host.save_project()

    @mcp.tool()
    def fl_project_open(path: str) -> dict:
        """Open an .flp project with FL Studio (macOS ``open``)."""
        if not path or not path.strip():
            return {"error": "path is required"}
        return host.open_project(path)

    @mcp.tool()
    def fl_focus_fl_studio() -> dict:
        """Bring FL Studio to the foreground (macOS)."""
        return host.focus_fl()
