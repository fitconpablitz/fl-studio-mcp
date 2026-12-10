"""Bridge to FL Studio's Piano roll scripting API (ComposeWithLLM).

FL Studio's MIDI controller API cannot create piano-roll notes, but the Piano
roll scripting API (``flpianoroll``) can. This module coordinates the same
file-queue pattern used by the MIDI bridge:

1. The server writes note requests to ``mcp_request.json``.
2. The server triggers FL Studio's "run last script" shortcut.
3. ``ComposeWithLLM.pyscript`` edits the active piano roll and exports state.
4. The server reads ``mcp_response.json`` and ``piano_roll_state.json``.

Auto-triggering uses macOS UI scripting, so it needs Accessibility permission
for the application that runs the MCP server (OpenCode, Terminal, Claude...).
Without it, requests are still queued and can be processed with the keyboard
shortcut (Cmd+Opt+Y) or from the piano roll's Tools > Scripting menu.
"""

from __future__ import annotations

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


def trigger_script(timeout: float = 8.0) -> tuple[bool, str | None]:
    """Bring FL Studio to the front and send the "run last script" shortcut."""
    if platform.system() != "Darwin":
        return False, "Auto-trigger is only implemented on macOS; use the shortcut manually."

    app = host.fl_app_name() or "FL Studio 2026"
    if script_primed() is False:
        return False, (
            "FL Studio was started after the last piano roll script run, so "
            "'Run last script again' has nothing to repeat. Run "
            "Tools > Scripting > ComposeWithLLM once in this FL session (it "
            "becomes the last script) and retry; the shortcut works from then on "
            "until FL is restarted."
        )
    try:
        # ``open -a`` activates FL Studio without Apple Events, so no Automation
        # permission is needed; only Accessibility for the keystroke is.
        subprocess.run(
            ["open", "-a", app],
            capture_output=True,
            text=True,
            timeout=5.0,
            check=False,
        )
        time.sleep(0.4)
        result = subprocess.run(
            [
                "osascript",
                "-e",
                'tell application "System Events" to keystroke "y" '
                "using {command down, option down}",
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return False, (
            "osascript timed out. macOS is probably showing a permission dialog: "
            "accept it (OpenCode wants to control 'System Events') and try again.\n"
            f"{_accessibility_hint()}"
        )
    except OSError as exc:
        return False, str(exc)

    if result.returncode != 0:
        error = result.stderr.strip() or "osascript could not send the shortcut"
        lowered = error.lower()
        if (
            "assistive access" in lowered
            or "keystrokes" in lowered
            or "not allowed" in lowered
            or "(1002)" in lowered
        ):
            error = f"{error}\n{_accessibility_hint()}"
        return False, error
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
