"""Scroll After Aim - scrolls the mouse wheel when you let go of a held right-click.

Made for games where holding right-click (aiming) zooms the camera into first
person and you scroll the wheel to get back to third person: this does that
scroll for you every time you release right-click.

Run it (``python scroll_after_aim.py`` or ``ScrollAfterAim.exe``) and leave
the window open. Close the window or press Ctrl+C to stop.

Settings live in ``scroll_after_aim.ini`` next to the program. It is created
with the defaults the first time you run it; edit it in Notepad and restart.
"""

from __future__ import annotations

import argparse
import configparser
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

APP = "Scroll After Aim"
NOTCH_GAP_S = 0.015  # pause between notches so the game counts each one

INI_TEMPLATE = """\
; Scroll After Aim settings. Edit, save, then restart the program.
[settings]
; How many wheel notches to scroll after you let go of right-click (1-30).
notches = 6
; down or up
direction = down
; Right-clicks shorter than this many milliseconds are ignored.
min_hold_ms = 150
; Wait this many milliseconds after letting go before scrolling.
; Raise it (e.g. 80) if the game sometimes misses the scroll.
delay_ms = 30
; Only scroll while the active window's title contains this text
; (so right-clicking in your browser does nothing). Empty = any window.
window_title = Roblox
; Key combination that pauses / resumes scrolling. Empty = none.
toggle_hotkey = <ctrl>+<alt>+z
"""


@dataclass
class Config:
    notches: int = 6
    direction: str = "down"
    min_hold_ms: int = 150
    delay_ms: int = 30
    window_title: str = "Roblox"
    toggle_hotkey: str = "<ctrl>+<alt>+z"


def default_config_path() -> Path:
    here = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
    return here / "scroll_after_aim.ini"


def load_config(path: Path) -> tuple[Config, str]:
    """Read ``path`` (creating it with defaults if missing). Returns the
    config and a note for the user."""
    note = f"Settings: {path}"
    if not path.exists():
        try:
            path.write_text(INI_TEMPLATE, encoding="utf-8")
            note = f"Created settings file: {path}"
        except OSError:
            return Config(), f"Using default settings (could not create {path})"
    parser = configparser.ConfigParser()
    try:
        parser.read(path, encoding="utf-8")
    except (configparser.Error, OSError) as exc:
        return Config(), f"Using default settings ({path} could not be read: {exc})"
    sec = parser["settings"] if parser.has_section("settings") else {}
    cfg = Config()

    def get_int(key: str, lo: int, hi: int) -> None:
        try:
            setattr(cfg, key, min(max(int(str(sec.get(key, getattr(cfg, key))).strip()), lo), hi))
        except ValueError:
            pass

    get_int("notches", 1, 30)
    get_int("min_hold_ms", 0, 10000)
    get_int("delay_ms", 0, 5000)
    direction = str(sec.get("direction", cfg.direction)).strip().lower()
    cfg.direction = direction if direction in ("down", "up") else "down"
    cfg.window_title = str(sec.get("window_title", cfg.window_title)).strip()
    cfg.toggle_hotkey = str(sec.get("toggle_hotkey", cfg.toggle_hotkey)).strip()
    return cfg, note


# --------------------------------------------------------------------------
# Active window title (Windows only; elsewhere every window counts)
# --------------------------------------------------------------------------

if sys.platform == "win32":  # pragma: no cover - Windows only
    import ctypes
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _user32.GetForegroundWindow.restype = wintypes.HWND
    _user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    _user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]

    def foreground_window_title() -> str | None:
        hwnd = _user32.GetForegroundWindow()
        if not hwnd:
            return ""
        n = _user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(n + 1)
        _user32.GetWindowTextW(hwnd, buf, n + 1)
        return buf.value

    def already_running() -> bool:
        """Use a named mutex so two copies never scroll twice."""
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.restype = wintypes.HANDLE
        already_running.handle = kernel32.CreateMutexW(None, False, "Local\\ScrollAfterAim")
        return ctypes.get_last_error() == 183  # ERROR_ALREADY_EXISTS
else:
    def foreground_window_title() -> str | None:
        return None  # unknown: do not filter

    def already_running() -> bool:
        return False


# --------------------------------------------------------------------------
# The actual logic (kept free of pynput so it can be tested)
# --------------------------------------------------------------------------


