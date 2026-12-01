"""Small OS-specific helpers for keeping the overlay on top and click-through."""

from __future__ import annotations

import sys

IS_WINDOWS = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"

if IS_WINDOWS:  # pragma: no cover - exercised on Windows only
    import ctypes
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.GetWindowLongW.restype = ctypes.c_long
    _user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
    _user32.SetWindowLongW.restype = ctypes.c_long
    _user32.SetWindowPos.argtypes = [
        wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, ctypes.c_int, wintypes.UINT,
    ]
    _user32.SetWindowPos.restype = wintypes.BOOL
    _user32.GetForegroundWindow.argtypes = []
    _user32.GetForegroundWindow.restype = wintypes.HWND
    _user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    _user32.GetWindowTextLengthW.restype = ctypes.c_int
    _user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _user32.GetWindowTextW.restype = ctypes.c_int

    GWL_EXSTYLE = -20
    WS_EX_TRANSPARENT = 0x00000020
    WS_EX_TOOLWINDOW = 0x00000080
    WS_EX_LAYERED = 0x00080000
    WS_EX_NOACTIVATE = 0x08000000
    HWND_TOPMOST = wintypes.HWND(-1)
    SWP_NOSIZE = 0x0001
    SWP_NOMOVE = 0x0002
    SWP_NOACTIVATE = 0x0010
    SWP_NOOWNERZORDER = 0x0200


def prepare_overlay_window(widget) -> None:
    """Extra flags Qt does not set itself (Windows only).

    Qt already makes the window layered + transparent-for-input; we add
    "no-activate" and "tool window" so it never steals focus from a game or
    shows up in Alt+Tab.
    """
    if not IS_WINDOWS:
        return
    try:  # pragma: no cover - Windows only
        hwnd = wintypes.HWND(int(widget.winId()))
        ex = _user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        ex |= WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW
        if ex & WS_EX_LAYERED:
            ex |= WS_EX_TRANSPARENT  # click-through needs the layered style
        _user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex)
    except Exception:  # noqa: BLE001 - never let a cosmetic tweak crash the app
        pass


def keep_on_top(widget) -> None:
    """Re-assert top-most z-order without activating the window."""
    if IS_WINDOWS:
        try:  # pragma: no cover - Windows only
            hwnd = wintypes.HWND(int(widget.winId()))
            _user32.SetWindowPos(
                hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_NOOWNERZORDER,
            )
        except Exception:  # noqa: BLE001
            pass
    elif not IS_MAC:
        widget.raise_()


def foreground_window_title() -> str | None:
    """Title of the window that has focus, or ``None`` if it cannot be known
    on this platform (callers then do not filter by window)."""
    if not IS_WINDOWS:
        return None
    try:  # pragma: no cover - Windows only
        hwnd = _user32.GetForegroundWindow()
        if not hwnd:
            return ""
        length = _user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(length + 1)
        _user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value
    except Exception:  # noqa: BLE001
        return None
