"""MIDI + JSON bridge to FL Studio.

Communication flow (same pattern as karl-andres/fl-studio-mcp):

1. Write ``mcp_command.json`` next to the FL controller script.
2. Send MIDI note 127 (the trigger) on the IAC / loopMIDI port.
3. FL Studio's ``FL Studio MCP Controller`` executes the command.
4. Read ``mcp_response.json`` and return it.

The command carries a unique id, so a stale response from a previous call can
never be mistaken for the response to the current one.
"""

from __future__ import annotations

import json
import os
import platform
import time
import uuid
from pathlib import Path
from typing import Any

TRIGGER_NOTE = 127
TRIGGER_VELOCITY = 127
DEFAULT_TIMEOUT_SECONDS = 5.0
RESPONSE_POLL_INTERVAL_SECONDS = 0.02
MIDI_PORT_ENV_VAR = "FL_STUDIO_MCP_MIDI_PORT"


def get_fl_hardware_dir() -> Path:
    """Return FL Studio's ``Settings/Hardware/FLStudioMCP`` folder."""
    system = platform.system()
    if system == "Windows":
        base = Path(os.environ.get("USERPROFILE", "~")) / "Documents"
    elif system == "Darwin":
        base = Path.home() / "Documents"
    else:
        base = Path.home()
    return base / "Image-Line" / "FL Studio" / "Settings" / "Hardware" / "FLStudioMCP"


