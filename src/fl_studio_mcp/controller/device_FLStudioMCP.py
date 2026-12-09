# name=FL Studio MCP Controller
# url=https://github.com/local/fl-studio-mcp
# supportedDevices=FL Studio MCP

"""
FL Studio MIDI Controller Script for the FL Studio MCP server.

Architecture (same proven pattern as karl-andres/fl-studio-mcp):

1. The MCP server writes a command to ``mcp_command.json`` next to this file.
2. The server sends MIDI note 127 on the IAC/loopMIDI port.
3. ``OnMidiMsg`` receives the trigger, reads the command file, runs the FL
   Studio Python API call and writes ``mcp_response.json``.
4. The server reads the response file.

Important macOS notes:
- Nothing is written to disk in ``OnInit``. The ``SystemError`` seen when
  writing/printing from ``OnInit`` on macOS is avoided entirely.
- No ``print`` calls are made from callbacks; diagnostics go into the JSON
  response instead.
- Writes are atomic (tmp file + ``os.replace``) so the server never reads a
  half-written file.
"""

import json
import os
import sys
import traceback
from pathlib import Path

# FL Studio API modules (only importable inside FL Studio).
import arrangement
import channels
import general
import midi
import mixer
import patterns
import playlist
import plugins
import transport
import ui


TRIGGER_NOTE = 127


def _get_script_dir() -> Path:
    """Reconstruct this controller's folder without relying on ``__file__``."""
    if sys.platform == "win32":
        base = Path(os.environ.get("USERPROFILE", "~")) / "Documents"
    elif sys.platform == "darwin":
        base = Path.home() / "Documents"
    else:
        base = Path.home()
    return base / "Image-Line" / "FL Studio" / "Settings" / "Hardware" / "FLStudioMCP"


SCRIPT_DIR = _get_script_dir()
COMMAND_FILE = SCRIPT_DIR / "mcp_command.json"
RESPONSE_FILE = SCRIPT_DIR / "mcp_response.json"


def OnInit():
    # Intentionally empty: writing/printing here can crash the macOS build.
    pass


def OnDeInit():
    pass


def OnIdle():
    pass


def OnMidiMsg(event):
    """Execute a pending command when the trigger note arrives."""
    try:
        if (
            event.midiId == 0x90
            and event.data1 == TRIGGER_NOTE
            and event.data2 > 0
        ):
            event.handled = True
            _execute_pending_command()
    except Exception:
        # Never raise out of a callback into FL Studio's MIDI thread.
        pass


# ---------------------------------------------------------------------------
# Command transport
# ---------------------------------------------------------------------------


def _write_json(path: Path, payload: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False)
        handle.flush()
    try:
        os.replace(tmp, path)
    except Exception:
        # Some FL Studio embedded Python builds refuse os.replace/fsync.
        # Fall back to a direct write so the server still gets the response.
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False)
        try:
            os.unlink(tmp)
        except Exception:
            pass


def _execute_pending_command() -> None:
    response = {"success": False, "error": None}
    command_id = None
    try:
        if not COMMAND_FILE.exists():
            response["error"] = "No command file found"
            _write_json(RESPONSE_FILE, response)
            return

        with open(COMMAND_FILE, "r", encoding="utf-8") as handle:
            command = json.load(handle)

        command_id = command.get("id")
        action = command.get("action", "")
        params = command.get("params") or {}

        result = _dispatch(action, params)
        response = {"success": True, "id": command_id}
        if isinstance(result, dict):
            response.update(result)
        else:
            response["result"] = result
    except Exception as exc:  # noqa: BLE001 - report everything to the server
        response = {
            "success": False,
            "id": command_id,
            "error": "%s: %s" % (type(exc).__name__, exc),
            "traceback": traceback.format_exc(limit=8),
        }

    try:
        _write_json(RESPONSE_FILE, response)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _hex(color) -> str:
    try:
        return "#%06x" % (int(color) & 0xFFFFFF)
    except Exception:
        return "#000000"


