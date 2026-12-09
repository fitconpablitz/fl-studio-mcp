"""Mixer tools: tracks, volume, pan, mute/solo/arm, routing, colors."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP


def register_mixer_tools(mcp: "FastMCP") -> None:
    from fl_studio_mcp.utils.connection import get_connection

    def call(action: str, **params) -> dict:
        return get_connection().call(action, **params)

    @mcp.tool()
    def fl_mixer_track_count() -> dict:
        """Return the number of mixer tracks (inserts + master)."""
        return call("mixer.count")

    @mcp.tool()
    def fl_mixer_get_track(track: int) -> dict:
        """Return name, volume, pan, mute/solo/arm state and color of a track."""
        return call("mixer.track", track=int(track))

    @mcp.tool()
    def fl_mixer_list_tracks(include_empty: bool = False) -> dict:
        """List mixer tracks. Empty inserts are skipped unless include_empty=True."""
        return call("mixer.tracks", include_empty=bool(include_empty))

    @mcp.tool()
    def fl_mixer_set_volume(track: int, volume: float) -> dict:
        """Set mixer track volume (0.0 - 1.0, 0.8 is unity-ish in FL)."""
        return call("mixer.set_volume", track=int(track), volume=float(volume))

    @mcp.tool()
    def fl_mixer_set_pan(track: int, pan: float) -> dict:
        """Set mixer track pan (-1.0 left .. 1.0 right)."""
        return call("mixer.set_pan", track=int(track), pan=float(pan))

    @mcp.tool()
    def fl_mixer_set_stereo_separation(track: int, separation: float) -> dict:
        """Set stereo separation (-1.0 centered .. 1.0 fully separated)."""
        return call(
            "mixer.set_stereo_sep", track=int(track), separation=float(separation)
        )

    @mcp.tool()
    def fl_mixer_mute(track: int, muted: bool = True) -> dict:
        """Mute or unmute a mixer track."""
        return call("mixer.mute", track=int(track), muted=bool(muted))

    @mcp.tool()
    def fl_mixer_solo(track: int, solo: bool = True) -> dict:
        """Solo or unsolo a mixer track."""
        return call("mixer.solo", track=int(track), solo=bool(solo))

    @mcp.tool()
    def fl_mixer_arm(track: int, armed: bool = True) -> dict:
        """Arm or disarm a mixer track for recording."""
        return call("mixer.arm", track=int(track), armed=bool(armed))

    @mcp.tool()
    def fl_mixer_set_name(track: int, name: str) -> dict:
        """Rename a mixer track."""
        return call("mixer.set_name", track=int(track), name=name)

    @mcp.tool()
    def fl_mixer_set_color(track: int, red: int, green: int, blue: int) -> dict:
        """Set a mixer track color (0-255 per channel)."""
        return call(
            "mixer.set_color", track=int(track), r=int(red), g=int(green), b=int(blue)
        )

    @mcp.tool()
    def fl_mixer_route(track: int, destination: int, level: float | None = None) -> dict:
        """Route a mixer track to another insert, optionally setting send level."""
        params = {"track": int(track), "destination": int(destination)}
        if level is not None:
            params["level"] = float(level)
        return call("mixer.route", **params)
