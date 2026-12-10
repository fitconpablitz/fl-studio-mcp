"""Send keystrokes straight to another macOS process, without focus stealing.

``CGEventPostToPid`` hands the event to the target process's own event queue, so
it is handled even when another application is frontmost or FL Studio lives on a
different Space. Activating FL with ``open -a``/AppleScript would bring its
window to the front and interrupt whatever the user is doing, which is exactly
what the MCP must avoid: automations run while the user keeps working elsewhere.

The application that hosts the MCP server (OpenCode, Terminal, Claude...) still
needs macOS Accessibility permission. Without it the events are dropped
silently, so callers should check :func:`accessibility_trusted` first.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import platform
import subprocess
import time
from typing import Any

# Virtual keycodes (Carbon kVK_*) used by the MCP.
KEY_S = 1  # kVK_ANSI_S
KEY_Y = 16  # kVK_ANSI_Y

# CGEventFlags: Cmd and Opt.
MOD_COMMAND = 1 << 20
MOD_ALTERNATE = 1 << 19

_quartz: tuple[Any, Any] | None = None


def _quartz_libraries() -> tuple[Any, Any] | None:
    """Load CoreGraphics/CoreFoundation once, through ctypes (no dependencies)."""
    global _quartz
    if _quartz is None:
        if platform.system() != "Darwin":
            return None
        try:
            cg = ctypes.cdll.LoadLibrary(
                ctypes.util.find_library("CoreGraphics")
                or "/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics"
            )
            cf = ctypes.cdll.LoadLibrary(
                ctypes.util.find_library("CoreFoundation")
                or "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
            )
        except (OSError, TypeError):
            return None
        cg.CGEventCreateKeyboardEvent.restype = ctypes.c_void_p
        cg.CGEventCreateKeyboardEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_bool]
        cg.CGEventSetFlags.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
        cg.CGEventPostToPid.argtypes = [ctypes.c_int, ctypes.c_void_p]
        cf.CFRelease.argtypes = [ctypes.c_void_p]
        _quartz = (cg, cf)
    return _quartz


def post_key(pid: int, keycode: int, flags: int = 0) -> bool:
    """Post a key press+release (with ``flags``) to ``pid`` itself."""
    libraries = _quartz_libraries()
    if libraries is None:
        return False
    cg, cf = libraries
    for is_down in (True, False):
        event = cg.CGEventCreateKeyboardEvent(None, keycode, is_down)
        if not event:
            return False
        cg.CGEventSetFlags(event, flags)
        cg.CGEventPostToPid(pid, event)
        cf.CFRelease(event)
        time.sleep(0.02)
    return True


def fl_pid() -> int | None:
    """PID of the running FL Studio (``OsxFL``) process, or ``None``."""
    try:
        found = subprocess.run(
            ["pgrep", "-f", "MacOS/OsxFL"],
            capture_output=True,
            text=True,
            timeout=3.0,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    pids = found.stdout.split()
    if not pids:
        return None
    try:
        return int(pids[0])
    except ValueError:
        return None


def frontmost_pid() -> int | None:
    """PID of the frontmost application, or ``None`` when it cannot be read."""
    if platform.system() != "Darwin":
        return None
    try:
        front = subprocess.run(
            ["lsappinfo", "front"], capture_output=True, text=True, timeout=3.0, check=False
        ).stdout.strip()
        if not front:
            return None
        info = subprocess.run(
            ["lsappinfo", "info", "-only", "pid", front],
            capture_output=True,
            text=True,
            timeout=3.0,
            check=False,
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    for line in info.splitlines():
        if "pid" in line:
            digits = line.split("pid", 1)[1]
            token = ""
            for char in digits:
                if char.isdigit():
                    token += char
                elif token:
                    break
            if token:
                return int(token)
    return None


def fl_foreground() -> bool | None:
    """Whether FL Studio is the frontmost application (``None`` if unknown)."""
    pid = fl_pid()
    front = frontmost_pid()
    if pid is None or front is None:
        return None
    return pid == front


def accessibility_trusted() -> bool | None:
    """Whether this process may post synthetic events (macOS Accessibility)."""
    if platform.system() != "Darwin":
        return None
    try:
        services = ctypes.cdll.LoadLibrary(ctypes.util.find_library("ApplicationServices") or "")
        services.AXIsProcessTrusted.restype = ctypes.c_bool
        return bool(services.AXIsProcessTrusted())
    except (OSError, TypeError, AttributeError):
        return None
