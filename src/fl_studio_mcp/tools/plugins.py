"""Plugin tools: parameters, presets and colors for existing plugins."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP


def register_plugin_tools(mcp: "FastMCP") -> None:
    from fl_studio_mcp.utils.connection import get_connection

    def call(action: str, **params) -> dict:
        return get_connection().call(action, **params)

    @mcp.tool()
    def fl_plugin_is_valid(index: int, slot_index: int = -1) -> dict:
        """Check whether a plugin exists at a channel/mixer slot.

        index: channel index, or mixer track index when slot_index >= 0.
        slot_index: effect slot (-1 means the channel's instrument).
        """
        return call("plugins.valid", index=int(index), slot_index=int(slot_index))

    @mcp.tool()
    def fl_plugin_info(index: int, slot_index: int = -1) -> dict:
        """Return plugin name and parameter count for a channel/instrument or FX slot."""
        return call("plugins.info", index=int(index), slot_index=int(slot_index))

    @mcp.tool()
    def fl_plugin_list_params(
        index: int,
        slot_index: int = -1,
        max_params: int = 100,
    ) -> dict:
        """List plugin parameters (index, name, normalized value, display string)."""
        return call(
            "plugins.params",
            index=int(index),
            slot_index=int(slot_index),
            max_params=int(max_params),
        )

    @mcp.tool()
    def fl_plugin_get_param(
        index: int,
        param_index: int,
        slot_index: int = -1,
    ) -> dict:
        """Read one plugin parameter by index."""
        return call(
            "plugins.get_param",
            index=int(index),
            slot_index=int(slot_index),
            param_index=int(param_index),
        )

    @mcp.tool()
    def fl_plugin_set_param(
        index: int,
        param_index: int,
        value: float,
        slot_index: int = -1,
    ) -> dict:
        """Set one plugin parameter to a normalized value (0.0 - 1.0)."""
        return call(
            "plugins.set_param",
            index=int(index),
            slot_index=int(slot_index),
            param_index=int(param_index),
            value=float(value),
        )

    @mcp.tool()
    def fl_plugin_next_preset(index: int, slot_index: int = -1) -> dict:
        """Load the next preset of a plugin."""
        return call("plugins.preset_next", index=int(index), slot_index=int(slot_index))

    @mcp.tool()
    def fl_plugin_prev_preset(index: int, slot_index: int = -1) -> dict:
        """Load the previous preset of a plugin."""
        return call("plugins.preset_prev", index=int(index), slot_index=int(slot_index))

    @mcp.tool()
    def fl_plugin_preset_count(index: int, slot_index: int = -1) -> dict:
        """Return how many presets a plugin exposes."""
        return call("plugins.preset_count", index=int(index), slot_index=int(slot_index))
