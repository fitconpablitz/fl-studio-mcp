"""Music-theory helpers for the ComposeWithLLM piano-roll tools.

These functions are pure Python: no FL Studio, MIDI or MCP dependency, so
they can be unit tested anywhere. Notes use the same JSON shape as the piano
roll bridge::

    {"midi": 60, "time": 0.0, "duration": 1.0, "velocity": 0.8}

``time`` and ``duration`` are measured in quarter notes (beats), which is what
FL Studio's piano-roll scripting API exposes through ``score.PPQ``.
"""

from __future__ import annotations

import random
import re
from collections.abc import Sequence

NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")

SCALES: dict[str, tuple[int, ...]] = {
    "major": (0, 2, 4, 5, 7, 9, 11),
    "minor": (0, 2, 3, 5, 7, 8, 10),
    "harmonic_minor": (0, 2, 3, 5, 7, 8, 11),
    "melodic_minor": (0, 2, 3, 5, 7, 9, 11),
    "dorian": (0, 2, 3, 5, 7, 9, 10),
    "phrygian": (0, 1, 3, 5, 7, 8, 10),
    "lydian": (0, 2, 4, 6, 7, 9, 11),
    "mixolydian": (0, 2, 4, 5, 7, 9, 10),
    "locrian": (0, 1, 3, 5, 6, 8, 10),
    "pentatonic_major": (0, 2, 4, 7, 9),
    "pentatonic_minor": (0, 3, 5, 7, 10),
    "blues": (0, 3, 5, 6, 7, 10),
}

CHORD_QUALITIES: dict[str, tuple[int, ...]] = {
    "major": (0, 4, 7),
    "minor": (0, 3, 7),
    "dim": (0, 3, 6),
    "aug": (0, 4, 8),
    "sus2": (0, 2, 7),
    "sus4": (0, 5, 7),
    "6": (0, 4, 7, 9),
    "maj7": (0, 4, 7, 11),
    "min7": (0, 3, 7, 10),
    "dom7": (0, 4, 7, 10),
    "dim7": (0, 3, 6, 9),
    "min7b5": (0, 3, 6, 10),
}

_ROMAN_RE = re.compile(r"^([b#]?)([ivIV]+)(.*)$")
_ROMAN_DEGREES = {"I": 0, "II": 1, "III": 2, "IV": 3, "V": 4, "VI": 5, "VII": 6}
_NOTE_RE = re.compile(r"^([A-Ga-g])([#b]?)(-?\d+)$")


def _clip(value: int) -> int:
    return max(0, min(127, value))


def parse_note_name(name: str) -> int:
    """Convert a scientific-pitch name to MIDI (``C4`` = 60)."""
    match = _NOTE_RE.match(name.strip())
    if not match:
        raise ValueError(f"Invalid note name: {name!r} (expected e.g. C4, F#3, Bb5)")
    letter, accidental, octave = match.groups()
    pitch = NOTE_NAMES.index(letter.upper())
    if accidental == "#":
        pitch += 1
    elif accidental == "b":
        pitch -= 1
    return 12 * (int(octave) + 1) + pitch


def note_name(midi: int) -> str:
    """Convert a MIDI number to a scientific-pitch name (``60`` -> ``C4``)."""
    value = int(midi)
    return f"{NOTE_NAMES[value % 12]}{value // 12 - 1}"


def scale_intervals(scale: str) -> tuple[int, ...]:
    """Return the semitone intervals for a named scale."""
    key = scale.strip().lower()
    if key not in SCALES:
        raise ValueError(f"Unknown scale: {scale!r}. Available: {', '.join(sorted(SCALES))}")
    return SCALES[key]


def scale_notes(root_midi: int, scale: str, count: int = 8) -> list[int]:
    """Return ``count`` ascending notes of a scale starting at ``root_midi``."""
    intervals = scale_intervals(scale)
    notes: list[int] = []
    for index in range(int(count)):
        octave, degree = divmod(index, len(intervals))
        notes.append(root_midi + intervals[degree] + 12 * octave)
    return notes


def chord_notes(root_midi: int, quality: str) -> list[int]:
    """Return the MIDI notes of a chord built on ``root_midi``."""
    key = quality.strip().lower()
    if key not in CHORD_QUALITIES:
        raise ValueError(
            f"Unknown chord quality: {quality!r}. Available: {', '.join(sorted(CHORD_QUALITIES))}"
        )
    return [root_midi + offset for offset in CHORD_QUALITIES[key]]


def _degree_midi(root_midi: int, intervals: Sequence[int], degree: int, octave: int = 0) -> int:
    octave_shift, step = divmod(degree, len(intervals))
    return root_midi + intervals[step] + 12 * (octave_shift + octave)


