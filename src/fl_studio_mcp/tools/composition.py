"""Composition tools: piano-roll notes, chords, melodies and harmonies.

These tools use FL Studio's Piano roll scripting API (ComposeWithLLM), because
the MIDI controller API cannot create persistent notes. The MCP client's agent
is the composer: it can either send raw notes with
``fl_piano_roll_add_notes`` / ``fl_compose_score``, or use the built-in
music-theory generators.

Timing is expressed in quarter notes (beats). In 4/4 a bar is 4 beats.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from fl_studio_mcp.utils import piano_roll, theory

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP

PIANO_ROLL_WINDOW = 3


def _focus_piano_roll() -> None:
    """Best-effort focus of FL Studio's piano roll before the trigger."""
    try:
        from fl_studio_mcp.utils.connection import get_connection

        connection = get_connection()
        connection.call("ui.show_window", window=PIANO_ROLL_WINDOW)
        connection.call("ui.focus_window", window=PIANO_ROLL_WINDOW)
    except Exception:
        # The keystroke still works if the piano roll is already focused.
        pass


def _submit(
    requests: Sequence[dict],
    auto_trigger: bool,
    timeout: float,
    focus_piano_roll: bool,
) -> dict:
    request_ids = piano_roll.queue_requests(requests)
    primed = piano_roll.script_primed()
    result: dict = {
        "queued": True,
        "request_ids": request_ids,
        "triggered": False,
        "script_primed": primed,
        "manual_trigger": piano_roll.TRIGGER_KEYSTROKE,
    }
    if not auto_trigger:
        result["next"] = (
            "Open the piano roll and press Cmd+Opt+Y, or run Tools > Scripting > ComposeWithLLM."
        )
        return result

    if focus_piano_roll:
        _focus_piano_roll()

    triggered, error = piano_roll.trigger_script()
    result["triggered"] = triggered
    if not triggered:
        result["trigger_error"] = error
        if primed is False:
            result["next"] = (
                "FL Studio was restarted after the script last ran, so it forgot the "
                "last script. Run Tools > Scripting > ComposeWithLLM once in the piano "
                "roll: the queued notes stay in the queue and are written the next "
                "time the script runs."
            )
        else:
            result["next"] = (
                "Click inside the piano roll and press Cmd+Opt+Y, or run "
                "Tools > Scripting > ComposeWithLLM."
            )
        return result

    response = piano_roll.wait_for_response(request_ids, timeout=timeout)
    if response is None:
        result["timed_out"] = True
        result["next"] = (
            "FL Studio did not answer. The shortcut only reaches the piano roll "
            "window: click inside it and press Cmd+Opt+Y, or run "
            "Tools > Scripting > ComposeWithLLM. Requests stay queued, so you can "
            "also call fl_piano_roll_focus and then fl_piano_roll_trigger."
        )
        return result

    result["response"] = response
    return result


def _notes_request(notes: Sequence[dict], mode: str) -> list[dict]:
    requests: list[dict] = []
    if mode == "replace":
        requests.append({"action": "clear"})
    requests.append({"action": "add_notes", "notes": list(notes)})
    return requests


