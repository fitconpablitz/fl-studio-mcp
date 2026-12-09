import unittest

from fl_studio_mcp.utils import theory


class TheoryTests(unittest.TestCase):
    def test_note_names(self):
        self.assertEqual(theory.parse_note_name("C4"), 60)
        self.assertEqual(theory.parse_note_name("F#3"), 54)
        self.assertEqual(theory.parse_note_name("Bb5"), 82)
        self.assertEqual(theory.note_name(60), "C4")

    def test_scale_and_chord(self):
        self.assertEqual(theory.scale_notes(60, "major"), [60, 62, 64, 65, 67, 69, 71, 72])
        self.assertEqual(theory.chord_notes(60, "major"), [60, 64, 67])
        self.assertEqual(theory.chord_notes(57, "min7"), [57, 60, 64, 67])

    def test_roman_chords(self):
        self.assertEqual(theory.roman_to_chord("I", "C", "major"), [60, 64, 67])
        self.assertEqual(theory.roman_to_chord("V", "C", "major"), [67, 71, 74])
        self.assertEqual(theory.roman_to_chord("vi", "C", "major"), [69, 72, 76])
        self.assertEqual(theory.roman_to_chord("V7", "C", "major"), [67, 71, 74, 77])
        self.assertEqual(theory.roman_to_chord("bVII", "C", "major"), [70, 74, 77])

    def test_progression_timing(self):
        notes = theory.build_chord_progression("I-V-vi-IV", beats_per_chord=4)
        starts = sorted({note["time"] for note in notes})
        self.assertEqual(starts, [0, 4, 8, 12])
        self.assertTrue(all(note["duration"] == 4 for note in notes))

    def test_bass_line(self):
        notes = theory.build_bass_line("I-V", octave=2)
        self.assertEqual([note["midi"] for note in notes], [36, 43])

    def test_melody_is_deterministic_with_seed(self):
        first = theory.build_melody(seed=42, bars=2)
        second = theory.build_melody(seed=42, bars=2)
        self.assertEqual(first, second)
        self.assertTrue(all(0 <= note["midi"] <= 127 for note in first))

    def test_harmony_third(self):
        melody = [{"midi": 60, "time": 0, "duration": 1, "velocity": 0.8}]
        harmony = theory.harmonize(melody, key="C", scale="major", interval="third")
        self.assertEqual(harmony[0]["midi"], 64)
        self.assertEqual(harmony[0]["time"], 0)

    def test_flatten_layers(self):
        notes = theory.flatten_layers(
            [
                {"notes": [{"midi": 60, "time": 0, "duration": 1, "velocity": 0.8}]},
                {
                    "offset": 4,
                    "velocity_scale": 0.5,
                    "notes": [{"midi": 64, "time": 0, "duration": 1, "velocity": 0.8}],
                },
            ]
        )
        self.assertEqual(notes[1]["time"], 4)
        self.assertEqual(notes[1]["velocity"], 0.4)

    def test_repeat_progression(self):
        self.assertEqual(theory.repeat_progression("I-V", 5), ["I", "V", "I", "V", "I"])

    def test_unknown_scale_and_chord(self):
        with self.assertRaises(ValueError):
            theory.scale_notes(60, "nope")
        with self.assertRaises(ValueError):
            theory.chord_notes(60, "nope")


if __name__ == "__main__":
    unittest.main()
