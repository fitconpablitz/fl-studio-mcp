"""Tests for the packaged ComposeWithLLM piano-roll script.

FL Studio only provides ``flpianoroll`` inside its own process, so these tests
load the real script with a small in-memory fake of that module and exercise the
request queue, note editing and response files.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import types
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path

SCRIPT_PATH = (
    Path(__file__).resolve().parents[1] / "src/fl_studio_mcp/piano_roll/ComposeWithLLM.pyscript"
)


class FakeNote:
    def __init__(self) -> None:
        self.number = 60
        self.time = 0
        self.length = 0
        self.velocity = 0.8
        self.pan = 0.0
        self.color = 0
        self.selected = False
        self.muted = False


class FakeScore:
    PPQ = 96

    def __init__(self) -> None:
        self.notes: list[FakeNote] = []

    @property
    def noteCount(self) -> int:
        return len(self.notes)

    def addNote(self, note: FakeNote) -> None:  # noqa: N802 - FL API naming
        self.notes.append(note)

    def getNote(self, index: int) -> FakeNote:  # noqa: N802 - FL API naming
        return self.notes[index]

    def deleteNote(self, index: int) -> None:  # noqa: N802 - FL API naming
        del self.notes[index]


def load_script():
    """Import the .pyscript file as a module with a fake flpianoroll."""
    fake_module = types.ModuleType("flpianoroll")
    fake_module.Note = FakeNote
    fake_module.score = FakeScore()
    sys.modules["flpianoroll"] = fake_module

    loader = SourceFileLoader("compose_with_llm_under_test", str(SCRIPT_PATH))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module, fake_module.score


class PianoRollScriptTests(unittest.TestCase):
    def setUp(self) -> None:
        self.script, self.score = load_script()
        self.temp = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp.name)
        self.script.SCRIPT_DIR = self.dir
        self.script.REQUEST_FILE = self.dir / "mcp_request.json"
        self.script.RESPONSE_FILE = self.dir / "mcp_response.json"
        self.script.STATE_FILE = self.dir / "piano_roll_state.json"

    def tearDown(self) -> None:
        self.temp.cleanup()
        sys.modules.pop("flpianoroll", None)

    def queue(self, requests) -> None:
        self.script.REQUEST_FILE.write_text(json.dumps(requests))

    def response(self) -> dict:
        return json.loads(self.script.RESPONSE_FILE.read_text())

    def state(self) -> dict:
        return json.loads(self.script.STATE_FILE.read_text())

    def test_add_notes_converts_beats_to_ticks(self):
        self.queue(
            [
                {
                    "action": "add_notes",
                    "id": "a",
                    "notes": [{"midi": 60, "time": 0.5, "duration": 1.5, "velocity": 0.5}],
                }
            ]
        )
        self.script.apply()

        self.assertEqual(self.response()["status"], "success")
        self.assertEqual(self.response()["request_ids"], ["a"])
        self.assertEqual(self.response()["notes_added"], 1)

        note = self.score.notes[0]
        self.assertEqual(note.number, 60)
        self.assertEqual(note.time, 48)
        self.assertEqual(note.length, 144)
        self.assertEqual(note.velocity, 0.5)

    def test_clear_then_add_in_one_run(self):
        self.score.addNote(FakeNote())
        self.queue(
            [
                {"action": "clear", "id": "1"},
                {
                    "action": "add_notes",
                    "id": "2",
                    "notes": [{"midi": 72, "time": 0, "duration": 1}],
                },
            ]
        )
        self.script.apply()

        result = self.response()
        self.assertEqual(result["notes_deleted"], 1)
        self.assertEqual(result["notes_added"], 1)
        self.assertEqual([note.number for note in self.score.notes], [72])

    def test_delete_notes_matches_midi_and_time(self):
        for midi in (60, 64, 67):
            note = FakeNote()
            note.number = midi
            self.score.addNote(note)
        self.queue([{"action": "delete_notes", "id": "d", "notes": [{"midi": 64, "time": 0}]}])
        self.script.apply()

        self.assertEqual(self.response()["notes_deleted"], 1)
        self.assertEqual([note.number for note in self.score.notes], [60, 67])

    def test_clips_notes_to_valid_midi_range(self):
        self.queue(
            [
                {
                    "action": "add_notes",
                    "notes": [{"midi": 200, "time": -3, "duration": 1}],
                }
            ]
        )
        self.script.apply()

        note = self.score.notes[0]
        self.assertEqual(note.number, 127)
        self.assertEqual(note.time, 0)

    def test_exports_state_and_writes_empty_queue(self):
        self.queue([{"action": "add_notes", "notes": [{"midi": 60, "duration": 2}]}])
        self.script.apply()

        state = self.state()
        self.assertEqual(state["ppq"], 96)
        self.assertEqual(state["noteCount"], 1)
        self.assertEqual(state["notes"][0]["duration"], 2.0)
        self.assertEqual(json.loads(self.script.REQUEST_FILE.read_text()), [])

    def test_empty_queue_responds_noop(self):
        self.script.apply()

        result = self.response()
        self.assertEqual(result["status"], "noop")
        self.assertEqual(result["notes_added"], 0)
        self.assertTrue(self.script.STATE_FILE.exists())

    def test_unknown_action_is_reported_and_queue_cleared(self):
        self.queue([{"action": "explode", "id": "x"}])
        self.script.apply()

        result = self.response()
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["skipped_actions"], ["explode"])
        self.assertEqual(json.loads(self.script.REQUEST_FILE.read_text()), [])

    def test_broken_request_reports_error_and_clears_queue(self):
        self.queue([{"action": "add_notes", "notes": [{"time": 0, "duration": 1}]}])
        self.script.apply()

        result = self.response()
        self.assertEqual(result["status"], "error")
        self.assertIn("midi", result["message"])
        self.assertEqual(json.loads(self.script.REQUEST_FILE.read_text()), [])

    def test_temp_files_are_cleaned(self):
        stale = self.dir / "mcp_request.json.tmp"
        stale.write_text("junk")
        self.script.apply()
        self.assertFalse(stale.exists())


if __name__ == "__main__":
    unittest.main()