def register_composition_tools(mcp: FastMCP) -> None:
    @mcp.tool()
    def fl_piano_roll_status() -> dict:
        """Check the ComposeWithLLM script, queue and exported piano-roll state."""
        return piano_roll.get_status()

    @mcp.tool()
    def fl_piano_roll_install() -> dict:
        """Install/update ComposeWithLLM.pyscript in FL Studio's Piano roll scripts."""
        try:
            return piano_roll.install_script()
        except Exception as exc:  # noqa: BLE001
            return {"error": str(exc)}

    @mcp.tool()
    def fl_piano_roll_state() -> dict:
        """Read the last exported piano-roll notes (midi, time, duration, velocity)."""
        state = piano_roll.read_state()
        if state is None:
            return {
                "error": "No piano-roll state yet. Run the ComposeWithLLM script once "
                "from the piano roll's Tools > Scripting menu."
            }
        return state

    @mcp.tool()
    def fl_piano_roll_add_notes(
        notes: list[dict],
        mode: str = "add",
        auto_trigger: bool = True,
        timeout: float = piano_roll.DEFAULT_RESPONSE_TIMEOUT,
        focus_piano_roll: bool = True,
    ) -> dict:
        """Write notes to the active piano roll.

        Each note: {"midi": 60, "time": 0.0, "duration": 1.0, "velocity": 0.8}.
        ``mode``: "add" keeps existing notes, "replace" clears them first.
        Times and durations are in quarter notes (beats).
        """
        try:
            normalized = piano_roll.normalize_notes(notes)
        except ValueError as exc:
            return {"error": str(exc)}
        if mode not in ("add", "replace"):
            return {"error": "mode must be 'add' or 'replace'"}
        return _submit(_notes_request(normalized, mode), auto_trigger, timeout, focus_piano_roll)

    @mcp.tool()
    def fl_piano_roll_add_chord(
        midi_notes: list[int],
        time: float = 0.0,
        duration: float = 1.0,
        velocity: float = 0.8,
        mode: str = "add",
        auto_trigger: bool = True,
        timeout: float = piano_roll.DEFAULT_RESPONSE_TIMEOUT,
    ) -> dict:
        """Write a chord (simultaneous notes) at a beat position.

        Example: ``midi_notes=[60, 64, 67]`` for C major at beat 0.
        """
        notes = [
            {
                "midi": int(midi),
                "time": float(time),
                "duration": float(duration),
                "velocity": float(velocity),
            }
            for midi in midi_notes
        ]
        try:
            normalized = piano_roll.normalize_notes(notes)
        except ValueError as exc:
            return {"error": str(exc)}
        if mode not in ("add", "replace"):
            return {"error": "mode must be 'add' or 'replace'"}
        return _submit(_notes_request(normalized, mode), auto_trigger, timeout, True)

    @mcp.tool()
    def fl_piano_roll_delete_notes(
        notes: list[dict],
        auto_trigger: bool = True,
        timeout: float = piano_roll.DEFAULT_RESPONSE_TIMEOUT,
    ) -> dict:
        """Delete notes by midi number and time: [{"midi": 60, "time": 0.0}]."""
        payload = []
        for index, note in enumerate(notes):
            try:
                payload.append({"midi": int(note["midi"]), "time": float(note["time"])})
            except (KeyError, TypeError, ValueError):
                return {"error": f"note {index} needs integer 'midi' and numeric 'time'"}
        if not payload:
            return {"error": "notes cannot be empty"}
        return _submit([{"action": "delete_notes", "notes": payload}], auto_trigger, timeout, True)

    @mcp.tool()
    def fl_piano_roll_clear(
        auto_trigger: bool = True,
        timeout: float = piano_roll.DEFAULT_RESPONSE_TIMEOUT,
    ) -> dict:
        """Clear every note in the active piano roll."""
        return _submit([{"action": "clear"}], auto_trigger, timeout, True)

    @mcp.tool()
    def fl_piano_roll_focus() -> dict:
        """Bring FL Studio's piano roll to the front (needed for the trigger).

        The "run last script" shortcut only reaches the piano roll window, so
        call this when the trigger does not answer, or just click inside the
        piano roll before pressing Cmd+Opt+Y.
        """
        try:
            from fl_studio_mcp.utils.connection import get_connection

            connection = get_connection()
            return {
                "shown": connection.call("ui.show_window", window=PIANO_ROLL_WINDOW),
                "focused": connection.call("ui.focus_window", window=PIANO_ROLL_WINDOW),
                "next": f"Now press {piano_roll.TRIGGER_KEYSTROKE} in the piano roll.",
            }
        except Exception as exc:  # noqa: BLE001
            return {"error": str(exc)}

    @mcp.tool()
    def fl_piano_roll_trigger() -> dict:
        """Trigger ComposeWithLLM manually after queueing notes with auto_trigger=False."""
        _focus_piano_roll()
        request_ids = piano_roll.pending_ids()
        triggered, error = piano_roll.trigger_script()
        if not triggered:
            return {
                "triggered": False,
                "error": error,
                "manual_trigger": piano_roll.TRIGGER_KEYSTROKE,
                "manual_steps": [
                    "Open the Piano roll (or click on it to focus it).",
                    "Press Cmd+Opt+Y, or use Tools > Scripting > ComposeWithLLM.",
                    "Then call fl_piano_roll_state to read the result.",
                ],
            }
        response = piano_roll.wait_for_response(
            request_ids, timeout=piano_roll.DEFAULT_RESPONSE_TIMEOUT
        )
        return {
            "triggered": True,
            "pending_requests": len(request_ids),
            "script_ran": response is not None,
            "response": response,
        }

    @mcp.tool()
    def fl_compose_chords(
        progression: list[str] | str,
        key: str = "C",
        scale: str = "major",
        octave: int = 4,
        beats_per_chord: float = 4.0,
        seventh: bool = False,
        velocity: float = 0.8,
        start_time: float = 0.0,
        mode: str = "add",
        auto_trigger: bool = True,
    ) -> dict:
        """Generate and write a chord progression.

        ``progression`` accepts roman numerals: ``"I-V-vi-IV"`` or
        ``["i", "VI", "III", "VII"]``. ``scale`` can be major, minor, dorian,
        mixolydian, harmonic_minor, etc.
        """
        if mode not in ("add", "replace"):
            return {"error": "mode must be 'add' or 'replace'"}
        try:
            notes = theory.build_chord_progression(
                progression,
                key=key,
                scale=scale,
                octave=octave,
                beats_per_chord=beats_per_chord,
                velocity=velocity,
                start_time=start_time,
                seventh=seventh,
            )
        except ValueError as exc:
            return {"error": str(exc)}
        result = _submit(
            _notes_request(piano_roll.normalize_notes(notes), mode),
            auto_trigger,
            piano_roll.DEFAULT_RESPONSE_TIMEOUT,
            True,
        )
        result["notes"] = notes
        return result

    @mcp.tool()
    def fl_compose_melody(
        key: str = "C",
        scale: str = "major",
        bars: int = 4,
        beats_per_bar: float = 4.0,
        rhythm: list[float] | None = None,
        octave: int = 4,
        seed: int | None = None,
        velocity: float = 0.8,
        start_time: float = 0.0,
        rest_probability: float = 0.0,
        mode: str = "add",
        auto_trigger: bool = True,
    ) -> dict:
        """Generate and write a melody.

        ``rhythm`` is a list of durations in beats (default ``[1, 1, 1, 1]``).
        Pass an integer ``seed`` for a reproducible melody.
        """
        if mode not in ("add", "replace"):
            return {"error": "mode must be 'add' or 'replace'"}
        try:
            notes = theory.build_melody(
                key=key,
                scale=scale,
                bars=bars,
                beats_per_bar=beats_per_bar,
                rhythm=rhythm,
                octave=octave,
                seed=seed,
                velocity=velocity,
                start_time=start_time,
                rest_probability=rest_probability,
            )
        except ValueError as exc:
            return {"error": str(exc)}
        result = _submit(
            _notes_request(piano_roll.normalize_notes(notes), mode),
            auto_trigger,
            piano_roll.DEFAULT_RESPONSE_TIMEOUT,
            True,
        )
        result["notes"] = notes
        return result

    @mcp.tool()
    def fl_compose_harmony(
        melody: list[dict],
        key: str = "C",
        scale: str = "major",
        interval: str = "third",
        velocity: float = 0.7,
        below: bool = False,
        include_melody: bool = False,
        mode: str = "add",
        auto_trigger: bool = True,
    ) -> dict:
        """Harmonize a melody with diatonic thirds, sixths or octaves.

        Pass the melody as note dicts (same shape as ``fl_piano_roll_add_notes``).
        Set ``include_melody=True`` to write both melody and harmony.
        """
        if mode not in ("add", "replace"):
            return {"error": "mode must be 'add' or 'replace'"}
        try:
            normalized = piano_roll.normalize_notes(melody)
            harmony = theory.harmonize(
                normalized,
                key=key,
                scale=scale,
                interval=interval,
                velocity=velocity,
                below=below,
            )
        except ValueError as exc:
            return {"error": str(exc)}
        notes = (normalized + harmony) if include_melody else harmony
        result = _submit(
            _notes_request(piano_roll.normalize_notes(notes), mode),
            auto_trigger,
            piano_roll.DEFAULT_RESPONSE_TIMEOUT,
            True,
        )
        result["notes"] = notes
        return result

    @mcp.tool()
    def fl_compose_score(
        layers: list[dict],
        mode: str = "add",
        auto_trigger: bool = True,
    ) -> dict:
        """Write a full LLM-authored score.

        ``layers`` is a list of ``{"notes": [...], "offset": 0.0}`` objects, so
        the agent can combine chords, melody, harmony and bass freely. Notes use
        quarter-note timing.
        """
        if mode not in ("add", "replace"):
            return {"error": "mode must be 'add' or 'replace'"}
        try:
            notes = piano_roll.normalize_notes(theory.flatten_layers(layers))
        except (KeyError, TypeError, ValueError) as exc:
            return {"error": str(exc)}
        result = _submit(
            _notes_request(notes, mode),
            auto_trigger,
            piano_roll.DEFAULT_RESPONSE_TIMEOUT,
            True,
        )
        result["note_count"] = len(notes)
        return result

    @mcp.tool()
    def fl_compose_idea(
        progression: list[str] | str = "I-V-vi-IV",
        key: str = "C",
        scale: str = "major",
        bars: int = 8,
        beats_per_bar: float = 4.0,
        octave: int = 4,
        seed: int | None = None,
        rhythm: list[float] | None = None,
        include: list[str] | None = None,
        mode: str = "add",
        auto_trigger: bool = True,
    ) -> dict:
        """Build a complete idea (chords, bass, melody and harmony) and write it.

        This is the one-shot composition helper: it repeats the progression to
        fill ``bars``, writes block chords, a root bass line, a seeded melody
        and a diatonic harmony. Pick any subset with
        ``include=["chords", "bass", "melody"]``.
        """
        if mode not in ("add", "replace"):
            return {"error": "mode must be 'add' or 'replace'"}
        selected = include or ["chords", "bass", "melody", "harmony"]
        unknown = set(selected) - {"chords", "bass", "melody", "harmony"}
        if unknown:
            return {"error": f"Unknown layers: {sorted(unknown)}"}

        chord_count = max(1, int(bars))
        symbols = theory.repeat_progression(progression, chord_count)

        try:
            layers: list[dict] = []
            if "chords" in selected:
                layers.append(
                    {
                        "notes": theory.build_chord_progression(
                            symbols,
                            key=key,
                            scale=scale,
                            octave=octave,
                            beats_per_chord=float(beats_per_bar),
                        )
                    }
                )
            if "bass" in selected:
                layers.append(
                    {
                        "notes": theory.build_bass_line(
                            symbols,
                            key=key,
                            scale=scale,
                            octave=max(0, octave - 2),
                            beats_per_chord=float(beats_per_bar),
                        )
                    }
                )
            melody = []
            if "melody" in selected or "harmony" in selected:
                melody = theory.build_melody(
                    key=key,
                    scale=scale,
                    bars=int(bars),
                    beats_per_bar=float(beats_per_bar),
                    rhythm=rhythm,
                    octave=octave,
                    seed=seed,
                )
            if "melody" in selected:
                layers.append({"notes": melody})
            if "harmony" in selected:
                layers.append(
                    {"notes": theory.harmonize(melody, key=key, scale=scale, interval="third")}
                )

            notes = piano_roll.normalize_notes(theory.flatten_layers(layers))
        except ValueError as exc:
            return {"error": str(exc)}

        result = _submit(
            _notes_request(notes, mode),
            auto_trigger,
            piano_roll.DEFAULT_RESPONSE_TIMEOUT,
            True,
        )
        result["note_count"] = len(notes)
        result["layers"] = selected
        result["progressions"] = symbols
        return result
