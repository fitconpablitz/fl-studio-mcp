# Notes

Field notes for `fl-studio-mcp`, measured on **FL Studio 2026.2 (build 5708)**
Producer Edition, macOS (Apple Silicon), December 2026. The Spanish version is
[NOTES_ES.md](NOTES_ES.md).

These are the things that cost time to find out: they explain the design
decisions, what was ruled out and why.

## 1. Two lanes, one rule: never take the user's focus

| Lane | Transport | Creates |
| --- | --- | --- |
| MIDI controller | IAC MIDI port, note 127, JSON command/response files | mixer, channels, patterns, playlist, transport, plugin parameters |
| Piano roll script | JSON queue + keyboard shortcut | notes, chords, melodies, harmonies |

Both lanes talk to the FL Studio **process**, never to its window:

- The controller script runs inside FL as soon as the MIDI note arrives — the
  frontmost app is irrelevant.
- The piano roll script is started with a synthetic **Cmd+Opt+Y** posted with
  `CGEventPostToPid`, which hands the event to FL's own event queue. It works with
  FL behind other windows and on another macOS Space.
- `fl_project_save` posts **Cmd+S** the same way. It used to drive System Events
  with `set frontmost of fl to true`, which raised FL's window in the middle of
  whatever the user was doing; that path is gone.
- `fl_focus_fl_studio` is the only tool that raises FL, and only when called.

`fl_piano_roll_status` exposes `fl_foreground`, so it is possible to check that
the window stayed in the background while an automation ran.

If FL ignores a shortcut (a dialog is open, the project is loading, the piano roll
is still attaching), the server posts it again up to three times. It never falls
back to activating FL: activating would defeat the point. Requests stay queued
when all attempts fail, so the next tool call flushes them.

## 2. The one manual step: priming the piano roll script

FL Studio remembers the "last piano roll script" **in memory only**. Right after
starting FL, *Run last script again* (Cmd+Opt+Y) is greyed out, and pressing the
shortcut does nothing. It starts working after you run a script once from
**Piano roll → Tools → Scripting** in that session.

`fl_piano_roll_status` reports this as `script_primed`: it compares the
modification time of `piano_roll_state.json` with the FL process uptime. When it
is `false`, the MCP refuses to post the shortcut and tells you to run the script
once, instead of failing silently.

### What was verified as *not* possible

Sooner or later someone asks why that click cannot be automated. These were
tested on the real installation:

- **No API can start a piano roll script.** FL 2026 does ship an internal module
  named `ilmcp` inside `FLEngine_x64.dylib` with `storePRScript` and
  `runPRScript` (next to `addChannel`, `addEffect`, `search_flc_sounds` — the tool
  surface of FL's own assistant). But `import ilmcp` raises `ModuleNotFoundError`
  from a MIDI controller script: the module only exists inside the Python session
  that FL's built-in MCP/assistant uses. A controller script, refreshed and
  reloaded to make sure, still cannot see it.
- **The piano roll menu is not in the accessibility tree.** The app's `AXMenuBar`
  of `OsxFL` exposes only `File, Edit, Add, Patterns, View, Options, Tools, Help`.
  The piano roll's own triangle menu (where *Scripting → ComposeWithLLM* lives) is
  drawn by FL, so there is nothing to `AXPress`. Driving it by coordinates would
  mean blind clicks inside the user's project.
- **The "last script" is not persisted.** No plist key, nothing under
  `Settings/`, nothing in `.flp` files: a restart always clears it. That is why
  priming is per session and not per project.
- **FL caches the script source.** Replacing `ComposeWithLLM.pyscript` on disk
  does not change what Cmd+Opt+Y runs: the cached copy keeps executing until the
  script is picked from the menu again (observed: a modified script stopped being
  processed until the original bytes were restored).
- **Other MCP projects do not solve it either.** `karl-andres/fl-studio-mcp`
  automates the *trigger* (activate + keystroke); its KindaMAD fork documents that
  the menu run is still needed once per FL session, and offers MIDI input plus
  `general.dumpScoreLog` as an alternative note path (real time, worse timing
  control).

So the floor is one menu click per FL session. Everything after that is automatic.

## 3. Notes on the piano roll lane

- Notes are written into the **currently open piano roll** (active pattern and
  channel), the same place the menu script would edit.
- Timing is in quarter notes; in 4/4 one bar = 4 beats. A 128-bar progression is
  512 beats.
- Large writes are safe: a 128-bar test (4×32 bars of triads) queued 5 requests
  and FL processed all 384 notes in a single script run once the shortcut landed.
- The exported state (`piano_roll_state.json`) is the source of truth for reading
  back notes: it includes note names, ticks, duration and velocity.

## 4. Troubleshooting cheat sheet

| Symptom | Meaning | What to do |
| --- | --- | --- |
| `script_primed: false` | FL was restarted; nothing to repeat yet | run **Tools → Scripting → ComposeWithLLM** once |
| `triggered: true` + `timed_out: true` | FL did not answer 3 posts (busy, dialog, loading) | retry later; the queue is intact |
| `accessibility_granted: false` | macOS blocks synthetic keystrokes | grant Accessibility to the app in `accessibility_app` and reopen it |
| `bridge: no response` | controller not assigned to the IAC input | Options → MIDI settings → select the port → controller type |
| `fl_foreground: true` while working elsewhere | FL became frontmost (only `fl_focus_fl_studio`, `open_project` or the user do that) | nothing else to fix |

## 5. Version history (short)

- 0.5.0 — Cmd+Opt+Y posted with `CGEventPostToPid`; no activation, no Space switch.
- 0.5.1 — `fl_project_save` also stops raising FL; status reports `fl_foreground`;
  the shortcut is retried three times instead of falling back to activation.
