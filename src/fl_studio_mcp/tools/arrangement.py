"""Arrangement tools: playlist markers and song sections."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP

DEFAULT_SECTIONS = [
    {"name": "Intro", "bars": 4},
    {"name": "Chorus", "bars": 4},
    {"name": "Bridge", "bars": 4},
    {"name": "Chorus", "bars": 4},
    {"name": "Outro", "bars": 4},
]


def register_arrangement_tools(mcp: "FastMCP") -> None:
    from fl_studio_mcp.utils.connection import get_connection

    def call(action: str, **params) -> dict:
        return get_connection().call(action, **params)

    @mcp.tool()
    def fl_arrangement_add_marker(
        name: str,
        bar: float | None = None,
        ticks: int | None = None,
    ) -> dict:
        """Add a time marker to the playlist at a bar (or absolute tick)."""
        params: dict = {"name": name}
        if ticks is not None:
            params["ticks"] = int(ticks)
        else:
            params["bar"] = 0.0 if bar is None else float(bar)
        return call("arrangement.add_marker", **params)

    @mcp.tool()
    def fl_arrangement_add_markers(markers: list[dict]) -> dict:
        """Add several markers at once.

        Each marker is a dict: {"name": "Intro", "bar": 0} or
        {"name": "Verse", "ticks": 1536}.
        """
        return call("arrangement.add_markers", markers=markers)

    @mcp.tool()
    def fl_create_arrangement_structure(
        sections: list[dict] | None = None,
        start_bar: float = 0,
    ) -> dict:
        """Create sequential song sections as playlist markers.

        Each section is {"name": "Intro", "bars": 4}. Markers are placed at
        cumulative bar positions: the first at start_bar, then after each
        previous section's length (default 4/4: 4 bars each, 384 ticks/bar).

        The default structure is Intro 4, Chorus 4, Bridge 4, Chorus 4, Outro 4.
        """
        chosen = sections if sections is not None else DEFAULT_SECTIONS
        return call(
            "arrangement.sections",
            sections=chosen,
            start_bar=float(start_bar),
        )

    @mcp.tool()
    def fl_arrangement_list_markers() -> dict:
        """List playlist time markers by probing arrangement.getMarkerName."""
        result = call("arrangement.markers")
        markers = result.get("markers")
        if isinstance(markers, list):
            # Older controller builds probed past the last marker and returned
            # empty names; keep only real markers.
            result["markers"] = [m for m in markers if m.get("name")]
            result["count"] = len(result["markers"])
        return result

    @mcp.tool()
    def fl_arrangement_time(snap: int = 0) -> dict:
        """Return the current arrangement time as ticks plus a B:S:T hint."""
        return call("arrangement.time", snap=int(snap))
