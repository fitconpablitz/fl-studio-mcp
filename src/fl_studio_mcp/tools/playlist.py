"""Playlist tools: tracks, live clips and grouping guidance."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP


def register_playlist_tools(mcp: "FastMCP") -> None:
    from fl_studio_mcp.utils.connection import get_connection
    from fl_studio_mcp.utils.midi_connection import get_fl_hardware_dir

    def call(action: str, **params) -> dict:
        return get_connection().call(action, **params)

    @mcp.tool()
    def fl_playlist_track_count() -> dict:
        """Return the number of playlist tracks (including empty ones)."""
        return call("playlist.count")

    @mcp.tool()
    def fl_playlist_list_tracks(
        only_named: bool = False,
        start: int = 1,
        end: int = 0,
    ) -> dict:
        """List playlist tracks with name, color, mute/solo and activity.

        only_named: skip tracks that still have their default "Track n" name.
        start/end: 1-based inclusive range; end=0 means the last track.
        """
        params = {"only_named": bool(only_named), "start": int(start)}
        if end:
            params["end"] = int(end)
        return call("playlist.tracks", **params)

    @mcp.tool()
    def fl_playlist_get_track(index: int) -> dict:
        """Return one playlist track by 1-based index."""
        return call("playlist.track", index=int(index))

    @mcp.tool()
    def fl_playlist_set_name(index: int, name: str) -> dict:
        """Rename a playlist track."""
        return call("playlist.set_name", index=int(index), name=name)

    @mcp.tool()
    def fl_playlist_set_color(index: int, red: int, green: int, blue: int) -> dict:
        """Set a playlist track color (0-255 per channel)."""
        return call(
            "playlist.set_color",
            index=int(index),
            r=int(red),
            g=int(green),
            b=int(blue),
        )

    @mcp.tool()
    def fl_playlist_mute(index: int, muted: bool = True) -> dict:
        """Mute or unmute a playlist track."""
        return call("playlist.mute", index=int(index), muted=bool(muted))

    @mcp.tool()
    def fl_playlist_solo(index: int, solo: bool = True, in_group: bool = False) -> dict:
        """Solo/unsolo a playlist track, optionally soloing its whole group."""
        return call(
            "playlist.solo", index=int(index), solo=bool(solo), in_group=bool(in_group)
        )

    @mcp.tool()
    def fl_playlist_select(index: int) -> dict:
        """Toggle selection of a playlist track."""
        return call("playlist.select", index=int(index))

    @mcp.tool()
    def fl_playlist_deselect_all() -> dict:
        """Deselect every playlist track."""
        return call("playlist.deselect_all")

    @mcp.tool()
    def fl_playlist_live_trigger(
        index: int,
        block: int = -1,
        flags: int = 0,
        velocity: int = -1,
    ) -> dict:
        """Trigger or stop (block=-1) a live clip in performance mode."""
        return call(
            "playlist.live_trigger",
            index=int(index),
            block=int(block),
            flags=int(flags),
            velocity=int(velocity),
        )

    @mcp.tool()
    def fl_playlist_live_zone(
        left: int,
        top: int,
        right: int,
        bottom: int,
        duration: int = 0,
    ) -> dict:
        """Highlight a performance-mode zone (left/right ticks, top/bottom tracks)."""
        return call(
            "playlist.live_zone",
            left=int(left),
            top=int(top),
            right=int(right),
            bottom=int(bottom),
            duration=int(duration),
        )

    @mcp.tool()
    def fl_playlist_group_tracks(track_indices: list[int]) -> dict:
        """Group playlist tracks, documenting the exact manual step.

        FL Studio's Python API can read groups (e.g. ``soloTrack(in_group=True)``)
        but exposes no setter for group membership, so this tool validates the
        layout, writes a grouping plan and returns the steps to apply it. Grouping
        requires an empty track *above* the top track; if the top track is 1,
        move an empty track from the bottom above it first.
        """
        connection = get_connection()
        result = connection.call("playlist.tracks", start=1)
        if "error" in result:
            return result

        tracks = {track["index"]: track for track in result.get("tracks", [])}
        indices = sorted({int(index) for index in track_indices})
        missing = [index for index in indices if index not in tracks]
        if missing:
            return {"error": f"Track indices out of range: {missing}"}

        top = indices[0]
        parent = top - 1
        blocking = None
        if parent < 1:
            blocking = (
                "The top track is track 1, so there is no track above it. Move an "
                "empty track from the bottom above track 1 (drag its header or use "
                "the playlist track menu), then group the tracks under it."
            )

        plan = {
            "created_at": datetime.now(timezone.utc).isoformat(),
            "tracks": [
                {"index": index, "name": tracks[index]["name"]} for index in indices
            ],
            "parent_track": parent if parent >= 1 else None,
            "manual_steps": [
                "Select the tracks to group in the playlist.",
                "Right-click the header of the track that should become part of the group.",
                "Choose 'Group with above track' and repeat for the other child tracks.",
                "Alternatively drag the divider between two track headers upward.",
            ],
        }

        plan_path = get_fl_hardware_dir() / "mcp_groups.json"
        try:
            plan_path.write_text(json.dumps(plan, indent=2), encoding="utf-8")
        except OSError as exc:
            return {"error": f"Could not write grouping plan: {exc}"}

        return {
            "grouped": False,
            "supported_by_api": False,
            "parent_track": parent if parent >= 1 else None,
            "track_indices": indices,
            "blocking_issue": blocking,
            "manual_steps": plan["manual_steps"],
            "plan_path": str(plan_path),
        }
