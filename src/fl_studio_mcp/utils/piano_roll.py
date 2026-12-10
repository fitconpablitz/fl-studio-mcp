"""Bridge to FL Studio's Piano roll scripting API (ComposeWithLLM).

FL Studio's MIDI controller API cannot create piano-roll notes, but the Piano
roll scripting API (``flpianoroll``) can. This module coordinates the same
file-queue pattern used by the MIDI bridge:

1. The server writes note requests to ``mcp_request.json``.
2. The server triggers FL Studio's "run last script" shortcut.
3. ``ComposeWithLLM.pyscript`` edits the active piano roll and exports state.
4. The server reads ``mcp_response.json`` and ``piano_roll_state.json``.

Auto-triggering posts the keyboard shortcut straight to FL Studio's process
with CoreGraphics (``CGEventPostToPid``), so it works without activating FL,
without switching macOS Spaces and without stealing the user's focus. It still
needs Accessibility permission for the application that runs the MCP server
(OpenCode, Terminal, Claude...). Without it, requests are still queued and can
be processed with the keyboard shortcut (Cmd+Opt+Y) or from the piano roll's
Tools > Scripting menu.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import json
import os
import platform
import subprocess
import threading
import time
import uuid
from collections.abc import Sequence
from importlib import resources
from pathlib import Path
from typing import Any

from fl_studio_mcp.utils import host
from fl_studio_mcp.utils.theory import note_name

SCRIPT_NAME = "ComposeWithLLM.pyscript"
SCRIPT_LABEL = "ComposeWithLLM"
TRIGGER_KEYSTROKE = "Cmd+Opt+Y"
DEFAULT_RESPONSE_TIMEOUT = 4.0
RESPONSE_POLL_INTERVAL = 0.05

_MAX_MIDI = 127
_MIN_VELOCITY = 0.0
_MAX_VELOCITY = 1.0

_lock = threading.Lock()


def get_piano_roll_scripts_dir() -> Path:
    """Return FL Studio's ``Settings/Piano roll scripts`` folder."""
    if platform.system() == "Windows":
        base = Path(os.environ.get("USERPROFILE", "~")) / "Documents"
    elif platform.system() == "Darwin":
        base = Path.home() / "Documents"
    else:
        base = Path.home()
    return base / "Image-Line" / "FL Studio" / "Settings" / "Piano roll scripts"


def _request_file(scripts_dir: Path | None = None) -> Path:
    return (scripts_dir or get_piano_roll_scripts_dir()) / "mcp_request.json"


def _response_file(scripts_dir: Path | None = None) -> Path:
    return (scripts_dir or get_piano_roll_scripts_dir()) / "mcp_response.json"


def _state_file(scripts_dir: Path | None = None) -> Path:
    return (scripts_dir or get_piano_roll_scripts_dir()) / "piano_roll_state.json"


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)


def _read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (json.JSONDecodeError, OSError):
        return default


# ---------------------------------------------------------------------------
# Request validation
# ---------------------------------------------------------------------------


def normalize_notes(notes: Sequence[dict]) -> list[dict]:
    """Validate note dicts and return normalized copies.

    Raises ``ValueError`` with a human-readable message on bad input.
    """
    if not isinstance(notes, (list, tuple)):
        raise ValueError("notes must be a list of objects")
    if not notes:
        raise ValueError("notes cannot be empty")

    normalized: list[dict] = []
    for index, raw in enumerate(notes):
        if not isinstance(raw, dict):
            raise ValueError(f"note {index} must be an object")
        if "midi" not in raw:
            raise ValueError(f"note {index} is missing 'midi'")
        if "duration" not in raw:
            raise ValueError(f"note {index} is missing 'duration'")

        midi = int(raw["midi"])
        if not 0 <= midi <= _MAX_MIDI:
            raise ValueError(f"note {index}: midi must be between 0 and 127")
        duration = float(raw["duration"])
        if duration <= 0:
            raise ValueError(f"note {index}: duration must be greater than zero")
        start = float(raw.get("time", 0.0))
        if start < 0:
            raise ValueError(f"note {index}: time cannot be negative")
        velocity = float(raw.get("velocity", 0.8))
        if not _MIN_VELOCITY <= velocity <= _MAX_VELOCITY:
            raise ValueError(f"note {index}: velocity must be between 0.0 and 1.0")

        normalized.append(
            {
                "midi": midi,
                "time": start,
                "duration": duration,
                "velocity": velocity,
            }
        )
    return normalized


