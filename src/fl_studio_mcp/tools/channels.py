"""Channel rack tools: instruments, levels, routing and step sequencer."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP


def register_channel_tools(mcp: "FastMCP") -> None:
    from fl_studio_mcp.utils.connection import get_connection

    def call(action: str, **params) -> dict:
        return get_connection().call(action, **params)

    @mcp.tool()
    def fl_channels_count() -> dict:
        """Return the number of channels in the channel rack."""
        return call("channels.count")

    @mcp.tool()
    def fl_channel_get(index: int) -> dict:
        """Return one channel's name, volume, pan, pitch, mute/solo, type, routing."""
        return call("channels.channel", index=int(index))

    @mcp.tool()
    def fl_channels_list() -> dict:
        """List every channel in the channel rack."""
        return call("channels.list")

    @mcp.tool()
    def fl_channel_select(index: int) -> dict:
        """Select a channel in the channel rack."""
        return call("channels.select", index=int(index))

    @mcp.tool()
    def fl_channel_trigger_note(
        index: int,
        note: int = 60,
        velocity: int = 100,
        midi_channel: int = -1,
    ) -> dict:
        """Trigger a live note on a channel (real-time only, not persistent)."""
        return call(
            "channels.trigger_note",
            index=int(index),
            note=int(note),
            velocity=int(velocity),
            midi_channel=int(midi_channel),
        )

    @mcp.tool()
    def fl_channel_set_volume(index: int, volume: float) -> dict:
        """Set channel volume (0.0 - 1.0)."""
        return call("channels.set_volume", index=int(index), volume=float(volume))

    @mcp.tool()
    def fl_channel_set_pan(index: int, pan: float) -> dict:
        """Set channel pan (-1.0 .. 1.0)."""
        return call("channels.set_pan", index=int(index), pan=float(pan))

    @mcp.tool()
    def fl_channel_set_pitch(index: int, pitch: int) -> dict:
        """Set channel pitch offset in cents (-1200 .. 1200)."""
        return call("channels.set_pitch", index=int(index), pitch=int(pitch))

    @mcp.tool()
    def fl_channel_mute(index: int, muted: bool = True) -> dict:
        """Mute or unmute a channel."""
        return call("channels.mute", index=int(index), muted=bool(muted))

    @mcp.tool()
    def fl_channel_solo(index: int, solo: bool = True) -> dict:
        """Solo or unsolo a channel."""
        return call("channels.solo", index=int(index), solo=bool(solo))

    @mcp.tool()
    def fl_channel_set_name(index: int, name: str) -> dict:
        """Rename a channel."""
        return call("channels.set_name", index=int(index), name=name)

    @mcp.tool()
    def fl_channel_set_color(index: int, red: int, green: int, blue: int) -> dict:
        """Set a channel color (0-255 per channel)."""
        return call(
            "channels.set_color", index=int(index), r=int(red), g=int(green), b=int(blue)
        )

    @mcp.tool()
    def fl_channel_route_to_mixer(index: int, destination: int) -> dict:
        """Route a channel to a mixer insert track."""
        return call(
            "channels.route_to_mixer", index=int(index), destination=int(destination)
        )

    @mcp.tool()
    def fl_channel_get_step_sequence(index: int, steps: int = 16) -> dict:
        """Read the step-sequencer pattern of a channel as booleans."""
        return call("channels.step_get", index=int(index), steps=int(steps))

    @mcp.tool()
    def fl_channel_set_step_sequence(index: int, pattern: list[bool]) -> dict:
        """Write a step-sequencer pattern to a channel (persistent)."""
        return call(
            "channels.step_set",
            index=int(index),
            pattern=[bool(value) for value in pattern],
        )

    @mcp.tool()
    def fl_channel_set_step(index: int, step: int, active: bool = True) -> dict:
        """Set one step-sequencer step on a channel without touching the others."""
        return call(
            "channels.step_one",
            index=int(index),
            step=int(step),
            active=bool(active),
        )
