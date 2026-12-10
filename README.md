# FL Studio MCP

MCP server that lets an AI client (OpenCode, Claude, etc.) control **FL Studio 2026 on macOS** live, arrange playlists with bar-based time markers, and **compose into the piano roll** (chords, melodies, harmonies) through FL's piano-roll scripting API.

> **Install with an AI assistant:** drop [`INSTALACION_ES.md`](INSTALACION_ES.md) into OpenCode or Claude and ask it to follow the file. It contains a complete, step-by-step Spanish procedure written for the agent to execute.

It uses the same architecture as [karl-andres/fl-studio-mcp](https://github.com/karl-andres/fl-studio-mcp): a MIDI-triggered FL Studio controller script plus JSON command/response files. No FL-side network server, no custom FL build and no `.flp` file patching.

```
MCP client (OpenCode)
        │  stdio (MCP)
        ▼
fl-studio-mcp server
        │  writes mcp_command.json
        │  sends MIDI note 127 on IAC Driver
        ▼
FL Studio 2026
  └─ FL Studio MCP Controller (Python)
        │  executes FL Studio Python API
        │  writes mcp_response.json
        ▼
server reads response → tool result
```

Composition uses a second, parallel lane, because the controller API cannot create
persistent piano-roll notes:

```
fl-studio-mcp server
        │  writes mcp_request.json
        │  sends Cmd+Opt+Y ("run last piano roll script")
        ▼
FL Studio 2026
  └─ ComposeWithLLM.pyscript (flpianoroll)
        │  add / delete / clear notes in the active piano roll
        │  writes mcp_response.json + piano_roll_state.json
        ▼
server reads response and state → tool result
```

## Why this architecture

- The FL Studio Python scripting API is only reachable **inside** FL Studio. The controller script is that entry point.
- MIDI is the trigger: it is low-latency, works on macOS with the built-in IAC Driver and needs no extra plugin.
- JSON files carry the actual command payload, so any API call (including complex arguments) can be expressed.
- Nothing is written or printed in `OnInit`. This is deliberate: writing from `OnInit`/`OnDequeue` on macOS can raise `SystemError: <class '_io.FileIO'> returned NULL without setting an exception` and abort the script. All I/O happens inside `OnMidiMsg`, where the proven reference implementation also does it.
- The piano-roll shortcut is posted with `CGEventPostToPid`, so it reaches FL Studio even when FL is in the background or on another macOS Space. Activating FL first (the old approach) only worked when it was the current Space and stole the user's focus.

## Requirements

- macOS (Apple Silicon or Intel)
- FL Studio 2026 (works with FL 20.7+ controller scripting API)
- Python 3.10+
- IAC Driver enabled in **Audio MIDI Setup → Window → Show MIDI Studio → IAC Driver → Device is online**

## Installation

```bash
git clone https://github.com/fitconpablitz/fl-studio-mcp.git ~/Documents/fl-studio-mcp
cd ~/Documents/fl-studio-mcp

python3 -m venv .venv
.venv/bin/pip install -e .

# Copies device_FLStudioMCP.py into:
# ~/Documents/Image-Line/FL Studio/Settings/Hardware/FLStudioMCP/
# and ComposeWithLLM.pyscript into:
# ~/Documents/Image-Line/FL Studio/Settings/Piano roll scripts/
./scripts/install_controller.sh
```

Then in FL Studio:

1. **Options → MIDI settings**
2. Select the **IAC Driver** input port.
3. Enable the port and set its controller type to **FL Studio MCP Controller**.
4. If the controller is not listed, click **Refresh device list**.

For composition (piano-roll notes, chords, melodies and harmonies):

1. Open a channel's **Piano roll**.
2. Run **Tools → Scripting → ComposeWithLLM** once **per FL Studio session**.
   FL Studio only remembers the last piano-roll script while it is running: after
   restarting FL, "Run last script again" has nothing to repeat until you pick a
   script again. `fl_piano_roll_status` reports this as `script_primed`.
3. The MCP triggers it with **Cmd+Opt+Y**; grant **Accessibility** permission to
   the app running the MCP server (OpenCode, Terminal, Claude...) for automatic
   triggering. Without it, press Cmd+Opt+Y or use the menu manually.

Verify from the MCP client with `fl_health`. A healthy result looks like:

```json
{
  "midi_port_open": true,
  "port_name": "Driver IAC Bus 1",
  "controller_installed": true,
  "fl_running": true,
  "bridge": "ok",
  "fl_version": "2026...",
  "ticks_per_bar": 384,
  "ticks_per_beat": 96
}
```

## OpenCode configuration

Add the server under `mcp.servers` in your global config (`~/.config/opencode/opencode.json`) or a project config:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "fl-studio": {
        "type": "local",
        "command": ["/Users/YOU/Documents/fl-studio-mcp/.venv/bin/fl-studio-mcp"],
        "cwd": "/Users/YOU/Documents/fl-studio-mcp",
        "protocol": "legacy",
        "environment": {
          "FL_STUDIO_MCP_MIDI_PORT": "Driver IAC Bus 1"
        }
      }
    }
  }
}
```

`protocol: "legacy"` skips OpenCode's newer-protocol probe because this server uses the classic MCP handshake (`mcp<2`). OpenCode reloads config automatically; use `/reload` if needed. For Claude Desktop, use `mcpServers` in `~/Library/Application Support/Claude/claude_desktop_config.json` (see the Spanish guide for the exact snippet).

Optional environment variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `FL_STUDIO_MCP_MIDI_PORT` | first port containing `IAC` | MIDI output port name, e.g. `Driver IAC Bus 1` |

## Project layout

```
src/fl_studio_mcp/
├── server.py                 # FastMCP app, resources, tool registration
├── tools/
│   ├── project.py            # connect, health, install, save/open/focus
│   ├── transport.py          # play/stop/record/position/loop/speed/markers
│   ├── mixer.py              # mixer tracks, levels, routing
│   ├── channels.py           # channel rack, notes, step sequencer
│   ├── composition.py        # piano-roll notes, chords, melodies, harmony
│   ├── patterns.py           # patterns and pattern groups
│   ├── playlist.py           # playlist tracks, live clips, grouping plan
│   ├── arrangement.py        # time markers and song sections
│   ├── plugins.py            # plugin parameters and presets
│   ├── general.py            # undo, windows, snap, hint bar
│   ├── midi.py               # raw MIDI note/CC output
│   └── api.py                # generic FL API list/call escape hatch
├── utils/
│   ├── midi_connection.py    # JSON files + MIDI trigger + response matching
│   ├── connection.py         # high level wrapper used by tools
│   ├── piano_roll.py         # ComposeWithLLM queue, trigger and state
│   ├── theory.py             # chords, scales, melodies, harmony (pure Python)
│   ├── install.py            # installs the controller and piano-roll scripts
│   ├── macos_keys.py         # keystrokes posted to FL's process (no focus theft)
│   └── host.py               # macOS open/save/focus helpers
├── controller/
│   └── device_FLStudioMCP.py # script that runs inside FL Studio
└── piano_roll/
    └── ComposeWithLLM.pyscript # piano-roll script that writes notes
