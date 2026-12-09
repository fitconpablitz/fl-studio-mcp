"""macOS host helpers that complement the FL Studio scripting API.

The FL Python API cannot open or save projects, so these helpers use the
operating system. They are optional: every tool that needs them degrades to a
clear error message when the host does not allow the operation.
"""

from __future__ import annotations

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


def fl_app_name() -> str | None:
    if not is_macos():
        return None
    for name in FL_APP_CANDIDATES:
        if Path("/Applications", f"{name}.app").exists():
            return name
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
        return {
            "error": result.stderr.strip()
            or "AppleScript failed (grant Accessibility permission to the terminal)."
        }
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
