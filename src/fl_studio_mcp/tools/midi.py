"""Raw MIDI tools that bypass the controller script.

These are useful for quick live tests, MIDI remote-control mappings and any
device that listens directly on the IAC/loopMIDI port.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP


def register_midi_tools(mcp: "FastMCP") -> None:
    from fl_studio_mcp.utils.connection import get_connection

    @mcp.tool()
    def fl_midi_list_ports() -> dict:
        """List MIDI output ports and the port the server is using."""
        connection = get_connection()
        status = connection.get_status()
        return {
            "available_ports": status.get("available_ports", []),
            "selected_port": status.get("port_name"),
            "connected": status.get("connected", False),
            "error": status.get("error"),
        }

    @mcp.tool()
    def fl_midi_note(
        note: int,
        velocity: int = 100,
        channel: int = 0,
        duration: float = 0.1,
    ) -> dict:
        """Send a raw MIDI note on/off pair on the selected port."""
        try:
            get_connection().send_note(
                int(note),
                velocity=int(velocity),
                channel=int(channel),
                duration=float(duration),
            )
        except Exception as exc:  # noqa: BLE001
            return {"error": str(exc)}
        return {"sent": True, "note": int(note), "channel": int(channel)}

    @mcp.tool()
    def fl_midi_cc(control: int, value: int, channel: int = 0) -> dict:
        """Send a raw MIDI control change."""
        try:
            get_connection().send_cc(int(control), int(value), channel=int(channel))
        except Exception as exc:  # noqa: BLE001
            return {"error": str(exc)}
        return {"sent": True, "control": int(control), "value": int(value)}

    @mcp.tool()
    def fl_midi_program_change(program: int, channel: int = 0) -> dict:
        """Send a raw MIDI program change."""
        try:
            get_connection().send_program_change(int(program), channel=int(channel))
        except Exception as exc:  # noqa: BLE001
            return {"error": str(exc)}
        return {"sent": True, "program": int(program)}

    @mcp.tool()
    def fl_midi_all_notes_off(channel: int = 0) -> dict:
        """Send All Notes Off (CC 123) to stop stuck notes."""
        try:
            get_connection().send_all_notes_off(channel=int(channel))
        except Exception as exc:  # noqa: BLE001
            return {"error": str(exc)}
        return {"sent": True, "channel": int(channel)}