```

## Tools

### Project and health

| Tool | Description |
| --- | --- |
| `fl_connect` | Open or reopen the MIDI bridge |
| `fl_connection_status` | Ports, controller install state and errors |
| `fl_health` | Full diagnostic including a live `ping` to FL Studio |
| `fl_install_controller` | Install/update the controller script |
| `fl_project_save` | Cmd+S via AppleScript (needs Accessibility permission) |
| `fl_project_open` | Open an `.flp` with FL Studio |
| `fl_focus_fl_studio` | Bring FL Studio to the front |

### Transport

`fl_transport_play`, `fl_transport_stop`, `fl_transport_record`, `fl_transport_status`, `fl_transport_set_position` (ticks), `fl_transport_set_bar`, `fl_transport_length`, `fl_transport_set_loop_mode`, `fl_transport_set_speed`, `fl_transport_global`, `fl_transport_jump_marker`, `fl_transport_marker_name`.

### Mixer

`fl_mixer_track_count`, `fl_mixer_get_track`, `fl_mixer_list_tracks`, `fl_mixer_set_volume`, `fl_mixer_set_pan`, `fl_mixer_set_stereo_separation`, `fl_mixer_mute`, `fl_mixer_solo`, `fl_mixer_arm`, `fl_mixer_set_name`, `fl_mixer_set_color`, `fl_mixer_route`.

### Channels

`fl_channels_count`, `fl_channel_get`, `fl_channels_list`, `fl_channel_select`, `fl_channel_trigger_note`, `fl_channel_set_volume`, `fl_channel_set_pan`, `fl_channel_set_pitch`, `fl_channel_mute`, `fl_channel_solo`, `fl_channel_set_name`, `fl_channel_set_color`, `fl_channel_route_to_mixer`, `fl_channel_get_step_sequence`, `fl_channel_set_step_sequence`, `fl_channel_set_step`.

### Composition (ComposeWithLLM)

FL Studio's controller API cannot create persistent notes, so these tools use the Piano roll scripting API through `ComposeWithLLM.pyscript`. Timing is in **quarter notes (beats)**; in 4/4, one bar is 4 beats.

| Tool | Description |
| --- | --- |
| `fl_piano_roll_status` | Script install state, queue, exported state and trigger key |
| `fl_piano_roll_install` | Install/update `ComposeWithLLM.pyscript` |
| `fl_piano_roll_state` | Read the last exported piano-roll notes |
| `fl_piano_roll_add_notes` | Write arbitrary notes (`add` or `replace`) |
| `fl_piano_roll_add_chord` | Write simultaneous notes at one beat |
| `fl_piano_roll_delete_notes` | Delete notes by MIDI number and time |
| `fl_piano_roll_clear` | Clear the active piano roll |
| `fl_piano_roll_focus` | Show/focus the piano roll (only for the manual shortcut) |
| `fl_piano_roll_trigger` | Re-run the script after queueing with `auto_trigger=False` |
| `fl_compose_chords` | Roman-numeral chord progression |
| `fl_compose_melody` | Seeded melody generator |
| `fl_compose_harmony` | Diatonic thirds, sixths or octaves |
| `fl_compose_score` | Full LLM-authored score with layers |
| `fl_compose_idea` | One-shot chords + bass + melody + harmony |

One-shot idea in A minor (4 bars):

```json
{
  "progression": "i-VI-III-VII",
  "key": "A",
  "scale": "minor",
  "bars": 4,
  "seed": 7
}
```

The agent can also compose the notes itself and send them:

```json
{
  "layers": [
    {
      "notes": [
        {"midi": 60, "time": 0, "duration": 2, "velocity": 0.85},
        {"midi": 64, "time": 0, "duration": 2, "velocity": 0.8},
        {"midi": 67, "time": 0, "duration": 2, "velocity": 0.8}
      ]
    },
    {
      "offset": 0,
      "notes": [
        {"midi": 72, "time": 0, "duration": 0.5, "velocity": 0.9}
      ]
    }
  ]
}
```

Notes go into the **currently open piano roll** (active pattern). Open the piano roll for the target channel before calling these tools. `auto_trigger=False` queues the request; run it later with Cmd+Opt+Y or `fl_piano_roll_trigger`.

### Patterns

`fl_patterns_list`, `fl_pattern_select`, `fl_pattern_set_name`, `fl_pattern_set_color`, `fl_pattern_clone`, `fl_pattern_groups`.

### Playlist

`fl_playlist_track_count`, `fl_playlist_list_tracks`, `fl_playlist_get_track`, `fl_playlist_set_name`, `fl_playlist_set_color`, `fl_playlist_mute`, `fl_playlist_solo`, `fl_playlist_select`, `fl_playlist_deselect_all`, `fl_playlist_live_trigger`, `fl_playlist_live_zone`, `fl_playlist_group_tracks`.

### Arrangement markers

`fl_arrangement_add_marker`, `fl_arrangement_add_markers`, `fl_create_arrangement_structure`, `fl_arrangement_list_markers`, `fl_arrangement_time`.

Example, exactly the requested structure (Intro 4 bars, Chorus 4, Bridge 4, Chorus 4, Outro 4), starting at bar 0:

```json
{
  "sections": [
    {"name": "Intro", "bars": 4},
    {"name": "Chorus", "bars": 4},
    {"name": "Bridge", "bars": 4},
    {"name": "Chorus", "bars": 4},
    {"name": "Outro", "bars": 4}
  ],
  "start_bar": 0
}
```

Calling `fl_create_arrangement_structure` without arguments uses that default. Each marker is placed at the cumulative sum of the previous section lengths, so markers land at bars `0, 4, 8, 12, 16`.

Ticks are computed from `general.getRecPPB()` (ticks per bar), which respects the project time signature numerator. With the default 4/4 and 96 PPQ, one bar is 384 ticks.

### Plugins and general

`fl_plugin_is_valid`, `fl_plugin_info`, `fl_plugin_list_params`, `fl_plugin_get_param`, `fl_plugin_set_param`, `fl_plugin_next_preset`, `fl_plugin_prev_preset`, `fl_plugin_preset_count`, `fl_undo`, `fl_undo_up`, `fl_undo_down`, `fl_safe_to_edit`, `fl_show_window`, `fl_hide_window`, `fl_focus_window`, `fl_set_snap_mode`, `fl_show_hint`, `fl_version`.

### Raw MIDI

`fl_midi_list_ports`, `fl_midi_note`, `fl_midi_cc`, `fl_midi_program_change`, `fl_midi_all_notes_off`. These bypass the controller and are useful for live tests or FL MIDI remote-control mappings.

### Full API coverage

| Tool | Description |
| --- | --- |
| `fl_api_modules` | Modules reachable through the bridge |
| `fl_api_list` | List every callable in a module |
| `fl_api_call` | Call any whitelisted API function |

```json
{
  "module": "transport",
  "function": "markerJumpJog",
  "args": [1]
}
```

This is the escape hatch: if a function exists in FL Studio's Python API but has no dedicated tool, `fl_api_list` finds it and `fl_api_call` runs it.

### Resources

| Resource | Content |
| --- | --- |
| `fl://status` | MIDI bridge status and port name |
| `fl://project` | Playback state, position and loop mode |
| `fl://composition` | Available scales, chord qualities, note shape and timing |

