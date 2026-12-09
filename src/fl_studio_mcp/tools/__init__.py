"""MCP tool registration grouped by FL Studio domain."""

from __future__ import annotations

from fl_studio_mcp.tools.api import register_api_tools
from fl_studio_mcp.tools.arrangement import register_arrangement_tools
from fl_studio_mcp.tools.channels import register_channel_tools
from fl_studio_mcp.tools.composition import register_composition_tools
from fl_studio_mcp.tools.general import register_general_tools
from fl_studio_mcp.tools.midi import register_midi_tools
from fl_studio_mcp.tools.mixer import register_mixer_tools
from fl_studio_mcp.tools.patterns import register_pattern_tools
from fl_studio_mcp.tools.playlist import register_playlist_tools
from fl_studio_mcp.tools.plugins import register_plugin_tools
from fl_studio_mcp.tools.project import register_project_tools
from fl_studio_mcp.tools.transport import register_transport_tools

__all__ = [
    "register_api_tools",
    "register_arrangement_tools",
    "register_channel_tools",
    "register_composition_tools",
    "register_general_tools",
    "register_midi_tools",
    "register_mixer_tools",
    "register_pattern_tools",
    "register_playlist_tools",
    "register_plugin_tools",
    "register_project_tools",
    "register_transport_tools",
]
