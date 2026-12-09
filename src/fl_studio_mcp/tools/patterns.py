"""Pattern tools: list, select, rename, color, clone and groups."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP


def register_pattern_tools(mcp: "FastMCP") -> None:
    from fl_studio_mcp.utils.connection import get_connection

    def call(action: str, **params) -> dict:
        return get_connection().call(action, **params)

    @mcp.tool()
    def fl_patterns_list() -> dict:
        """List all patterns with name, color, length and selection state."""
        return call("patterns.list")

    @mcp.tool()
    def fl_pattern_select(index: int) -> dict:
        """Jump to a pattern (1-based index)."""
        return call("patterns.select", index=int(index))

    @mcp.tool()
    def fl_pattern_set_name(index: int, name: str) -> dict:
        """Rename a pattern."""
        return call("patterns.set_name", index=int(index), name=name)

    @mcp.tool()
    def fl_pattern_set_color(index: int, red: int, green: int, blue: int) -> dict:
        """Set a pattern color (0-255 per channel)."""
        return call(
            "patterns.set_color",
            index=int(index),
            r=int(red),
            g=int(green),
            b=int(blue),
        )

    @mcp.tool()
    def fl_pattern_clone(index: int, name: str | None = None) -> dict:
        """Clone a pattern, optionally renaming the clone."""
        params = {"index": int(index)}
        if name is not None:
            params["name"] = name
        return call("patterns.clone", **params)

    @mcp.tool()
    def fl_pattern_groups() -> dict:
        """List pattern groups and which patterns belong to each."""
        return call("patterns.groups")