## Playlist track grouping

FL Studio's Python API can **read** group behavior (`playlist.soloTrack(..., inGroup=True)`) but exposes **no setter** for group membership. No documented or stub function inserts, reorders or groups playlist tracks, so grouping cannot be done purely through the API.

`fl_playlist_group_tracks(track_indices)` therefore:

1. Validates the tracks exist and finds the parent track (the one above the top track).
2. Detects the blocking case: if the top track is track 1 there is no track above it.
3. Writes a grouping plan (`mcp_groups.json` in the controller folder).
4. Returns the exact manual steps.

The manual step in FL Studio is: select the tracks, then **right-click the child track header → Group with above track** (or drag the divider between track headers upward). If the top track is track 1, first move an empty track from the bottom above track 1, then group under it.

## Background operation

Every automation targets FL Studio's process, never its window:

- MIDI commands reach the controller script through the IAC port, whatever app is frontmost.
- The piano roll trigger is a synthetic **Cmd+Opt+Y** posted with `CGEventPostToPid`.
- `fl_project_save` posts **Cmd+S** the same way.

FL Studio can be behind other windows or on another macOS Space, so you can keep
working while the agent writes notes, changes the mixer or saves the project.
`fl_piano_roll_status` reports `fl_foreground`, so you can confirm the window
stayed in the background. If FL drops a shortcut (a dialog is open, the project is
loading), the server posts it again instead of activating FL: three attempts,
then the requests stay queued and a later call flushes them.

