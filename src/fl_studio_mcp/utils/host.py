"""macOS host helpers that complement the FL Studio scripting API.

The FL Python API cannot open or save projects, so these helpers use the
operating system. They are optional: every tool that needs them degrades to a
clear error message when the host does not allow the operation.
"""

from __future__ import annotations

import os
import platform
import subprocess
from pathlib import Path

FL_APP_CANDIDATES = ("FL Studio 2026", "FL Studio")


def _run(command: list[str], timeout: float = 10.0) -> subprocess.CompletedProcess:
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def is_macos() -> bool:
    return platform.system() == "Darwin"


ACCESSIBILITY_STEPS = (
    "Open System Settings > Privacy & Security > Accessibility, click '+' "
    "(authenticate), press Cmd+Shift+G, paste the app path and add it, then "
    "quit and reopen the app so macOS picks up the permission."
)


def accessibility_hint(extra: str | None = None) -> str:
    """Return a concrete instruction for granting the Accessibility permission."""
    app = responsible_app_path()
    where = app or "the app running the MCP server"
    text = f"Grant Accessibility permission to {where}. {ACCESSIBILITY_STEPS}"
    return f"{text} {extra}".strip() if extra else text


def fl_app_name() -> str | None:
    if not is_macos():
        return None
    for name in FL_APP_CANDIDATES:
        if Path("/Applications", f"{name}.app").exists():
            return name
    return None


def _app_bundle_for_id(bundle_id: str) -> str | None:
    """Resolve a bundle identifier to its ``.app`` path using ``lsappinfo``."""
    result = _run(["lsappinfo", "list"])
    if result.returncode != 0:
        return None
    lines = result.stdout.splitlines()
    for index, line in enumerate(lines):
        if f'bundleID="{bundle_id}"' not in line:
            continue
        for follow in lines[index + 1 : index + 4]:
            text = follow.strip()
            if text.startswith("bundle path="):
                return text.split("=", 1)[1].strip().strip('"')
    return None


def _bundle_ids_in_path(command: str) -> list[str]:
    """Guess bundle identifiers from a helper executable path."""
    guesses = []
    for part in command.split("/"):
        if part.count(".") >= 1 and " " not in part and part not in guesses:
            guesses.append(part)
    return guesses


def responsible_app_path(max_depth: int = 8) -> str | None:
    """Return the ``.app`` bundle that owns this process, if any.

    macOS grants Accessibility (synthetic keystrokes) per application, and the
    app that needs the permission is the one hosting the MCP server, not the
    Python interpreter. The bundle is found by walking up the parent chain and,
    when the host runs the server from a helper process (OpenCode, VS Code,
    etc.), by resolving the bundle identifier embedded in that helper's path.
    """
    if not is_macos():
        return None

    pid = os.getpid()
    skip = {"Python.app", "Python Launcher.app"}
    ancestors: list[str] = []
    for _ in range(max_depth):
        result = _run(["ps", "-o", "ppid=,command=", "-p", str(pid)])
        line = result.stdout.strip()
        if result.returncode != 0 or not line:
            break
        parent, _, command = line.partition(" ")
        ancestors.append(command.strip())
        parts = command.strip().split()
        if parts:
            executable = parts[0]
            marker = ".app/Contents/MacOS/"
            if marker in executable:
                bundle = executable.split(marker)[0] + ".app"
                # The interpreter is a bundle too; the permission belongs to
                # the app that launched it.
                if Path(bundle).name not in skip:
                    return bundle
        try:
            pid = int(parent)
        except ValueError:
            break
        if pid <= 1:
            break

    for command in ancestors:
        for bundle_id in _bundle_ids_in_path(command):
            bundle = _app_bundle_for_id(bundle_id)
            if bundle:
                return bundle
    return None


def fl_is_running() -> bool:
    result = _run(["pgrep", "-fl", "FL Studio"])
    return result.returncode == 0 and bool(result.stdout.strip())


def open_project(path: str) -> dict:
    """Open an FL Studio project on macOS using the system ``open`` command."""
    if not is_macos():
        return {"error": "Opening projects is only implemented for macOS."}

    project = Path(path).expanduser().resolve()
    if not project.exists():
        return {"error": f"Project not found: {project}"}
    if project.suffix.lower() != ".flp":
        return {"error": f"Expected an .flp project file: {project}"}

    app = fl_app_name()
    command = ["open", "-a", app, str(project)] if app else ["open", str(project)]
    result = _run(command)
    if result.returncode != 0:
        return {"error": result.stderr.strip() or "open failed"}
    return {"opened": str(project), "app": app}


def save_project() -> dict:
    """Send Cmd+S to FL Studio using AppleScript UI scripting."""
    if not is_macos():
        return {"error": "Saving via keystroke is only implemented for macOS."}
    if not fl_is_running():
        return {"error": "FL Studio is not running."}

    script = (
        'tell application "System Events"\n'
        '  set fl to first process whose name starts with "FL Studio"\n'
        "  set frontmost of fl to true\n"
        '  keystroke "s" using command down\n'
        "end tell"
    )
    result = _run(["osascript", "-e", script])
    if result.returncode != 0:
        message = result.stderr.strip() or "AppleScript failed"
        lowered = message.lower()
        if "assistive" in lowered or "keystroke" in lowered or "(1002)" in lowered:
            message = f"{message}\n{accessibility_hint()}"
        return {"error": message}
    return {"saved": True, "method": "cmd+s"}


def focus_fl() -> dict:
    if not is_macos():
        return {"error": "Focusing FL Studio is only implemented for macOS."}
    app = fl_app_name()
    if not app:
        return {"error": "FL Studio.app not found in /Applications."}
    result = _run(["osascript", "-e", f'tell application "{app}" to activate'])
    if result.returncode != 0:
        return {"error": result.stderr.strip() or "activate failed"}
    return {"focused": True, "app": app}
