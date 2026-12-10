import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fl_studio_mcp.utils import piano_roll


class PianoRollValidationTests(unittest.TestCase):
    def test_normalize_notes(self):
        notes = piano_roll.normalize_notes(
            [{"midi": 60, "time": 1, "duration": 2, "velocity": 0.5}]
        )
        self.assertEqual(
            notes,
            [{"midi": 60, "time": 1.0, "duration": 2.0, "velocity": 0.5}],
        )

    def test_rejects_bad_midi(self):
        with self.assertRaises(ValueError):
            piano_roll.normalize_notes([{"midi": 128, "duration": 1}])

    def test_rejects_bad_duration(self):
        with self.assertRaises(ValueError):
            piano_roll.normalize_notes([{"midi": 60, "duration": 0}])

    def test_rejects_bad_velocity(self):
        with self.assertRaises(ValueError):
            piano_roll.normalize_notes([{"midi": 60, "duration": 1, "velocity": 1.5}])

    def test_rejects_missing_fields(self):
        with self.assertRaises(ValueError):
            piano_roll.normalize_notes([{"duration": 1}])


class PianoRollQueueTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_queue_and_pending_count(self):
        ids = piano_roll.queue_requests(
            [{"action": "add_notes", "notes": []}], scripts_dir=self.dir
        )
        self.assertEqual(len(ids), 1)
        self.assertEqual(piano_roll.pending_count(self.dir), 1)
        data = json.loads((self.dir / "mcp_request.json").read_text())
        self.assertEqual(data[0]["id"], ids[0])

    def test_wait_for_response_matches_ids(self):
        ids = piano_roll.queue_requests([{"action": "clear"}], scripts_dir=self.dir)
        (self.dir / "mcp_response.json").write_text(
            json.dumps({"status": "success", "request_ids": ids, "notes_added": 3})
        )
        response = piano_roll.wait_for_response(ids, timeout=0.5, scripts_dir=self.dir)
        self.assertIsNotNone(response)
        self.assertEqual(response["notes_added"], 3)
        self.assertFalse((self.dir / "mcp_response.json").exists())

    def test_wait_for_response_ignores_other_ids(self):
        (self.dir / "mcp_response.json").write_text(
            json.dumps({"status": "success", "request_ids": ["other"]})
        )
        response = piano_roll.wait_for_response(["mine"], timeout=0.1, scripts_dir=self.dir)
        self.assertIsNone(response)

    def test_read_state_adds_note_names(self):
        (self.dir / "piano_roll_state.json").write_text(
            json.dumps({"ppq": 96, "noteCount": 1, "notes": [{"midi": 60}]})
        )
        state = piano_roll.read_state(self.dir)
        self.assertEqual(state["notes"][0]["note_name"], "C4")


class TriggerTests(unittest.TestCase):
    def test_trigger_reports_accessibility_help(self):
        failure = subprocess.CompletedProcess(
            args=["osascript"],
            returncode=1,
            stdout="",
            stderr="execution error: System Events got an error: osascript is not "
            "allowed to send keystrokes. (1002)",
        )
        with mock.patch.object(piano_roll.platform, "system", return_value="Darwin"):
            with mock.patch.object(piano_roll.host, "fl_app_name", return_value="FL Studio 2026"):
                with mock.patch.object(piano_roll.subprocess, "run", return_value=failure):
                    with mock.patch.object(
                        piano_roll.host,
                        "accessibility_hint",
                        return_value="Grant Accessibility to /Applications/OpenCode.app.",
                    ):
                        ok, error = piano_roll.trigger_script()
        self.assertFalse(ok)
        self.assertIn("1002", error)
        self.assertIn("/Applications/OpenCode.app", error)

    def test_trigger_success(self):
        success = subprocess.CompletedProcess(
            args=["osascript"], returncode=0, stdout="", stderr=""
        )
        with mock.patch.object(piano_roll.platform, "system", return_value="Darwin"):
            with mock.patch.object(piano_roll.host, "fl_app_name", return_value="FL Studio 2026"):
                with mock.patch.object(piano_roll.subprocess, "run", return_value=success):
                    ok, error = piano_roll.trigger_script()
        self.assertTrue(ok)
        self.assertIsNone(error)

    def test_trigger_unsupported_platform(self):
        with mock.patch.object(piano_roll.platform, "system", return_value="Windows"):
            ok, error = piano_roll.trigger_script()
        self.assertFalse(ok)
        self.assertIn("macOS", error)

    def test_trigger_timeout_mentions_permission_dialog(self):
        opened = subprocess.CompletedProcess(args=["open"], returncode=0, stdout="", stderr="")
        with mock.patch.object(piano_roll.platform, "system", return_value="Darwin"):
            with mock.patch.object(piano_roll.host, "fl_app_name", return_value="FL Studio 2026"):
                with mock.patch.object(piano_roll.time, "sleep"):
                    with mock.patch.object(
                        piano_roll.subprocess,
                        "run",
                        side_effect=[opened, subprocess.TimeoutExpired("osascript", 8)],
                    ):
                        with mock.patch.object(
                            piano_roll.host,
                            "accessibility_hint",
                            return_value="Grant Accessibility to /Applications/OpenCode.app.",
                        ):
                            ok, error = piano_roll.trigger_script()
        self.assertFalse(ok)
        self.assertIn("permission dialog", error)
        self.assertIn("/Applications/OpenCode.app", error)


if __name__ == "__main__":
    unittest.main()