The only tool that raises FL's window is `fl_focus_fl_studio`, and only when you
call it. The once-per-session menu run is the single manual step in the whole
setup; [NOTES.md](NOTES.md) explains why it cannot be automated.

## Limitations

- Cannot load new plugins or create patterns programmatically (FL API limitation).
- Plugins can only be controlled/parameterized, not instantiated.
- Piano-roll writing goes into the currently open piano roll/pattern; the
  `ComposeWithLLM.pyscript` must be run once from FL's menu per FL session.
  After that, auto-triggering posts Cmd+Opt+Y **straight to FL's process** with
  CoreGraphics (`CGEventPostToPid`), so it works while you keep using another app,
  with FL on another desktop and its window in the background: no automation
  ever brings FL to the front. It needs Accessibility permission; without it,
  press Cmd+Opt+Y manually.
- `fl_project_save` also posts Cmd+S to FL's process, so saving does not steal
  your focus either. `fl_focus_fl_studio` is the only tool that raises FL's
  window, and it only runs when you ask for it.
- Playlist grouping and track reordering have no API setter (see above).
- The API has no marker delete function. Calling an arrangement tool twice will add duplicate markers; undo with `fl_undo` or remove them manually.
- The bridge needs FL Studio running and the controller assigned to the IAC input. A timeout is reported as a structured error with the checklist.