def _diatonic_chord(
    root_midi: int, intervals: Sequence[int], degree: int, seventh: bool = False
) -> list[int]:
    size = 7 if seventh else 5
    return [_degree_midi(root_midi, intervals, degree + step) for step in range(0, size, 2)]


def _quality_from_suffix(suffix: str, lowercase: bool) -> str:
    text = suffix.strip().lower()
    if "dim7" in text or "°7" in suffix:
        return "dim7"
    if "dim" in text or "°" in suffix:
        return "dim"
    if "aug" in text or "+" in suffix:
        return "aug"
    if "sus2" in text:
        return "sus2"
    if "sus4" in text or "sus" in text:
        return "sus4"
    if "maj7" in text or "△7" in suffix:
        return "maj7"
    if "min7" in text or "m7" in text:
        return "min7"
    if "7" in text:
        return "min7" if lowercase else "dom7"
    if "6" in text:
        return "6"
    return "minor" if lowercase else "major"


def _parse_roman(roman: str) -> tuple[int, int, str, bool]:
    match = _ROMAN_RE.match(roman.strip())
    if not match:
        raise ValueError(f"Invalid roman numeral: {roman!r}")
    accidental, letters, suffix = match.groups()
    degree_key = letters.upper()
    if degree_key not in _ROMAN_DEGREES:
        raise ValueError(f"Invalid roman numeral: {roman!r}")
    shift = 1 if accidental == "#" else -1 if accidental == "b" else 0
    return _ROMAN_DEGREES[degree_key], shift, suffix, letters.islower()


def roman_to_chord(
    roman: str,
    key: str = "C",
    scale: str = "major",
    octave: int = 4,
    seventh: bool = False,
) -> list[int]:
    """Build the MIDI notes for a roman numeral in a key.

    Examples: ``I``, ``V7``, ``vi``, ``bVII``, ``iv``, ``Imaj7``.
    """
    degree, shift, suffix, lowercase = _parse_roman(roman)
    intervals = scale_intervals(scale)
    key_midi = parse_note_name(f"{key}{int(octave)}")
    root = key_midi + intervals[degree] + shift

    explicit = bool(suffix) or bool(shift)
    if explicit:
        quality = _quality_from_suffix(suffix, lowercase)
        notes = chord_notes(root, quality)
        if seventh and len(notes) == 3:
            notes.append(root + (11 if quality == "major" else 10))
        return notes
    return _diatonic_chord(key_midi, intervals, degree, seventh=seventh)


def parse_progression(progression: str | Sequence[str]) -> list[str]:
    """Split ``"I-V-vi-IV"`` (or a list) into roman-numeral symbols."""
    if isinstance(progression, str):
        tokens = re.split(r"[-|,\s]+", progression.strip())
    else:
        tokens = [str(item) for item in progression]
    symbols = [token for token in tokens if token]
    if not symbols:
        raise ValueError("The progression is empty")
    return symbols


def _beats_list(beats: float | Sequence[float], count: int) -> list[float]:
    if isinstance(beats, (int, float)):
        return [float(beats)] * count
    values = [float(value) for value in beats]
    if len(values) != count:
        raise ValueError("beats_per_chord must be a number or one value per chord")
    return values


def build_chord_progression(
    progression: str | Sequence[str],
    key: str = "C",
    scale: str = "major",
    octave: int = 4,
    beats_per_chord: float | Sequence[float] = 4.0,
    velocity: float = 0.8,
    start_time: float = 0.0,
    seventh: bool = False,
) -> list[dict]:
    """Return note dicts for a chord progression."""
    symbols = parse_progression(progression)
    beats = _beats_list(beats_per_chord, len(symbols))
    notes: list[dict] = []
    cursor = float(start_time)
    for symbol, length in zip(symbols, beats, strict=True):
        for midi in roman_to_chord(symbol, key, scale, octave, seventh=seventh):
            notes.append(
                {
                    "midi": _clip(midi),
                    "time": cursor,
                    "duration": length,
                    "velocity": velocity,
                }
            )
        cursor += length
    return notes


def build_bass_line(
    progression: str | Sequence[str],
    key: str = "C",
    scale: str = "major",
    octave: int = 2,
    beats_per_chord: float | Sequence[float] = 4.0,
    velocity: float = 0.75,
    start_time: float = 0.0,
) -> list[dict]:
    """Return root notes one or more octaves below a chord progression."""
    symbols = parse_progression(progression)
    beats = _beats_list(beats_per_chord, len(symbols))
    intervals = scale_intervals(scale)
    key_midi = parse_note_name(f"{key}{int(octave)}")
    notes: list[dict] = []
    cursor = float(start_time)
    for symbol, length in zip(symbols, beats, strict=True):
        degree, shift, _, _ = _parse_roman(symbol)
        root = key_midi + intervals[degree] + shift
        notes.append(
            {
                "midi": _clip(root),
                "time": cursor,
                "duration": length,
                "velocity": velocity,
            }
        )
        cursor += length
    return notes