# ---------------------------------------------------------------------------
# Install / status
# ---------------------------------------------------------------------------


def packaged_script_text() -> str:
    """Return the packaged ComposeWithLLM piano roll script."""
    return (
        resources.files("fl_studio_mcp.piano_roll")
        .joinpath(SCRIPT_NAME)
        .read_text(encoding="utf-8")
    )


def install_script(scripts_dir: Path | None = None) -> dict:
    """Copy the packaged piano roll script into FL Studio's Settings folder."""
    target_dir = scripts_dir or get_piano_roll_scripts_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / SCRIPT_NAME
    tmp = target.with_suffix(target.suffix + ".tmp")
    tmp.write_text(packaged_script_text(), encoding="utf-8")
    os.replace(tmp, target)
    return {
        "installed": True,
        "path": str(target),
        "script_name": SCRIPT_LABEL,
        "trigger_keystroke": TRIGGER_KEYSTROKE,
        "next_steps": [
            "Open FL Studio and select a channel.",
            "Open its Piano roll.",
            "Run Tools > Scripting > ComposeWithLLM once so FL remembers it.",
            "Then call the fl_compose_* tools again.",
        ],
    }


def script_installed(scripts_dir: Path | None = None) -> bool:
    return ((scripts_dir or get_piano_roll_scripts_dir()) / SCRIPT_NAME).exists()


def get_status() -> dict:
    """Return installation, trigger and state information."""
    scripts_dir = get_piano_roll_scripts_dir()
    state = _read_json(_state_file(scripts_dir), None)
    return {
        "scripts_dir": str(scripts_dir),
        "script_path": str(scripts_dir / SCRIPT_NAME),
        "script_installed": script_installed(scripts_dir),
        "request_file": str(_request_file(scripts_dir)),
        "response_file": str(_response_file(scripts_dir)),
        "state_file": str(_state_file(scripts_dir)),
        "pending_requests": pending_count(scripts_dir),
        "state_available": state is not None,
        "state_note_count": (state or {}).get("noteCount"),
        "trigger_keystroke": TRIGGER_KEYSTROKE,
        "auto_trigger_platform": platform.system() == "Darwin",
        "accessibility_app": host.responsible_app_path(),
        "accessibility_granted": accessibility_trusted(),
        "script_primed": script_primed(scripts_dir),
        "manual_trigger": (
            "Open the Piano roll and press Cmd+Opt+Y, or use Tools > Scripting > ComposeWithLLM."
        ),
    }


# ---------------------------------------------------------------------------
# Queue
# ---------------------------------------------------------------------------


def queue_requests(requests: Sequence[dict], scripts_dir: Path | None = None) -> list[str]:
    """Append requests to the queue and return their generated ids."""
    if not requests:
        raise ValueError("requests cannot be empty")
    directory = scripts_dir or get_piano_roll_scripts_dir()
    path = _request_file(directory)
    with _lock:
        existing = _read_json(path, [])
        if not isinstance(existing, list):
            existing = []
        ids: list[str] = []
        prepared = []
        for request in requests:
            payload = dict(request)
            request_id = payload.get("id") or uuid.uuid4().hex
            payload["id"] = request_id
            ids.append(request_id)
            prepared.append(payload)
        _write_json(path, existing + prepared)
    return ids


def pending_count(scripts_dir: Path | None = None) -> int:
    data = _read_json(_request_file(scripts_dir), [])
    return len(data) if isinstance(data, list) else 0


def pending_ids(scripts_dir: Path | None = None) -> list[str]:
    data = _read_json(_request_file(scripts_dir), [])
    if not isinstance(data, list):
        return []
    return [str(item["id"]) for item in data if isinstance(item, dict) and item.get("id")]


def clear_queue(scripts_dir: Path | None = None) -> None:
    with _lock:
        _write_json(_request_file(scripts_dir), [])