## Troubleshooting

**`fl_health` says `bridge: no response`**

- Is FL Studio running?
- Is the IAC Driver online in Audio MIDI Setup?
- In **Options → MIDI settings**, is the IAC input enabled and set to **FL Studio MCP Controller**?
- Run `fl_install_controller` again and refresh the device list.
- Check FL Studio's script log for import errors.

**`SystemError: <class '_io.FileIO'> returned NULL without setting an exception`**

This was the failure mode of the earlier prototype, caused by file I/O during `OnInit`. The current controller does no I/O in `OnInit`; all reads/writes happen inside `OnMidiMsg`. If you still see it, make sure the installed script is the one from `src/fl_studio_mcp/controller/device_FLStudioMCP.py` (re-run `fl_install_controller`).

**Timeout but FL is running**

The response file is written atomically (`tmp` + `os.replace`), and responses carry the command id, so a stale response cannot be read. Some FL Studio embedded-Python builds fail `os.replace`; the server then reads the completed `mcp_response.json.tmp` as a fallback, so this does not block operation. A persistent timeout almost always means the controller script is not assigned to the input port that receives note 127.

**Verified on**

FL Studio 2026.2 (Producer Edition v26.2, build 5708) on macOS: MIDI port `Driver IAC Bus 1`, `ping` round-trip, marker creation at bars 0/4/8/12/16 with 384 ticks per bar, playlist/mixer/channel reads, raw MIDI note output.

**Position display**

`fl_transport_set_bar` uses a zero-based bar (bar 0 = song start). `fl_transport_status` returns `position_ticks` (authoritative) and `position_bars`/`position_steps` from FL's 1-based B:S:T display. An empty project has a short song length, so seeking far ahead clamps to the last tick until clips extend the song.

**Wrong MIDI port**

Set `FL_STUDIO_MCP_MIDI_PORT` to the exact port name shown by `fl_midi_list_ports`.

**Piano-roll notes do not appear**