def _rhythm_steps(rhythm: Sequence[float], total: float) -> list[float]:
    steps: list[float] = []
    elapsed = 0.0
    index = 0
    while elapsed < total - 1e-9:
        step = float(rhythm[index % len(rhythm)])
        if step <= 0:
            raise ValueError("Rhythm values must be greater than zero")
        remaining = total - elapsed
        step = min(step, remaining)
        steps.append(step)
        elapsed += step
        index += 1
    return steps


def build_melody(
    key: str = "C",
    scale: str = "major",
    bars: int = 4,
    beats_per_bar: float = 4.0,
    rhythm: Sequence[float] | None = None,
    octave: int = 4,
    seed: int | None = None,
    velocity: float = 0.8,
    start_time: float = 0.0,
    rest_probability: float = 0.0,
) -> list[dict]:
    """Generate a deterministic melody when ``seed`` is provided."""
    if bars <= 0:
        raise ValueError("bars must be greater than zero")
    if beats_per_bar <= 0:
        raise ValueError("beats_per_bar must be greater than zero")
    if not 0.0 <= rest_probability <= 1.0:
        raise ValueError("rest_probability must be between 0 and 1")

    rng = random.Random(seed)
    notes_in_scale = scale_notes(parse_note_name(f"{key}{int(octave)}"), scale, count=15)
    steps = _rhythm_steps(rhythm or [1.0, 1.0, 1.0, 1.0], bars * beats_per_bar)

    degree = min(4, len(notes_in_scale) - 1)
    cursor = float(start_time)
    notes: list[dict] = []
    for step in steps:
        degree = max(0, min(len(notes_in_scale) - 1, degree + rng.choice([-2, -1, 0, 1, 2])))
        if rng.random() >= rest_probability:
            notes.append(
                {
                    "midi": _clip(notes_in_scale[degree]),
                    "time": cursor,
                    "duration": step,
                    "velocity": velocity,
                }
            )
        cursor += step
    return notes


def harmonize(
    melody: Sequence[dict],
    key: str = "C",
    scale: str = "major",
    interval: str = "third",
    velocity: float = 0.7,
    below: bool = False,
) -> list[dict]:
    """Add a diatonic harmony line to melody note dicts."""
    windows = {"third": (3, 5), "sixth": (7, 10), "octave": (12, 12)}
    name = interval.strip().lower()
    if name not in windows:
        raise ValueError(f"Unknown interval: {interval!r}. Available: {', '.join(sorted(windows))}")
    low, high = windows[name]
    pitch_classes = {note % 12 for note in scale_notes(parse_note_name(f"{key}4"), scale, count=7)}

    harmony: list[dict] = []
    for note in melody:
        midi = int(note["midi"])
        offset = high
        for candidate in range(low, high + 1):
            if (midi + candidate) % 12 in pitch_classes:
                offset = candidate
                break
        harmony_midi = midi - offset if below else midi + offset
        harmony.append(
            {
                "midi": _clip(harmony_midi),
                "time": float(note.get("time", 0.0)),
                "duration": float(note.get("duration", 1.0)),
                "velocity": velocity,
            }
        )
    return harmony


def flatten_layers(layers: Sequence[dict]) -> list[dict]:
    """Merge layered note lists, applying per-layer time and velocity offsets."""
    notes: list[dict] = []
    for layer in layers:
        if not isinstance(layer, dict):
            raise ValueError("Each layer must be an object with a notes list")
        offset = float(layer.get("offset", 0.0))
        velocity_scale = float(layer.get("velocity_scale", 1.0))
        for note in layer.get("notes", []):
            notes.append(
                {
                    "midi": _clip(int(note["midi"])),
                    "time": float(note.get("time", 0.0)) + offset,
                    "duration": float(note.get("duration", 1.0)),
                    "velocity": max(
                        0.0, min(1.0, float(note.get("velocity", 0.8)) * velocity_scale)
                    ),
                }
            )
    return notes


def repeat_progression(progression: str | Sequence[str], count: int) -> list[str]:
    """Repeat a progression until it contains ``count`` chords."""
    symbols = parse_progression(progression)
    if count <= 0:
        return []
    return [symbols[index % len(symbols)] for index in range(count)]