class ScrollAfterAim:
    def __init__(self, cfg: Config, scroll: Callable[[int], None],
                 window_title: Callable[[], str | None] = foreground_window_title,
                 log: Callable[[str], None] = print,
                 sleep: Callable[[float], None] = time.sleep):
        self.cfg = cfg
        self.enabled = True
        self._scroll = scroll
        self._window_title = window_title
        self._log = log
        self._sleep = sleep
        self._pressed_at: float | None = None
        self._generation = 0  # bumped on every press; cancels a scroll in progress
        self._lock = threading.Lock()

    def toggle(self) -> None:
        self.enabled = not self.enabled
        self._log("Scrolling RESUMED" if self.enabled else "Scrolling PAUSED")

    def window_ok(self) -> bool:
        wanted = self.cfg.window_title.lower()
        if not wanted:
            return True
        title = self._window_title()
        return title is None or wanted in title.lower()

    def on_right_button(self, pressed: bool, now: float | None = None) -> threading.Thread | None:
        """Feed right-button events. Returns the scrolling thread if one started."""
        now = time.monotonic() if now is None else now
        with self._lock:
            if pressed:
                self._pressed_at = now
                self._generation += 1
                return None
            started, self._pressed_at = self._pressed_at, None
            generation = self._generation
        if started is None or not self.enabled:
            return None
        held_ms = (now - started) * 1000.0
        if held_ms < self.cfg.min_hold_ms:
            return None
        if not self.window_ok():
            return None
        # Never block the mouse hook: do the waiting and scrolling elsewhere.
        t = threading.Thread(target=self._run, args=(generation, held_ms), daemon=True)
        t.start()
        return t

    def _run(self, generation: int, held_ms: float) -> None:
        cfg = self.cfg
        step = 1 if cfg.direction == "up" else -1
        if cfg.delay_ms:
            self._sleep(cfg.delay_ms / 1000.0)
        sent = 0
        for i in range(cfg.notches):
            if i:
                self._sleep(NOTCH_GAP_S)
            if generation != self._generation:  # right-click pressed again: stop
                break
            self._scroll(step)
            sent += 1
        if sent:
            self._log(f"Held {held_ms / 1000:.2f}s -> scrolled {cfg.direction} {sent}x")


# --------------------------------------------------------------------------
# Program
# --------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--config", type=Path, default=None, help="settings file to use")
    args = ap.parse_args(argv)

    print(APP)
    print("=" * len(APP))
    if already_running():
        print("It is already running in another window. Close this one.")
        return 1

    try:
        from pynput import keyboard, mouse
    except Exception as exc:  # noqa: BLE001 - pynput raises several error types
        print(f"Cannot listen to the mouse here: {exc}")
        return 1

    cfg, note = load_config(args.config or default_config_path())
    print(note)

    controller = mouse.Controller()
    app = ScrollAfterAim(cfg, scroll=lambda dy: controller.scroll(0, dy))

    def on_click(x, y, button, pressed):
        if button == mouse.Button.right:
            app.on_right_button(pressed)

    listener = mouse.Listener(on_click=on_click)
    listener.daemon = True
    listener.start()

    hotkeys = None
    if cfg.toggle_hotkey:
        try:
            hotkeys = keyboard.GlobalHotKeys({cfg.toggle_hotkey: app.toggle})
            hotkeys.daemon = True
            hotkeys.start()
        except (ValueError, KeyError) as exc:
            print(f"Ignoring toggle_hotkey {cfg.toggle_hotkey!r}: {exc}")
            hotkeys = None

    where = f"windows whose title contains '{cfg.window_title}'" if cfg.window_title else "any window"
    if cfg.window_title and foreground_window_title() is None:
        where = "any window (window filtering only works on Windows)"
    print()
    print(f"Running. Hold right-click for at least {cfg.min_hold_ms} ms and let go ->")
    print(f"  scrolls {cfg.direction} {cfg.notches} notch(es) after {cfg.delay_ms} ms,")
    print(f"  only in {where}.")
    if hotkeys is not None:
        print(f"  {cfg.toggle_hotkey} pauses / resumes.")
    print("Close this window (or press Ctrl+C) to stop.")
    print()

    try:
        while listener.is_alive():
            listener.join(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        listener.stop()
        if hotkeys is not None:
            hotkeys.stop()
    print("Stopped.")
    return 0


if __name__ == "__main__":
    try:
        code = main()
    except Exception as exc:  # noqa: BLE001 - keep the window open so the error can be read
        print(f"Error: {exc}")
        code = 1
    if code and getattr(sys, "frozen", False):
        input("Press Enter to close...")
    sys.exit(code)