- Run `fl_piano_roll_status`; if `script_installed` is false, call `fl_piano_roll_install`.
- Open the channel's **Piano roll** and run **Tools → Scripting → ComposeWithLLM** once.
- If `trigger_error` mentions Accessibility or keystrokes, grant permission to
  OpenCode/Terminal in **System Settings → Privacy & Security → Accessibility**.
- Or call the tools with `auto_trigger=False`, then press **Cmd+Opt+Y** in the
  piano roll (or use the menu) and read `fl_piano_roll_state`.

**The app is not listed in Accessibility (error 1002)**

macOS only lists an app in **Privacy & Security → Accessibility** after it asks for
the permission. When the automation runs headless the request is denied silently, so
the app never shows up. Add it by hand:

1. Call `fl_piano_roll_status` and copy `accessibility_app` (the app that hosts the
   MCP server, for example `/Applications/OpenCode.app`). It is detected from the
   process tree, so it is correct even if the app is renamed or rebranded.
2. Open **System Settings → Privacy & Security → Accessibility**.
3. Click **+** (authenticate), press **Cmd+Shift+G**, paste the path, then **Add**.
4. Make sure the switch is **on** and **quit and reopen the app**: macOS applies the
   permission when the process starts.

Without that permission nothing breaks: the tools queue the requests and you run them
with **Cmd+Opt+Y** in the piano roll (`auto_trigger=False`), or with
`fl_piano_roll_trigger`.

**`triggered: true` but `timed_out: true`**

The shortcut was posted to FL Studio's process three times but the script did not
answer. Usually the queue is fine and FL is just busy (heavy project, a dialog, a
plugin scan). Nothing was written, so just retry: the requests stay queued and the
next trigger flushes them. Check `fl_piano_roll_status`:

- `script_primed: false` → run **Tools → Scripting → ComposeWithLLM** once (see
  the next section).
- `script_installed: false` → call `fl_piano_roll_install`.
- Otherwise open the piano roll and press **Cmd+Opt+Y**, or run the script from
  the menu. The requests stay queued until the script runs, so nothing is lost.

**Cmd+Opt+Y does nothing after restarting FL Studio**

FL Studio keeps the "last script" only in memory. After a restart the shortcut is a
no-op until a script is run from **Tools → Scripting** once. `fl_piano_roll_status`
shows `script_primed: false` in that case, and `fl_piano_roll_trigger` (and every
`fl_compose_*` tool) refuses to press the shortcut and tells you to prime it. The
change is one menu click per FL session; queued requests survive it.

**Can that first run be automated?**

No, not reliably. FL Studio 2026 does ship an internal `ilmcp` module with
`storePRScript`/`runPRScript`, but it only exists inside FL's own MCP tool session:
`import ilmcp` raises `ModuleNotFoundError` from a controller script. And the piano
roll's *Tools → Scripting* menu is drawn by FL itself, so it never shows up in the
macOS accessibility tree (the app's menu bar only exposes File/Edit/Add/…/Help).
That leaves one menu click per FL session as the honest floor; after it, the
shortcut takes over and no clicks are needed.

## Credits

- Composition bridge (`ComposeWithLLM.pyscript`) based on
  [karl-andres/fl-studio-mcp](https://github.com/karl-andres/fl-studio-mcp),
  which builds on [calvinw/fl-studio-mcp](https://github.com/calvinw/fl-studio-mcp).

- Architecture based on [karl-andres/fl-studio-mcp](https://github.com/karl-andres/fl-studio-mcp): MIDI trigger + JSON command/response files, controller script installed under `Settings/Hardware`.
- Piano-roll trigger ideas from [BurnyCoder/fl-studio-mcp](https://github.com/BurnyCoder/fl-studio-mcp).
- FL Studio Python API reference: [IL-Group/FL-Studio-API-Stubs](https://il-group.github.io/FL-Studio-API-Stubs/).

## License

MIT — see [LICENSE](LICENSE).
