"""High level FL Studio connection wrapper."""

from __future__ import annotations

from typing import Any

from fl_studio_mcp.utils.midi_connection import get_connection as get_midi_connection
from fl_studio_mcp.utils.midi_connection import reset_connection as reset_midi_connection


class FLConnection:
    """Thin wrapper around :class:`MIDIConnection` used by all tools."""

    def __init__(self) -> None:
        self._midi = get_midi_connection()

    def ensure_connected(self) -> None:
        self._midi.ensure_connected()

    @property
    def is_connected(self) -> bool:
        return self._midi.is_connected

    @property
    def connection_error(self) -> str | None:
        return self._midi.connection_error

    def send_command(
        self,
        action: str,
        params: dict[str, Any] | None = None,
        timeout: float = 5.0,
    ) -> dict[str, Any]:
        return self._midi.send_command(action, params, timeout)

    def call(self, action: str, **params: Any) -> dict[str, Any]:
        """Send a command and normalise failures to ``{"error": ...}``."""
        result = self.send_command(action, params)
        if result.get("success"):
            return result
        return {"error": result.get("error", "Unknown error"), "details": result}

    def get_status(self) -> dict[str, Any]:
        return self._midi.get_status()

    # Raw MIDI helpers (independent of the controller script).
    def send_note(self, *args: Any, **kwargs: Any) -> None:
        self._midi.send_note(*args, **kwargs)

    def send_cc(self, *args: Any, **kwargs: Any) -> None:
        self._midi.send_cc(*args, **kwargs)

    def send_program_change(self, *args: Any, **kwargs: Any) -> None:
        self._midi.send_program_change(*args, **kwargs)

    def send_all_notes_off(self, *args: Any, **kwargs: Any) -> None:
        self._midi.send_all_notes_off(*args, **kwargs)


_connection: FLConnection | None = None


def get_connection() -> FLConnection:
    global _connection
    if _connection is None:
        _connection = FLConnection()
    return _connection


def reset_connection() -> None:
    global _connection
    reset_midi_connection()
    _connection = None