def _color(params: dict) -> int:
    if params.get("color") is not None:
        return int(params["color"])
    return (
        (int(params.get("r", 0)) << 16)
        | (int(params.get("g", 0)) << 8)
        | int(params.get("b", 0))
    )


def _ticks_per_bar() -> int:
    try:
        value = int(general.getRecPPB())
        if value > 0:
            return value
    except Exception:
        pass
    try:
        return int(general.getRecPPQ()) * 4
    except Exception:
        return 384


def _ticks_per_beat() -> int:
    try:
        return int(general.getRecPPQ())
    except Exception:
        return 96


def _bar_to_ticks(bar: float) -> int:
    return int(round(float(bar) * _ticks_per_bar()))


def _mixer_track(index: int) -> dict:
    return {
        "index": index,
        "name": mixer.getTrackName(index),
        "volume": mixer.getTrackVolume(index),
        "pan": mixer.getTrackPan(index),
        "stereo_sep": mixer.getTrackStereoSep(index),
        "muted": bool(mixer.isTrackMuted(index)),
        "solo": bool(mixer.isTrackSolo(index)),
        "armed": bool(mixer.isTrackArmed(index)),
        "color": _hex(mixer.getTrackColor(index)),
    }


def _channel(index: int) -> dict:
    return {
        "index": index,
        "name": channels.getChannelName(index),
        "volume": channels.getChannelVolume(index),
        "pan": channels.getChannelPan(index),
        "pitch": channels.getChannelPitch(index),
        "muted": bool(channels.isChannelMuted(index)),
        "solo": bool(channels.isChannelSolo(index)),
        "selected": bool(channels.isChannelSelected(index)),
        "type": channels.getChannelType(index),
        "target_fx_track": channels.getTargetFxTrack(index),
        "color": _hex(channels.getChannelColor(index)),
    }


def _playlist_track(index: int) -> dict:
    return {
        "index": index,
        "name": playlist.getTrackName(index),
        "color": _hex(playlist.getTrackColor(index)),
        "muted": bool(playlist.isTrackMuted(index)),
        "mute_lock": bool(playlist.isTrackMuteLock(index)),
        "solo": bool(playlist.isTrackSolo(index)),
        "selected": bool(playlist.isTrackSelected(index)),
        "activity": playlist.getTrackActivityLevel(index),
        "activity_vis": playlist.getTrackActivityLevelVis(index),
    }


def _pattern(index: int) -> dict:
    return {
        "index": index,
        "name": patterns.getPatternName(index),
        "color": _hex(patterns.getPatternColor(index)),
        "length_beats": patterns.getPatternLength(index),
        "is_default_name": bool(patterns.isPatternDefault(index)),
        "selected": bool(patterns.isPatternSelected(index)),
    }


def _plugin_name(index: int, slot_index: int = -1, use_global: bool = True) -> str:
    if slot_index >= 0:
        return plugins.getPluginName(index, slot_index, False, True)
    return plugins.getPluginName(index, -1, False, use_global)


def _plugin_params(params: dict) -> dict:
    index = int(params.get("index", 0))
    slot_index = int(params.get("slot_index", -1))
    use_global = bool(params.get("use_global", True))
    max_params = int(params.get("max_params", 100))

    if slot_index >= 0:
        count = plugins.getParamCount(index, slot_index, True)
    else:
        count = plugins.getParamCount(index, -1, use_global)

    items = []
    for i in range(min(count, max_params)):
        try:
            if slot_index >= 0:
                name = plugins.getParamName(i, index, slot_index, True)
                value = plugins.getParamValue(i, index, slot_index, True)
                text = plugins.getParamValueString(i, index, slot_index, True)
            else:
                name = plugins.getParamName(i, index, -1, use_global)
                value = plugins.getParamValue(i, index, -1, use_global)
                text = plugins.getParamValueString(i, index, -1, use_global)
            items.append(
                {"index": i, "name": name, "value": value, "value_string": text}
            )
        except Exception:
            continue

    return {
        "plugin_name": _plugin_name(index, slot_index, use_global),
        "count": count,
        "params": items,
    }


