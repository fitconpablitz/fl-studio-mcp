"""Generic FL Studio API access for full coverage of the scripting API."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP

ALLOWED_MODULES = [
    "arrangement",
    "channels",
    "general",
    "midi",
    "mixer",
    "patterns",
    "playlist",
    "plugins",
    "transport",
    "ui",
]


def register_api_tools(mcp: "FastMCP") -> None:
    from fl_studio_mcp.utils.connection import get_connection

    def call(action: str, **params) -> dict:
        return get_connection().call(action, **params)

    @mcp.tool()
    def fl_api_modules() -> dict:
        """List the FL Studio API modules reachable through the bridge."""
        return {"modules": ALLOWED_MODULES}

    @mcp.tool()
    def fl_api_list(module: str) -> dict:
        """List every callable function of an FL Studio API module.

        Use this to discover functions that do not have a dedicated tool yet,
        then call them with fl_api_call.
        """
        return call("api.list", module=module)

    @mcp.tool()
    def fl_api_call(
        module: str,
        function: str,
        args: list | None = None,
        kwargs: dict | None = None,
    ) -> dict:
        """Call any whitelisted FL Studio API function directly.

        Examples:
            module="transport", function="markerJumpJog", args=[1]
            module="general", function="getRecPPQ"
            module="playlist", function="scrollTo", args=[0, 30, 16, 8]

        This is the escape hatch that gives full coverage of the FL Studio
        Python API without waiting for a dedicated tool.
        """
        return call(
            "api.call",
            module=module,
            function=function,
            args=args or [],
            kwargs=kwargs or {},
        )
