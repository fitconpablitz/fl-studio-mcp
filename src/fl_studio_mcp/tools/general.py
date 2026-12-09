"""General and UI tools: undo, windows, snap, notifications."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP


def register_general_tools(mcp: "FastMCP") -> None:
    from fl_studio_mcp.utils.connection import get_connection

    def call(action: str, **params) -> dict:
        return get_connection().call(action, **params)

    @mcp.tool()
    def fl_undo() -> dict:
        """Undo the last action in FL Studio."""
        return call("general.undo")

    @mcp.tool()
    def fl_undo_up() -> dict:
        """Move up one step in the undo history."""
        return call("general.undo_up")

    @mcp.tool()
    def fl_undo_down() -> dict:
        """Move down one step in the undo history."""
        return call("general.undo_down")

    @mcp.tool()
    def fl_safe_to_edit() -> dict:
        """Ask FL Studio whether it is currently safe to edit the project."""
        return call("general.safe_to_edit")

    @mcp.tool()
    def fl_show_window(window: int) -> dict:
        """Show an FL Studio window by its window index (e.g. 0 = playlist)."""
        return call("ui.show_window", window=int(window))

    @mcp.tool()
    def fl_hide_window(window: int) -> dict:
        """Hide an FL Studio window by its window index."""
        return call("ui.hide_window", window=int(window))

    @mcp.tool()
    def fl_focus_window(window: int) -> dict:
        """Focus an FL Studio window by its window index."""
        return call("ui.focus_window", window=int(window))

    @mcp.tool()
    def fl_set_snap_mode(mode: int) -> dict:
        """Set the global snap mode (see FL's snap mode constants)."""
        return call("ui.snap_mode", mode=int(mode))

    @mcp.tool()
    def fl_show_hint(message: str) -> dict:
        """Show a hint message in FL Studio's hint bar."""
        return call("ui.hint", message=message)

    @mcp.tool()
    def fl_version() -> dict:
        """Return the FL Studio version reported by the scripting API."""
        return call("ui.version")