def wait_for_response(
    request_ids: Sequence[str],
    timeout: float = DEFAULT_RESPONSE_TIMEOUT,
    scripts_dir: Path | None = None,
) -> dict | None:
    """Poll for a response that covers every request id."""
    expected = set(request_ids)
    directory = scripts_dir or get_piano_roll_scripts_dir()
    path = _response_file(directory)
    deadline = time.monotonic() + max(0.0, timeout)
    while time.monotonic() < deadline:
        data = _read_json(path, None)
        if isinstance(data, dict):
            covered = set(data.get("request_ids") or [])
            if expected.issubset(covered):
                try:
                    path.unlink()
                except OSError:
                    pass
                return data
        time.sleep(RESPONSE_POLL_INTERVAL)
    return None


# ---------------------------------------------------------------------------
# Trigger and state
# ---------------------------------------------------------------------------


def _parse_etime(text: str) -> float | None:
    """Convert BSD ``ps -o etime=`` output into seconds."""
    value = text.strip()
    if not value:
        return None
    days = 0
    if "-" in value:
        days_text, value = value.split("-", 1)
        try:
            days = int(days_text)
        except ValueError:
            return None
    try:
        parts = [int(part) for part in value.split(":")]
    except ValueError:
        return None
    if len(parts) == 3:
        hours, minutes, seconds = parts
    elif len(parts) == 2:
        hours, minutes, seconds = 0, parts[0], parts[1]
    elif len(parts) == 1:
        hours, minutes, seconds = 0, 0, parts[0]
    else:
        return None
    return days * 86400 + hours * 3600 + minutes * 60 + seconds


def fl_elapsed_seconds() -> float | None:
    """Seconds since the running FL Studio process started, or ``None``."""
    if platform.system() != "Darwin":
        return None
    try:
        found = subprocess.run(
            ["pgrep", "-f", "MacOS/OsxFL"],
            capture_output=True,
            text=True,
            timeout=3.0,
            check=False,
        )
        pids = found.stdout.split()
        if not pids:
            return None
        result = subprocess.run(
            ["ps", "-o", "etime=", "-p", pids[0]],
            capture_output=True,
            text=True,
            timeout=3.0,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return _parse_etime(result.stdout)


def script_primed(scripts_dir: Path | None = None) -> bool | None:
    """Whether the piano roll script already ran in this FL Studio session.

    FL Studio only remembers the "last script" while it is running: after a
    restart the "run last script" shortcut does nothing until a script is picked
    from Tools > Scripting once. The exported state file is written every time
    the script runs, so its timestamp reveals whether the session was primed.
    ``None`` means it cannot be determined (FL not running / unknown platform).
    """
    elapsed = fl_elapsed_seconds()
    if elapsed is None:
        return None
    state = _state_file(scripts_dir)
    if not state.exists():
        return False
    started_at = time.time() - elapsed
    try:
        return state.stat().st_mtime >= started_at - 10
    except OSError:
        return None


def _accessibility_hint() -> str:
    """Explain how to grant Accessibility to the app that hosts the server."""
    return host.accessibility_hint(
        "Alternative without permission: use auto_trigger=False and press "
        f"{TRIGGER_KEYSTROKE} in the piano roll."
    )


PIANO_ROLL_WINDOW = 3

# macOS virtual keycode for "y" (kVK_ANSI_Y) plus the Cmd and Opt flags of
# "Run last script again" (Cmd+Opt+Y).
_KEY_Y = 16
_FLAG_COMMAND = 1 << 20
_FLAG_ALTERNATE = 1 << 19
_FLAG_SHORTCUT = _FLAG_COMMAND | _FLAG_ALTERNATE

_quartz: tuple[Any, Any] | None = None


def _quartz_libraries() -> tuple[Any, Any] | None:
    """Load CoreGraphics/CoreFoundation once, through ctypes (no dependencies)."""
    global _quartz
    if _quartz is None:
        try:
            cg = ctypes.cdll.LoadLibrary(ctypes.util.find_library("CoreGraphics") or "")
            cf = ctypes.cdll.LoadLibrary(ctypes.util.find_library("CoreFoundation") or "")
        except (OSError, TypeError):
            return None
        cg.CGEventCreateKeyboardEvent.restype = ctypes.c_void_p
        cg.CGEventCreateKeyboardEvent.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint16,
            ctypes.c_bool,
        ]
        cg.CGEventSetFlags.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
        cg.CGEventPostToPid.argtypes = [ctypes.c_int, ctypes.c_void_p]
        cf.CFRelease.argtypes = [ctypes.c_void_p]
        _quartz = (cg, cf)
    return _quartz