def _add_marker(name: str, bar=None, ticks=None) -> dict:
    tpb = _ticks_per_bar()
    if ticks is None:
        ticks = _bar_to_ticks(0 if bar is None else bar)
    ticks = int(ticks)
    arrangement.addAutoTimeMarker(ticks, str(name))
    return {"name": str(name), "time_ticks": ticks, "bar": ticks / tpb if tpb else 0.0}


def _sections(params: dict) -> dict:
    sections = params.get("sections") or []
    cursor_bar = float(params.get("start_bar", 0))
    tpb = _ticks_per_bar()
    created = []
    for section in sections:
        name = str(section.get("name", "Section"))
        bars = float(section.get("bars", 0))
        ticks = _bar_to_ticks(cursor_bar)
        arrangement.addAutoTimeMarker(ticks, name)
        created.append(
            {
                "name": name,
                "bar": cursor_bar,
                "bars": bars,
                "time_ticks": ticks,
            }
        )
        cursor_bar += bars
    return {
        "created": created,
        "count": len(created),
        "start_bar": float(params.get("start_bar", 0)),
        "end_bar": cursor_bar,
        "ticks_per_bar": tpb,
        "ticks_per_beat": _ticks_per_beat(),
    }


# ---------------------------------------------------------------------------
# Dispatch
# ---------------------------------------------------------------------------


