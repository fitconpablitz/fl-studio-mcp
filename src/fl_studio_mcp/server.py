"""FL Studio MCP server.

Control FL Studio live from an MCP client. Two layers:

- MIDI + JSON bridge: the server writes commands next to the
  ``FL Studio MCP Controller`` script, triggers it with MIDI note 127 and reads
  the JSON response. This drives the full FL Studio Python API (transport,
  mixer, channels, patterns, playlist, markers, plugins, UI).
- Raw MIDI: direct note/CC output on the IAC / loopMIDI port for live tests and
  MIDI remote-control mappings.

Requires FL Studio running with the IAC Driver input assigned to the controller
script, and the IAC Driver online in macOS Audio MIDI Setup.
"""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from fl_studio_mcp.tools import (
    register_api_tools,
    register_arrangement_tools,
    register_channel_tools,
    register_composition_tools,
    register_general_tools,
    register_midi_tools,
    register_mixer_tools,
    register_pattern_tools,
    register_playlist_tools,
    register_plugin_tools,
    register_project_tools,
    register_transport_tools,
)
from fl_studio_mcp.utils.connection import get_connection

mcp = FastMCP(
    name="fl-studio-mcp",
    instructions="""
FL Studio MCP server for FL Studio 2026 on macOS.

Architecture: the server talks to FL Studio through a MIDI controller script
installed in FL Studio's Settings/Hardware/FLStudioMCP folder. Commands travel
as JSON files, triggered by MIDI note 127 over the IAC Driver. No FL-side
network server is required.

Tool groups:
- Project: fl_connect, fl_health, fl_install_controller, save/open/focus.
- Transport: play, stop, record, position, loop, speed, markers.
- Mixer: tracks, volume, pan, mute/solo/arm, routing, names, colors.
- Channels: channel rack properties, notes, step sequencer, mixer routing.
- Patterns: list, select, rename, color, clone, groups.
- Playlist: tracks, live clips, mute/solo, grouping plan.
- Arrangement: time markers and sequential song sections by bars.
- Plugins: parameters, presets, colors for existing plugins.
- Composition: piano roll notes, chords, melodies and harmonies (ComposeWithLLM).
- API: fl_api_list + fl_api_call give direct access to every FL Studio API
  function when no dedicated tool exists.

Limitations:
- Cannot load new plugins or create patterns programmatically.
- Playlist track grouping has no API setter; use the plan returned by
  fl_playlist_group_tracks and apply it in FL Studio's track menu.
- fl_project_save uses Cmd+S via AppleScript and needs Accessibility permission.
""",
)


@mcp.resource("fl://status")
def fl_status_resource() -> str:
    """Current MIDI bridge status."""
    connection = get_connection()
    status = connection.get_status()
    if status.get("connected"):
        return f"MIDI bridge open on '{status.get('port_name')}'"
    return f"Not connected: {status.get('error')}"


@mcp.resource("fl://project")
def fl_project_resource() -> dict:
    """Live project snapshot: playback state, position and loop mode."""
    connection = get_connection()
    result = connection.send_command("transport.status", timeout=3.0)
    if not result.get("success"):
        return {"error": result.get("error", "FL Studio did not respond")}
    return {
        "is_playing": result.get("is_playing", False),
        "is_recording": result.get("is_recording", False),
        "position": result.get("position_hint", ""),
        "position_ticks": result.get("position_ticks", 0),
        "loop_mode": result.get("loop_mode", "pattern"),
    }


@mcp.resource("fl://composition")
def fl_composition_resource() -> dict:
    """Reference for composition tools: scales, chord qualities and timing."""
    from fl_studio_mcp.utils import theory

    return {
        "timing": "Notes use quarter notes (beats). In 4/4 one bar is 4 beats.",
        "note_shape": {"midi": 60, "time": 0.0, "duration": 4.0, "velocity": 0.8},
        "scales": {name: list(intervals) for name, intervals in theory.SCALES.items()},
        "chord_qualities": {
            name: list(intervals) for name, intervals in theory.CHORD_QUALITIES.items()
        },
        "roman_numerals": "I II III IV V VI VII, lowercase for minor, prefixes b/#, suffixes 7, maj7, min7, dim, aug, sus2, sus4, 6",
        "workflow": [
            "Open the piano roll of the target channel/pattern.",
            "Call fl_compose_idea for a full sketch, or fl_compose_chords, "
            "fl_compose_melody and fl_compose_harmony separately.",
            "Read the result with fl_piano_roll_state.",
        ],
    }


register_project_tools(mcp)
register_transport_tools(mcp)
register_mixer_tools(mcp)
register_channel_tools(mcp)
register_composition_tools(mcp)
register_pattern_tools(mcp)
register_playlist_tools(mcp)
register_arrangement_tools(mcp)
register_plugin_tools(mcp)
register_general_tools(mcp)
register_midi_tools(mcp)
register_api_tools(mcp)


def main() -> None:
    """Run the MCP server over stdio."""
    mcp.run()


if __name__ == "__main__":
    main()