class MIDIConnection:
    """Bidirectional command channel to the FL Studio controller script."""

    def __init__(self) -> None:
        self._port = None
        self._port_name: str | None = None
        self._connected = False
        self._error: str | None = None

        self.hardware_dir = get_fl_hardware_dir()
        self.command_file = self.hardware_dir / "mcp_command.json"
        self.response_file = self.hardware_dir / "mcp_response.json"

    # -- connection --------------------------------------------------------

    @property
    def is_connected(self) -> bool:
        return self._connected and self._port is not None

    @property
    def connection_error(self) -> str | None:
        return self._error

    @property
    def port_name(self) -> str | None:
        return self._port_name

    def _pick_port(self, ports: list[str]) -> str | None:
        requested = os.environ.get("FL_STUDIO_MCP_MIDI_PORT")
        if requested:
            for name in ports:
                if name == requested:
                    return name
            for name in ports:
                if requested.lower() in name.lower():
                    return name
            return None
        for name in ports:
            if "IAC" in name:
                return name
        for name in ports:
            if "loopMIDI" in name:
                return name
        for name in ports:
            if "FL" in name.upper():
                return name
        return ports[0] if ports else None

    def connect(self) -> bool:
        if self.is_connected:
            return True
        try:
            import mido
        except ImportError:
            self._error = "mido is not installed (pip install mido python-rtmidi)"
            return False

        try:
            ports = list(mido.get_output_names())
        except Exception as exc:  # noqa: BLE001
            self._error = f"Could not list MIDI ports: {exc}"
            return False

        if not ports:
            self._error = (
                "No MIDI output ports found. On macOS open Audio MIDI Setup and "
                "enable the IAC Driver (Window > Show MIDI Studio > IAC Driver > "
                "Device is online)."
            )
            return False

        target = self._pick_port(ports)
        if target is None:
            self._error = (
                f"MIDI port '{os.environ.get(MIDI_PORT_ENV_VAR)}' not found. "
                f"Available: {ports}"
            )
            return False

        try:
            self._port = mido.open_output(target)
            self._port_name = target
            self._connected = True
            self._error = None
            return True
        except Exception as exc:  # noqa: BLE001
            self._error = f"Could not open MIDI port '{target}': {exc}"
            return False

    def disconnect(self) -> None:
        if self._port is not None:
            try:
                self._port.close()
            except Exception:
                pass
        self._port = None
        self._port_name = None
        self._connected = False

    def ensure_connected(self) -> None:
        if not self.is_connected and not self.connect():
            raise RuntimeError(self._error or "Could not connect to FL Studio via MIDI")

    # -- low level MIDI ----------------------------------------------------

    def send_note(
        self,
        note: int,
        velocity: int = 100,
        channel: int = 0,
        duration: float = 0.1,
    ) -> None:
        import mido

        self.ensure_connected()
        self._port.send(
            mido.Message("note_on", note=note, velocity=velocity, channel=channel)
        )
        if duration > 0:
            time.sleep(duration)
            self._port.send(
                mido.Message("note_off", note=note, velocity=0, channel=channel)
            )

    def send_cc(self, control: int, value: int, channel: int = 0) -> None:
        import mido

        self.ensure_connected()
        self._port.send(
            mido.Message("control_change", control=control, value=value, channel=channel)
        )

    def send_program_change(self, program: int, channel: int = 0) -> None:
        import mido

        self.ensure_connected()
        self._port.send(
            mido.Message("program_change", program=program, channel=channel)
        )

    def send_all_notes_off(self, channel: int = 0) -> None:
        self.send_cc(123, 0, channel=channel)

    # -- command bridge ----------------------------------------------------

    def send_command(
        self,
        action: str,
        params: dict[str, Any] | None = None,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> dict[str, Any]:
        self.ensure_connected()

        command_id = uuid.uuid4().hex
        command = {"id": command_id, "action": action, "params": params or {}}

        try:
            self._write_json(self.command_file, command)
        except Exception as exc:  # noqa: BLE001
            return {"success": False, "error": f"Could not write command file: {exc}"}

        # Remove a stale response from an earlier call.
        try:
            if self.response_file.exists():
                self.response_file.unlink()
        except Exception:
            pass

        try:
            import mido

            self._port.send(
                mido.Message(
                    "note_on", note=TRIGGER_NOTE, velocity=TRIGGER_VELOCITY, channel=0
                )
            )
            self._port.send(
                mido.Message("note_off", note=TRIGGER_NOTE, velocity=0, channel=0)
            )
        except Exception as exc:  # noqa: BLE001
            return {"success": False, "error": f"Could not send MIDI trigger: {exc}"}

        return self._wait_for_response(command_id, timeout)

    @staticmethod
    def _write_json(path: Path, payload: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)

    def _wait_for_response(
        self, command_id: str, timeout: float
    ) -> dict[str, Any]:
        deadline = time.monotonic() + timeout
        # A build of FL Studio's embedded Python can fail os.replace(), leaving
        # a complete response in the .tmp file. Accept either location.
        candidates = [
            self.response_file,
            self.response_file.with_suffix(self.response_file.suffix + ".tmp"),
        ]
        while time.monotonic() < deadline:
            for candidate in candidates:
                if not candidate.exists():
                    continue
                try:
                    with open(candidate, "r", encoding="utf-8") as handle:
                        data = json.load(handle)
                except (json.JSONDecodeError, OSError):
                    continue

                if data.get("id") not in (None, command_id):
                    # Response for a previous command; wait for ours.
                    continue

                for path in candidates:
                    try:
                        path.unlink()
                    except Exception:
                        pass
                return data

            time.sleep(RESPONSE_POLL_INTERVAL_SECONDS)

        return {
            "success": False,
            "error": (
                f"Timeout after {timeout}s waiting for FL Studio. Check that:\n"
                "  1. FL Studio is running.\n"
                "  2. Options > MIDI settings has the IAC Driver input assigned to "
                "'FL Studio MCP Controller'.\n"
                "  3. The controller script is installed (call fl_install_controller).\n"
                "  4. The IAC Driver is online in Audio MIDI Setup."
            ),
            "command_file": str(self.command_file),
            "response_file": str(self.response_file),
        }

    # -- status ------------------------------------------------------------

    def get_status(self) -> dict[str, Any]:
        try:
            import mido

            ports = list(mido.get_output_names())
        except Exception:
            ports = []

        return {
            "connected": self.is_connected,
            "port_name": self._port_name,
            "available_ports": ports,
            "hardware_dir": str(self.hardware_dir),
            "controller_installed": self.controller_path().exists(),
            "command_file": str(self.command_file),
            "response_file": str(self.response_file),
            "error": self._error,
        }

    @staticmethod
    def controller_path() -> Path:
        return get_fl_hardware_dir() / "device_FLStudioMCP.py"


_connection: MIDIConnection | None = None


def get_connection() -> MIDIConnection:
    global _connection
    if _connection is None:
        _connection = MIDIConnection()
    return _connection


def reset_connection() -> None:
    global _connection
    if _connection is not None:
        _connection.disconnect()
        _connection = None
