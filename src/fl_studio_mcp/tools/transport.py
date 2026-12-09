"""Transport tools: playback, position, loop, tempo and markers."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP


def register_transport_tools(mcp: "FastMCP") -> None:
    from fl_studio_mcp.utils.connection import get_connection

    def call(action: str, **params) -> dict:
        return get_connection().call(action, **params)

    @mcp.tool()
    def fl_transport_play() -> dict:
        """Start playback in FL Studio."""
        return call("transport.play")

    @mcp.tool()
    def fl_transport_stop() -> dict:
        """Stop playback in FL Studio."""
        return call("transport.stop")

    @mcp.tool()
    def fl_transport_record() -> dict:
        """Toggle recording in FL Studio."""
        return call("transport.record")

    @mcp.tool()
    def fl_transport_status() -> dict:
        """Return playing/recording state, position and loop mode."""
        return call("transport.status")

    @mcp.tool()
    def fl_transport_set_position(ticks: int) -> dict:
        """Set the playhead using absolute song ticks (PPQ ticks since start)."""
        return call("transport.set_position", ticks=int(ticks))

    @mcp.tool()
    def fl_transport_set_bar(bar: float) -> dict:
        """Set the playhead by bar number (bar 0 is the song start)."""
        return call("transport.set_position_bar", bar=float(bar))

    @mcp.tool()
    def fl_transport_length() -> dict:
        """Return the song length in milliseconds, seconds, ticks and bars."""
        return call("transport.length")

    @mcp.tool()
    def fl_transport_set_loop_mode(mode: str) -> dict:
        """Set loop mode: 'song' or 'pattern'."""
        return call("transport.set_loop_mode", mode=mode)

    @mcp.tool()
    def fl_transport_set_speed(speed: float) -> dict:
        """Set playback speed multiplier (1.0 = normal)."""
        return call("transport.set_speed", speed=float(speed))

    @mcp.tool()
    def fl_transport_global(command: int, flags: int = 0) -> dict:
        """Send a ``transport.globalTransport`` command id.

        Use this for commands without a dedicated tool (play/pause, metronome,
        count-in, etc.). ``flags`` defaults to 0 (GT_All is used by the server
        when flags is 0).
        """
        payload = {"command": int(command)}
        if flags:
            payload["flags"] = int(flags)
        return call("transport.global", **payload)

    @mcp.tool()
    def fl_transport_jump_marker(delta: int = 1, select: bool = False) -> dict:
        """Jump to a marker relative to the current one (delta -1 = previous)."""
        return call("transport.jump_marker", delta=int(delta), select=bool(select))

    @mcp.tool()
    def fl_transport_marker_name(index: int) -> dict:
        """Return the name of the playlist marker at an absolute index."""
        return call("transport.marker_name", index=int(index))