def _dispatch(action: str, params: dict):
    # -- diagnostics -------------------------------------------------------
    if action == "ping":
        return {
            "pong": True,
            "version": ui.getVersion(),
            "ticks_per_bar": _ticks_per_bar(),
            "ticks_per_beat": _ticks_per_beat(),
        }

    if action == "api.list":
        module_name = str(params.get("module", ""))
        module = _module(module_name)
        if module is None:
            return {"error": "Module not allowed or unknown: %s" % module_name}
        functions = []
        for name in dir(module):
            if name.startswith("_"):
                continue
            value = getattr(module, name)
            if callable(value):
                functions.append(name)
        return {"module": module_name, "functions": functions}

    if action == "api.call":
        return _api_call(params)

    # -- transport ---------------------------------------------------------
    if action == "transport.play":
        transport.start()
        return {"is_playing": bool(transport.isPlaying())}
    if action == "transport.stop":
        transport.stop()
        return {"is_playing": bool(transport.isPlaying())}
    if action == "transport.record":
        transport.record()
        return {"is_recording": bool(transport.isRecording())}
    if action == "transport.status":
        return {
            "is_playing": bool(transport.isPlaying()),
            "is_recording": bool(transport.isRecording()),
            "position_hint": transport.getSongPosHint(),
            "position_ticks": transport.getSongPos(2),
            "position_bars": transport.getSongPos(3),
            "position_steps": transport.getSongPos(4),
            "position_step_ticks": transport.getSongPos(5),
            "loop_mode": "song" if transport.getLoopMode() == 1 else "pattern",
        }
    if action == "transport.set_position":
        transport.setSongPos(int(params.get("ticks", 0)), 2)
        return {"position_hint": transport.getSongPosHint()}
    if action == "transport.set_position_bar":
        ticks = _bar_to_ticks(float(params.get("bar", 0)))
        transport.setSongPos(ticks, 2)
        return {"position_hint": transport.getSongPosHint(), "ticks": ticks}
    if action == "transport.length":
        return {
            "milliseconds": transport.getSongLength(0),
            "seconds": transport.getSongLength(1),
            "ticks": transport.getSongLength(2),
            "bars": transport.getSongLength(3),
            "steps": transport.getSongLength(4),
            "step_ticks": transport.getSongLength(5),
        }
    if action == "transport.set_loop_mode":
        desired = 1 if str(params.get("mode", "song")).lower() == "song" else 0
        if transport.getLoopMode() != desired:
            transport.setLoopMode()
        return {"loop_mode": "song" if transport.getLoopMode() == 1 else "pattern"}
    if action == "transport.set_speed":
        speed = float(params.get("speed", 1.0))
        transport.setPlaybackSpeed(speed)
        return {"speed": speed}
    if action == "transport.global":
        command = int(params.get("command", 0))
        flags = int(params.get("flags", midi.GT_All))
        result = transport.globalTransport(command, 1, flags)
        return {"result": int(result)}
    if action == "transport.jump_marker":
        arrangement.jumpToMarker(
            int(params.get("delta", 1)), bool(params.get("select", False))
        )
        return {"position_hint": transport.getSongPosHint()}
    if action == "transport.marker_name":
        return {"name": arrangement.getMarkerName(int(params.get("index", 0)))}

    # -- mixer -------------------------------------------------------------
    if action == "mixer.count":
        return {"count": mixer.trackCount()}
    if action == "mixer.track":
        return _mixer_track(int(params.get("track", 0)))
    if action == "mixer.tracks":
        include_empty = bool(params.get("include_empty", False))
        tracks = []
        for i in range(mixer.trackCount()):
            info = _mixer_track(i)
            if not include_empty and i != 0 and info["name"].startswith("Insert "):
                continue
            tracks.append(info)
        return {"tracks": tracks, "count": mixer.trackCount()}
    if action == "mixer.set_volume":
        index = int(params.get("track", 0))
        mixer.setTrackVolume(index, float(params.get("volume", 0.8)))
        return _mixer_track(index)
    if action == "mixer.set_pan":
        index = int(params.get("track", 0))
        mixer.setTrackPan(index, float(params.get("pan", 0.0)))
        return _mixer_track(index)
    if action == "mixer.set_stereo_sep":
        index = int(params.get("track", 0))
        mixer.setTrackStereoSep(index, float(params.get("separation", 0.0)))
        return _mixer_track(index)
    if action == "mixer.mute":
        index = int(params.get("track", 0))
        mixer.muteTrack(index, 1 if params.get("muted", True) else 0)
        return _mixer_track(index)
    if action == "mixer.solo":
        index = int(params.get("track", 0))
        mixer.soloTrack(index, 1 if params.get("solo", True) else 0)
        return _mixer_track(index)
    if action == "mixer.arm":
        index = int(params.get("track", 0))
        desired = bool(params.get("armed", True))
        if bool(mixer.isTrackArmed(index)) != desired:
            mixer.armTrack(index)
        return _mixer_track(index)
    if action == "mixer.set_name":
        index = int(params.get("track", 0))
        mixer.setTrackName(index, str(params.get("name", "")))
        return _mixer_track(index)
    if action == "mixer.set_color":
        index = int(params.get("track", 0))
        mixer.setTrackColor(index, _color(params))
        return _mixer_track(index)
    if action == "mixer.route":
        index = int(params.get("track", 0))
        destination = int(params.get("destination", 0))
        level = params.get("level")
        if level is None:
            mixer.setRouteTo(index, destination, True, True)
        else:
            mixer.setRouteTo(index, destination, True, True)
            mixer.setRouteToLevel(index, destination, float(level))
        return {"track": index, "destination": destination}

    # -- channels ----------------------------------------------------------
    if action == "channels.count":
        return {"count": channels.channelCount()}
    if action == "channels.channel":
        return _channel(int(params.get("index", 0)))
    if action == "channels.list":
        items = [_channel(i) for i in range(channels.channelCount())]
        return {"channels": items, "count": len(items)}
    if action == "channels.select":
        index = int(params.get("index", 0))
        channels.selectOneChannel(index)
        return _channel(index)
    if action == "channels.trigger_note":
        index = int(params.get("index", 0))
        channels.midiNoteOn(
            index,
            int(params.get("note", 60)),
            int(params.get("velocity", 100)),
            int(params.get("midi_channel", -1)),
        )
        return {"triggered": True, "channel": index}
    if action == "channels.set_volume":
        index = int(params.get("index", 0))
        channels.setChannelVolume(index, float(params.get("volume", 0.8)))
        return _channel(index)
    if action == "channels.set_pan":
        index = int(params.get("index", 0))
        channels.setChannelPan(index, float(params.get("pan", 0.0)))
        return _channel(index)
    if action == "channels.set_pitch":
        index = int(params.get("index", 0))
        channels.setChannelPitch(index, float(params.get("pitch", 0)), 1)
        return _channel(index)
    if action == "channels.mute":
        index = int(params.get("index", 0))
        channels.muteChannel(index, 1 if params.get("muted", True) else 0)
        return _channel(index)
    if action == "channels.solo":
        index = int(params.get("index", 0))
        desired = bool(params.get("solo", True))
        if bool(channels.isChannelSolo(index)) != desired:
            channels.soloChannel(index)
        return _channel(index)
    if action == "channels.set_name":
        index = int(params.get("index", 0))
        channels.setChannelName(index, str(params.get("name", "")))
        return _channel(index)
    if action == "channels.set_color":
        index = int(params.get("index", 0))
        channels.setChannelColor(index, _color(params))
        return _channel(index)
    if action == "channels.route_to_mixer":
        index = int(params.get("index", 0))
        destination = int(params.get("destination", 0))
        channels.setTargetFxTrack(index, destination)
        return _channel(index)
    if action == "channels.step_get":
        index = int(params.get("index", 0))
        steps = int(params.get("steps", 16))
        return {
            "sequence": [
                channels.getGridBit(index, i) == 1 for i in range(steps)
            ],
            "steps": steps,
        }
    if action == "channels.step_set":
        index = int(params.get("index", 0))
        pattern = params.get("pattern") or []
        for i, value in enumerate(pattern):
            channels.setGridBit(index, i, 1 if value else 0)
        return {"active_steps": int(sum(1 for v in pattern if v)), "total": len(pattern)}
    if action == "channels.step_one":
        index = int(params.get("index", 0))
        step = int(params.get("step", 0))
        value = 1 if params.get("active", True) else 0
        channels.setGridBit(index, step, value)
        return {"index": index, "step": step, "active": bool(value)}

    # -- patterns ----------------------------------------------------------
    if action == "patterns.list":
        items = [_pattern(i) for i in range(1, patterns.patternCount() + 1)]
        return {
            "patterns": items,
            "count": patterns.patternCount(),
            "current": patterns.patternNumber(),
        }
    if action == "patterns.select":
        index = int(params.get("index", 1))
        patterns.jumpToPattern(index)
        return {"current": patterns.patternNumber()}
    if action == "patterns.set_name":
        index = int(params.get("index", 1))
        patterns.setPatternName(index, str(params.get("name", "")))
        return _pattern(index)
    if action == "patterns.set_color":
        index = int(params.get("index", 1))
        patterns.setPatternColor(index, _color(params))
        return _pattern(index)
    if action == "patterns.clone":
        index = int(params.get("index", 1))
        if params.get("name"):
            patterns.setPatternName(index, str(params.get("name")))
        patterns.clonePattern(index)
        return {"current": patterns.patternNumber()}
    if action == "patterns.groups":
        groups = []
        for i in range(patterns.getPatternGroupCount()):
            groups.append(
                {
                    "index": i,
                    "name": patterns.getPatternGroupName(i),
                    "patterns": list(patterns.getPatternsInGroup(i)),
                }
            )
        return {"groups": groups, "active": patterns.getActivePatternGroup()}

    # -- playlist ----------------------------------------------------------
    if action == "playlist.count":
        return {"count": playlist.trackCount()}
    if action == "playlist.track":
        return _playlist_track(int(params.get("index", 1)))
    if action == "playlist.tracks":
        only_named = bool(params.get("only_named", False))
        start = int(params.get("start", 1))
        end = int(params.get("end", 0)) or playlist.trackCount()
        items = []
        for i in range(max(1, start), min(end, playlist.trackCount()) + 1):
            info = _playlist_track(i)
            if only_named and info["name"] == "Track %d" % i:
                continue
            items.append(info)
        return {"tracks": items, "count": playlist.trackCount()}
    if action == "playlist.set_name":
        index = int(params.get("index", 1))
        playlist.setTrackName(index, str(params.get("name", "")))
        return _playlist_track(index)
    if action == "playlist.set_color":
        index = int(params.get("index", 1))
        playlist.setTrackColor(index, _color(params))
        return _playlist_track(index)
    if action == "playlist.mute":
        index = int(params.get("index", 1))
        playlist.muteTrack(index, 1 if params.get("muted", True) else 0)
        return _playlist_track(index)
    if action == "playlist.solo":
        index = int(params.get("index", 1))
        playlist.soloTrack(
            index,
            1 if params.get("solo", True) else 0,
            bool(params.get("in_group", False)),
        )
        return _playlist_track(index)
    if action == "playlist.select":
        index = int(params.get("index", 1))
        if not playlist.isTrackSelected(index):
            playlist.selectTrack(index)
        return _playlist_track(index)
    if action == "playlist.deselect_all":
        playlist.deselectAll()
        return {"ok": True}
    if action == "playlist.live_trigger":
        playlist.triggerLiveClip(
            int(params.get("index", 1)),
            int(params.get("block", -1)),
            int(params.get("flags", 0)),
            int(params.get("velocity", -1)),
        )
        return {"ok": True}
    if action == "playlist.live_zone":
        playlist.liveDisplayZone(
            int(params.get("left", 0)),
            int(params.get("top", 1)),
            int(params.get("right", 0)),
            int(params.get("bottom", 1)),
            int(params.get("duration", 0)),
        )
        return {"ok": True}

    # -- arrangement / markers --------------------------------------------
    if action == "arrangement.add_marker":
        return _add_marker(
            str(params.get("name", "Marker")),
            bar=params.get("bar"),
            ticks=params.get("ticks"),
        )
    if action == "arrangement.add_markers":
        created = [
            _add_marker(
                str(marker.get("name", "Marker")),
                bar=marker.get("bar"),
                ticks=marker.get("ticks"),
            )
            for marker in params.get("markers") or []
        ]
        return {"created": created, "count": len(created)}
    if action == "arrangement.sections":
        return _sections(params)
    if action == "arrangement.markers":
        # The API returns "" instead of raising for indexes past the last
        # marker, so stop at the first empty name after a real marker.
        markers = []
        for i in range(int(params.get("max", 64))):
            try:
                name = arrangement.getMarkerName(i)
            except Exception:
                break
            if not name:
                if markers:
                    break
                continue
            markers.append({"index": i, "name": name})
        return {"markers": markers, "count": len(markers)}
    if action == "arrangement.time":
        return {
            "ticks": arrangement.currentTime(int(params.get("snap", 0))),
            "hint": arrangement.currentTimeHint(),
            "ticks_per_bar": _ticks_per_bar(),
        }

    # -- plugins -----------------------------------------------------------
    if action == "plugins.valid":
        index = int(params.get("index", 0))
        slot_index = int(params.get("slot_index", -1))
        use_global = bool(params.get("use_global", True))
        valid = (
            plugins.isValid(index, slot_index, True)
            if slot_index >= 0
            else plugins.isValid(index, -1, use_global)
        )
        return {"valid": valid == 1}
    if action == "plugins.info":
        params = dict(params)
        info = _plugin_params({**params, "max_params": int(params.get("max_params", 0))})
        info.pop("params", None)
        return info
    if action == "plugins.params":
        return _plugin_params(params)
    if action == "plugins.get_param":
        index = int(params.get("index", 0))
        slot_index = int(params.get("slot_index", -1))
        use_global = bool(params.get("use_global", True))
        param_index = int(params.get("param_index", 0))
        if slot_index >= 0:
            name = plugins.getParamName(param_index, index, slot_index, True)
            value = plugins.getParamValue(param_index, index, slot_index, True)
            text = plugins.getParamValueString(param_index, index, slot_index, True)
        else:
            name = plugins.getParamName(param_index, index, -1, use_global)
            value = plugins.getParamValue(param_index, index, -1, use_global)
            text = plugins.getParamValueString(param_index, index, -1, use_global)
        return {
            "index": param_index,
            "name": name,
            "value": value,
            "value_string": text,
        }
    if action == "plugins.set_param":
        index = int(params.get("index", 0))
        slot_index = int(params.get("slot_index", -1))
        use_global = bool(params.get("use_global", True))
        param_index = int(params.get("param_index", 0))
        value = float(params.get("value", 0.0))
        pickup_mode = int(params.get("pickup_mode", midi.PIM_None))
        if slot_index >= 0:
            plugins.setParamValue(
                value, param_index, index, slot_index, pickup_mode, True
            )
            new_value = plugins.getParamValue(param_index, index, slot_index, True)
            text = plugins.getParamValueString(param_index, index, slot_index, True)
            name = plugins.getParamName(param_index, index, slot_index, True)
        else:
            plugins.setParamValue(
                value, param_index, index, -1, pickup_mode, use_global
            )
            new_value = plugins.getParamValue(param_index, index, -1, use_global)
            text = plugins.getParamValueString(param_index, index, -1, use_global)
            name = plugins.getParamName(param_index, index, -1, use_global)
        return {
            "index": param_index,
            "name": name,
            "value": new_value,
            "value_string": text,
        }
    if action == "plugins.preset_next":
        index = int(params.get("index", 0))
        slot_index = int(params.get("slot_index", -1))
        use_global = bool(params.get("use_global", True))
        if slot_index >= 0:
            plugins.nextPreset(index, slot_index, True)
        else:
            plugins.nextPreset(index, -1, use_global)
        return {"plugin_name": _plugin_name(index, slot_index, use_global)}
    if action == "plugins.preset_prev":
        index = int(params.get("index", 0))
        slot_index = int(params.get("slot_index", -1))
        use_global = bool(params.get("use_global", True))
        if slot_index >= 0:
            plugins.prevPreset(index, slot_index, True)
        else:
            plugins.prevPreset(index, -1, use_global)
        return {"plugin_name": _plugin_name(index, slot_index, use_global)}
    if action == "plugins.preset_count":
        index = int(params.get("index", 0))
        slot_index = int(params.get("slot_index", -1))
        use_global = bool(params.get("use_global", True))
        count = (
            plugins.getPresetCount(index, slot_index, True)
            if slot_index >= 0
            else plugins.getPresetCount(index, -1, use_global)
        )
        return {"count": count}

    # -- general / ui ------------------------------------------------------
    if action == "general.undo":
        general.undo()
        return {"ok": True}
    if action == "general.undo_up":
        general.undoUp()
        return {"ok": True}
    if action == "general.undo_down":
        general.undoDown()
        return {"ok": True}
    if action == "general.safe_to_edit":
        return {"safe": bool(general.safeToEdit())}
    if action == "ui.show_window":
        ui.showWindow(int(params.get("window", 0)))
        return {"ok": True}
    if action == "ui.hide_window":
        ui.hideWindow(int(params.get("window", 0)))
        return {"ok": True}
    if action == "ui.focus_window":
        ui.setFocused(int(params.get("window", 0)))
        return {"ok": True}
    if action == "ui.snap_mode":
        ui.setSnapMode(int(params.get("mode", 0)))
        return {"ok": True}
    if action == "ui.hint":
        ui.setHintMsg(str(params.get("message", "")))
        return {"ok": True}
    if action == "ui.version":
        return {"version": ui.getVersion()}

    return {"error": "Unknown action: %s" % action}


def _module(name: str):
    return {
        "arrangement": arrangement,
        "channels": channels,
        "general": general,
        "midi": midi,
        "mixer": mixer,
        "patterns": patterns,
        "playlist": playlist,
        "plugins": plugins,
        "transport": transport,
        "ui": ui,
    }.get(name)


def _api_call(params: dict):
    """Whitelisted generic dispatch, for full API coverage."""
    module_name = str(params.get("module", ""))
    function_name = str(params.get("function", ""))
    args = params.get("args") or []
    kwargs = params.get("kwargs") or {}

    module = _module(module_name)
    if module is None:
        return {"error": "Module not allowed or unknown: %s" % module_name}
    function = getattr(module, function_name, None)
    if function is None or not callable(function):
        return {"error": "Function not found: %s.%s" % (module_name, function_name)}

    result = function(*args, **kwargs)
    try:
        json.dumps(result)
        safe = result
    except Exception:
        safe = repr(result)
    return {"module": module_name, "function": function_name, "result": safe}