def accessibility_trusted() -> bool | None:
    """Whether this process may post synthetic events (macOS Accessibility).

    ``None`` means the platform cannot tell (not macOS or no ApplicationServices).
    """
    if platform.system() != "Darwin":
        return None
    try:
        services = ctypes.cdll.LoadLibrary(ctypes.util.find_library("ApplicationServices") or "")
        services.AXIsProcessTrusted.restype = ctypes.c_bool
        return bool(services.AXIsProcessTrusted())
    except (OSError, TypeError, AttributeError):
        return None


def fl_pid() -> int | None:
    """PID of the running FL Studio (``OsxFL``) process, or ``None``."""
    try:
        found = subprocess.run(
            ["pgrep", "-f", "MacOS/OsxFL"],
            capture_output=True,
            text=True,
            timeout=3.0,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    pids = found.stdout.split()
    if not pids:
        return None
    try:
        return int(pids[0])
    except ValueError:
        return None


def post_shortcut(pid: int, keycode: int = _KEY_Y, flags: int = _FLAG_SHORTCUT) -> bool:
    """Post Cmd+Opt+``keycode`` straight to ``pid``, without focusing it.

    ``CGEventPostToPid`` delivers the keystroke to FL Studio even when another
    app is frontmost or FL lives on a different macOS Space. Activating FL with
    ``open -a`` only works for the current Space and steals the user's focus, so
    the shortcut silently missed whenever the agent was used from another app.
    """
    libraries = _quartz_libraries()
    if libraries is None:
        return False
    cg, cf = libraries
    for is_down in (True, False):
        event = cg.CGEventCreateKeyboardEvent(None, keycode, is_down)
        if not event:
            return False
        cg.CGEventSetFlags(event, flags)
        cg.CGEventPostToPid(pid, event)
        cf.CFRelease(event)
        time.sleep(0.02)
    return True


def _focus_piano_roll_window() -> dict:
    """Ask FL Studio to show and focus the piano roll window."""
    try:
        from fl_studio_mcp.utils.connection import get_connection

        connection = get_connection()
        return {
            "shown": connection.call("ui.show_window", window=PIANO_ROLL_WINDOW),
            "focused": connection.call("ui.focus_window", window=PIANO_ROLL_WINDOW),
        }
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)}


def focus_piano_roll_window() -> dict:
    """Show the piano roll window (for the manual shortcut fallback)."""
    result = _focus_piano_roll_window()
    result["next"] = f"Now press {TRIGGER_KEYSTROKE} in the piano roll."
    return result


def trigger_script(focus_piano_roll: bool = True) -> tuple[bool, str | None]:
    """Send FL Studio's "run last script" shortcut straight to its process."""
    if platform.system() != "Darwin":
        return False, "Auto-trigger is only implemented on macOS; use the shortcut manually."

    if script_primed() is False:
        return False, (
            "FL Studio was started after the last piano roll script run, so "
            "'Run last script again' has nothing to repeat. Run "
            "Tools > Scripting > ComposeWithLLM once in this FL session (it "
            "becomes the last script) and retry; the shortcut works from then on "
            "until FL is restarted."
        )

    pid = fl_pid()
    if pid is None:
        return False, (
            "FL Studio is not running (no OsxFL process). Start it and try again; "
            "the requests stay queued."
        )

    if accessibility_trusted() is False:
        return False, (
            "macOS is blocking synthetic keystrokes, so the shortcut cannot be "
            f"delivered.\n{_accessibility_hint()}"
        )

    if focus_piano_roll:
        _focus_piano_roll_window()

    if not post_shortcut(pid):
        return False, (
            "Could not post the shortcut with CoreGraphics. Use the piano roll "
            f"menu Tools > Scripting > ComposeWithLLM, or press {TRIGGER_KEYSTROKE}."
        )
    return True, None


def read_state(scripts_dir: Path | None = None) -> dict | None:
    """Read the last exported piano roll state with human-readable note names."""
    data = _read_json(_state_file(scripts_dir), None)
    if not isinstance(data, dict):
        return None
    for note in data.get("notes", []):
        try:
            note["note_name"] = note_name(int(note["midi"]))
        except (KeyError, TypeError, ValueError):
            continue
    return data
