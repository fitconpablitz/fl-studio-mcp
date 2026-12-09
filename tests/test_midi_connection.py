import os
import unittest
from pathlib import Path
from unittest import mock

from fl_studio_mcp.utils.midi_connection import MIDIConnection


class FakePort:
    def __init__(self):
        self.messages = []
        self.closed = False

    def send(self, message):
        self.messages.append(message)

    def close(self):
        self.closed = True


class MIDIConnectionTests(unittest.TestCase):
    def test_pick_port_prefers_env_exact(self):
        conn = MIDIConnection()
        with mock.patch.dict(os.environ, {"FL_STUDIO_MCP_MIDI_PORT": "Driver IAC Bus 1"}):
            self.assertEqual(conn._pick_port(["A", "Driver IAC Bus 1"]), "Driver IAC Bus 1")

    def test_pick_port_env_case_insensitive_contains(self):
        conn = MIDIConnection()
        with mock.patch.dict(os.environ, {"FL_STUDIO_MCP_MIDI_PORT": "iac bus 1"}):
            self.assertEqual(conn._pick_port(["Foo", "Driver IAC Bus 1"]), "Driver IAC Bus 1")

    def test_pick_port_prefers_iac_then_loopmidi_then_fl(self):
        conn = MIDIConnection()
        with mock.patch.dict(os.environ, {}, clear=True):
            os.environ.pop("FL_STUDIO_MCP_MIDI_PORT", None)
            self.assertEqual(conn._pick_port(["loopMIDI Port", "Driver IAC Bus 1"]), "Driver IAC Bus 1")
            self.assertEqual(conn._pick_port(["FL Studio", "loopMIDI Port"]), "loopMIDI Port")
            self.assertEqual(conn._pick_port(["Other", "FL Studio MIDI"]), "FL Studio MIDI")

    def test_wait_for_response_accepts_tmp_file(self):
        conn = MIDIConnection()
        conn.response_file = Path(self._tmp("mcp_response.json"))
        conn.response_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = conn.response_file.with_suffix(".json.tmp")
        tmp.write_text('{"success": true, "id": "abc", "pong": true}', encoding="utf-8")
        result = conn._wait_for_response("abc", timeout=0.1)
        self.assertTrue(result["success"])
        self.assertTrue(result["pong"])
        self.assertFalse(tmp.exists())
        self.assertFalse(conn.response_file.exists())

    def test_wait_for_response_ignores_wrong_id(self):
        conn = MIDIConnection()
        conn.response_file = Path(self._tmp("mcp_response2.json"))
        conn.response_file.parent.mkdir(parents=True, exist_ok=True)
        conn.response_file.write_text('{"success": true, "id": "old"}', encoding="utf-8")
        result = conn._wait_for_response("new", timeout=0.05)
        self.assertFalse(result["success"])
        self.assertIn("Timeout", result["error"])

    def test_get_status_shape(self):
        conn = MIDIConnection()
        with mock.patch("fl_studio_mcp.utils.midi_connection.mido", create=True) as _:
            pass
        # No mido import in module scope; patch list via import hook
        with mock.patch.dict("sys.modules", {"mido": mock.Mock(get_output_names=mock.Mock(return_value=["Driver IAC Bus 1"]))}):
            status = conn.get_status()
        self.assertIn("connected", status)
        self.assertIn("available_ports", status)
        self.assertIn("controller_installed", status)

    def _tmp(self, name):
        root = Path(os.environ.get("TMPDIR", "/tmp")) / "fl-studio-mcp-tests"
        root.mkdir(parents=True, exist_ok=True)
        return root / name


if __name__ == "__main__":
    unittest.main()
