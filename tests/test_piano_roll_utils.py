import json
import os
import tempfile
import time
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
    def setUp(self):
        self.primed = mock.patch.object(piano_roll, "script_primed", return_value=True)
        self.primed.start()
        self.addCleanup(self.primed.stop)
        self.focus = mock.patch.object(piano_roll, "_focus_piano_roll_window", return_value={})
        self.focus_mock = self.focus.start()
        self.addCleanup(self.focus.stop)
        self.pid = mock.patch.object(piano_roll, "fl_pid", return_value=1414)
        self.pid.start()
        self.addCleanup(self.pid.stop)
        self.trusted = mock.patch.object(piano_roll, "accessibility_trusted", return_value=True)
        self.trusted.start()
        self.addCleanup(self.trusted.stop)
        self.post = mock.patch.object(piano_roll, "post_shortcut", return_value=True)
        self.post_mock = self.post.start()
        self.addCleanup(self.post.stop)
        self.darwin = mock.patch.object(piano_roll.platform, "system", return_value="Darwin")
        self.darwin.start()
        self.addCleanup(self.darwin.stop)

    def test_trigger_posts_shortcut_to_fl_pid(self):
        # The event goes straight to the process: no app activation, no focus theft.
        ok, error = piano_roll.trigger_script()
        self.assertTrue(ok)
        self.assertIsNone(error)
        self.post_mock.assert_called_once_with(1414)

    def test_trigger_sends_command_option_y(self):
        with mock.patch.object(piano_roll.subprocess, "run") as run:
            with mock.patch.object(piano_roll, "fl_pid") as pid:
                pid.side_effect = lambda: 1414
                self.assertTrue(piano_roll.post_shortcut(1414))
        run.assert_not_called()
        self.assertEqual(piano_roll.macos_keys.KEY_Y, 16)
        self.assertEqual(piano_roll._FLAG_SHORTCUT, (1 << 20) | (1 << 19))

    def test_trigger_reports_missing_accessibility(self):
        with mock.patch.object(piano_roll, "accessibility_trusted", return_value=False):
            with mock.patch.object(
                piano_roll.host,
                "accessibility_hint",
                return_value="Grant Accessibility to /Applications/OpenCode.app.",
            ):
                ok, error = piano_roll.trigger_script()
        self.assertFalse(ok)
        self.assertIn("/Applications/OpenCode.app", error)
        self.post_mock.assert_not_called()

    def test_trigger_stops_when_fl_is_not_running(self):
        with mock.patch.object(piano_roll, "fl_pid", return_value=None):
            ok, error = piano_roll.trigger_script()
        self.assertFalse(ok)
        self.assertIn("not running", error)
        self.post_mock.assert_not_called()

    def test_trigger_stops_when_script_is_not_primed(self):
        with mock.patch.object(piano_roll, "script_primed", return_value=False):
            ok, error = piano_roll.trigger_script()
        self.assertFalse(ok)
        self.assertIn("Tools > Scripting > ComposeWithLLM", error)
        self.post_mock.assert_not_called()

    def test_trigger_can_skip_focus(self):
        ok, _ = piano_roll.trigger_script(focus_piano_roll=False)
        self.assertTrue(ok)
        self.focus_mock.assert_not_called()

    def test_trigger_focuses_piano_roll_by_default(self):
        piano_roll.trigger_script()
        self.focus_mock.assert_called_once()

    def test_trigger_unsupported_platform(self):
        with mock.patch.object(piano_roll.platform, "system", return_value="Windows"):
            ok, error = piano_roll.trigger_script()
        self.assertFalse(ok)
        self.assertIn("macOS", error)
        self.post_mock.assert_not_called()

    def test_trigger_reports_coregraphics_failure(self):
        with mock.patch.object(piano_roll, "post_shortcut", return_value=False):
            ok, error = piano_roll.trigger_script()
        self.assertFalse(ok)
        self.assertIn("CoreGraphics", error)


class PostShortcutTests(unittest.TestCase):
    def test_post_shortcut_without_coregraphics(self):
        with mock.patch.object(piano_roll.macos_keys, "_quartz_libraries", return_value=None):
            self.assertFalse(piano_roll.post_shortcut(1414))


class PrimingTests(unittest.TestCase):
    def test_parse_etime(self):
        self.assertEqual(piano_roll._parse_etime("08:32"), 512)
        self.assertEqual(piano_roll._parse_etime("02:03:04"), 7384)
        self.assertEqual(piano_roll._parse_etime("1-02:03:04"), 93784)
        self.assertIsNone(piano_roll._parse_etime(""))

    def test_script_not_primed_after_fl_restart(self):
        with tempfile.TemporaryDirectory() as name:
            directory = Path(name)
            state = directory / "piano_roll_state.json"
            state.write_text("{}")
            old = time.time() - 7200
            os.utime(state, (old, old))
            with mock.patch.object(piano_roll, "fl_elapsed_seconds", return_value=600):
                self.assertFalse(piano_roll.script_primed(directory))

    def test_script_primed_when_state_is_newer_than_fl(self):
        with tempfile.TemporaryDirectory() as name:
            directory = Path(name)
            (directory / "piano_roll_state.json").write_text("{}")
            with mock.patch.object(piano_roll, "fl_elapsed_seconds", return_value=600):
                self.assertTrue(piano_roll.script_primed(directory))

    def test_script_primed_missing_state(self):
        with tempfile.TemporaryDirectory() as name:
            with mock.patch.object(piano_roll, "fl_elapsed_seconds", return_value=600):
                self.assertFalse(piano_roll.script_primed(Path(name)))

    def test_script_primed_unknown_when_fl_not_running(self):
        with tempfile.TemporaryDirectory() as name:
            with mock.patch.object(piano_roll, "fl_elapsed_seconds", return_value=None):
                self.assertIsNone(piano_roll.script_primed(Path(name)))

    def test_trigger_explains_missing_prime(self):
        with mock.patch.object(piano_roll.platform, "system", return_value="Darwin"):
            with mock.patch.object(piano_roll, "script_primed", return_value=False):
                with mock.patch.object(piano_roll.subprocess, "run") as run:
                    ok, error = piano_roll.trigger_script()
        self.assertFalse(ok)
        self.assertIn("Tools > Scripting > ComposeWithLLM", error)
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
