"""Scroll After Aim - helps aiming in third-person games.

1. Scrolls the mouse wheel when you let go of a held right-click. Made for
   games where holding right-click (aiming) zooms the camera into first person
   and you scroll the wheel to get back to third person.
2. Blocks Shift while you hold right-click, for games where sprinting (Shift)
   stops you from aiming. If you are already holding Shift when you
   right-click, Shift is let go first; when you let go of right-click while
   still holding Shift, it is pressed again so you keep sprinting.
   (Windows only.)

Run it (``python scroll_after_aim.py`` or ``ScrollAfterAim.exe``) and leave
the window open. Close the window or press Ctrl+C to stop.

Settings live in ``scroll_after_aim.ini`` next to the program. It is created
with the defaults the first time you run it; edit it in Notepad and restart.
"""

from __future__ import annotations

import argparse
import configparser
import queue
import re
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
; Only work while the active window's title contains this text
; (so right-clicking in your browser does nothing). Empty = any window.
window_title = Roblox
; Key combination that pauses / resumes everything. Empty = none.
toggle_hotkey = <ctrl>+<alt>+z
; While right-click is held, Shift does nothing (so sprinting can't stop you
; aiming). If you're already holding Shift when you right-click, Shift is let
; go first. Windows only. yes or no
block_shift_while_aiming = yes
; When you let go of right-click while still holding Shift, press Shift again
; so you keep sprinting. yes or no
resume_shift_after_aim = yes
; Milliseconds between letting go of Shift and your right-click reaching the
; game. Raise it (e.g. 60) if aiming still sometimes fails while sprinting.
shift_release_lead_ms = 30
"""


@dataclass
class Config:
    notches: int = 6
    direction: str = "down"
    min_hold_ms: int = 150
    delay_ms: int = 30
    window_title: str = "Roblox"
    toggle_hotkey: str = "<ctrl>+<alt>+z"
    block_shift: bool = True
    resume_shift: bool = True
    shift_lead_ms: int = 30


def default_config_path() -> Path:
    here = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
    return here / "scroll_after_aim.ini"


def _template_blocks() -> dict[str, str]:
    """Each setting in INI_TEMPLATE with the comment lines above it."""
    blocks: dict[str, str] = {}
    comments: list[str] = []
    for line in INI_TEMPLATE.splitlines():
        m = re.match(r"^(\w+)\s*=", line)
        if line.startswith(";"):
            comments.append(line)
        elif m:
            blocks[m.group(1)] = "\n".join(comments + [line])
            comments = []
        else:
            comments = []
    return blocks


def add_missing_settings(path: Path) -> list[str]:
    """Append settings added in newer versions to an existing file, keeping
    the user's own values. Returns the names that were added."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    present = set(re.findall(r"^\s*(\w+)\s*=", text, flags=re.MULTILINE))
    missing = [k for k in _template_blocks() if k not in present]
    if not missing or "[settings]" not in text:
        return []
    addition = "\n".join(_template_blocks()[k] for k in missing)
    try:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(("" if text.endswith("\n") else "\n") + addition + "\n")
    except OSError:
        return []
    return missing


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
    else:
        added = add_missing_settings(path)
        if added:
            note += f"\nAdded new settings to it: {', '.join(added)}"
    parser = configparser.ConfigParser()
    try:
        parser.read(path, encoding="utf-8")
    except (configparser.Error, OSError) as exc:
        return Config(), f"Using default settings ({path} could not be read: {exc})"
    sec = parser["settings"] if parser.has_section("settings") else {}
    cfg = Config()

    def get_int(attr: str, key: str, lo: int, hi: int) -> None:
        try:
            setattr(cfg, attr, min(max(int(str(sec.get(key, getattr(cfg, attr))).strip()), lo), hi))
        except ValueError:
            pass

    def get_bool(attr: str, key: str) -> None:
        value = str(sec.get(key, "")).strip().lower()
        if value in ("yes", "true", "on", "1"):
            setattr(cfg, attr, True)
        elif value in ("no", "false", "off", "0"):
            setattr(cfg, attr, False)

    get_int("notches", "notches", 0, 30)
    get_int("min_hold_ms", "min_hold_ms", 0, 10000)
    get_int("delay_ms", "delay_ms", 0, 5000)
    get_int("shift_lead_ms", "shift_release_lead_ms", 0, 1000)
    get_bool("block_shift", "block_shift_while_aiming")
    get_bool("resume_shift", "resume_shift_after_aim")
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
        """Use a named mutex so two copies never act twice."""
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.restype = wintypes.HANDLE
        already_running.handle = kernel32.CreateMutexW(None, False, "Local\\ScrollAfterAim")
        return ctypes.get_last_error() == 183  # ERROR_ALREADY_EXISTS
else:
    def foreground_window_title() -> str | None:
        return None  # unknown: do not filter

    def already_running() -> bool:
        return False


def window_matches(wanted: str, title: str | None) -> bool:
    wanted = wanted.strip().lower()
    return not wanted or title is None or wanted in title.lower()


# --------------------------------------------------------------------------
# Scrolling (kept free of pynput so it can be tested)
# --------------------------------------------------------------------------


class ScrollAfterAim:
    def __init__(self, cfg: Config, scroll: Callable[[int], None] | None,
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
        self._log("RESUMED" if self.enabled else "PAUSED (scrolling and Shift blocking are off)")

    def window_ok(self) -> bool:
        return window_matches(self.cfg.window_title, self._window_title())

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
        if started is None or not self.enabled or self.cfg.notches <= 0:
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
# Shift blocking (decisions kept free of Windows so they can be tested)
# --------------------------------------------------------------------------


class ShiftGate:
    """Decides what happens to Shift and right-button events while aiming.

    Every ``on_*`` method returns ``(suppress, actions)``: whether the
    physical event must be swallowed, and a list of input actions to send
    afterwards, in order, by :class:`ActionRunner`. It is called from the
    input hook threads, so all state is guarded by a lock.
    """

    def __init__(self, cfg: Config, enabled: Callable[[], bool] = lambda: True,
                 window_ok: Callable[[], bool] = lambda: True):
        self.cfg = cfg
        self._enabled = enabled
        self._window_ok = window_ok
        self._lock = threading.Lock()
        self.shift_held: set[str] = set()  # "left" / "right", as physically held
        self.aiming = False  # right button held and Shift is being blocked
        self.pending_right = False  # a swallowed right press still to be re-sent

    def on_right(self, down: bool) -> tuple[bool, list[tuple]]:
        with self._lock:
            if down:
                if self.aiming or not (self.cfg.block_shift and self._enabled()
                                       and self._window_ok()):
                    return False, []
                self.aiming = True
                if not self.shift_held:
                    return False, []
                # Sprinting right now: let go of Shift first, then send the
                # right press so the game sees "not sprinting" when aiming starts.
                self.pending_right = True
                return True, [("release_shift", tuple(sorted(self.shift_held))),
                              ("wait_ms", self.cfg.shift_lead_ms),
                              ("press_right_if_pending",)]
            if not self.aiming:
                return False, []
            self.aiming = False
            # Released before the delayed press went out: the game never saw
            # the press, so it must not see this release either.
            suppress = self.pending_right
            self.pending_right = False
            actions: list[tuple] = []
            if self.cfg.resume_shift and self.shift_held:
                actions.append(("press_shift_if_held", tuple(sorted(self.shift_held))))
            return suppress, actions

    def on_shift(self, side: str, down: bool) -> bool:
        """Returns True if this Shift event must be swallowed."""
        with self._lock:
            if down:
                self.shift_held.add(side)
                return self.aiming  # includes the key's auto-repeat
            self.shift_held.discard(side)
            return False  # never swallow a release: a stuck Shift is worse

    def take_pending_right(self) -> bool:
        with self._lock:
            pending, self.pending_right = self.pending_right, False
            return pending

    def shift_still_held(self, side: str) -> bool:
        with self._lock:
            return side in self.shift_held and not self.aiming


class ActionRunner:
    """Sends the gate's actions from a worker thread (never inside a hook)."""

    def __init__(self, gate: ShiftGate, press_key: Callable[[str, bool], None],
                 press_right: Callable[[], None], sleep: Callable[[float], None] = time.sleep):
        self.gate = gate
        self._press_key = press_key  # (side, down)
        self._press_right = press_right
        self._sleep = sleep
        self._queue: queue.Queue = queue.Queue()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def submit(self, actions: list[tuple]) -> None:
        if actions:
            self._queue.put(list(actions))

    def wait_idle(self, timeout: float = 2.0) -> None:
        """For tests: block until everything submitted so far has run."""
        done = threading.Event()
        self._queue.put([("_signal", done)])
        done.wait(timeout)

    def _loop(self) -> None:
        while True:
            for action in self._queue.get():
                try:
                    self._do(action)
                except Exception:  # noqa: BLE001 - keep the worker alive
                    pass

    def _do(self, action: tuple) -> None:
        kind = action[0]
        if kind == "release_shift":
            for side in action[1]:
                self._press_key(side, False)
        elif kind == "wait_ms":
            if action[1] > 0:
                self._sleep(action[1] / 1000.0)
        elif kind == "press_right_if_pending":
            if self.gate.take_pending_right():
                self._press_right()
        elif kind == "press_shift_if_held":
            for side in action[1]:
                if self.gate.shift_still_held(side):
                    self._press_key(side, True)
        elif kind == "_signal":
            action[1].set()


# Windows message / flag values used by the low-level hooks.
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x0100, 0x0101, 0x0104, 0x0105
WM_RBUTTONDOWN, WM_RBUTTONUP = 0x0204, 0x0205
VK_SHIFT, VK_LSHIFT, VK_RSHIFT = 0x10, 0xA0, 0xA1
LLKHF_INJECTED, LLKHF_LOWER_IL_INJECTED = 0x10, 0x02
LLMHF_INJECTED, LLMHF_LOWER_IL_INJECTED = 0x01, 0x02


class Win32Filters:
    """pynput ``win32_event_filter`` callbacks that apply the gate's decisions.

    Our own injected input (and any other program's) is passed through
    untouched, so re-sent events never loop back into the gate.
    """

    def __init__(self, gate: ShiftGate, runner: ActionRunner):
        self.gate = gate
        self.runner = runner
        self.suppress_mouse: Callable[[], None] = lambda: None
        self.suppress_key: Callable[[], None] = lambda: None

    # An exception escaping a filter would make pynput stop listening, so the
    # decision is made inside try/except and only the suppress call (which
    # works by raising pynput's own exception) happens outside it.

    @staticmethod
    def is_physical_mouse(data) -> bool:
        return not getattr(data, "flags", 0) & (LLMHF_INJECTED | LLMHF_LOWER_IL_INJECTED)

    @staticmethod
    def is_physical_key(data) -> bool:
        return not getattr(data, "flags", 0) & (LLKHF_INJECTED | LLKHF_LOWER_IL_INJECTED)

    def mouse(self, msg: int, data) -> bool | None:
        suppress = False
        try:
            if msg in (WM_RBUTTONDOWN, WM_RBUTTONUP) and self.is_physical_mouse(data):
                suppress, actions = self.gate.on_right(msg == WM_RBUTTONDOWN)
                self.runner.submit(actions)
        except Exception:  # noqa: BLE001
            suppress = False
        if suppress:
            self.suppress_mouse()
        return None

    def key(self, msg: int, data) -> bool | None:
        suppress = False
        try:
            vk = getattr(data, "vkCode", 0)
            if vk in (VK_SHIFT, VK_LSHIFT, VK_RSHIFT) and self.is_physical_key(data):
                side = "right" if vk == VK_RSHIFT else "left"
                if msg in (WM_KEYDOWN, WM_SYSKEYDOWN):
                    suppress = self.gate.on_shift(side, True)
                elif msg in (WM_KEYUP, WM_SYSKEYUP):
                    suppress = self.gate.on_shift(side, False)
        except Exception:  # noqa: BLE001
            suppress = False
        if suppress:
            self.suppress_key()
        return None


# --------------------------------------------------------------------------
# Program
# --------------------------------------------------------------------------


def start_listeners(cfg: Config, app: ScrollAfterAim, filters_cls: type | None = None,
                    on_windows: bool | None = None):
    """Create and start the mouse / keyboard listeners. Returns
    ``(mouse_listener, keyboard_listener_or_None, filters_or_None, hotkey_or_None)``."""
    from pynput import keyboard, mouse

    on_windows = sys.platform == "win32" if on_windows is None else on_windows
    mouse_ctl = mouse.Controller()
    key_ctl = keyboard.Controller()
    if app._scroll is None:
        app._scroll = lambda dy: mouse_ctl.scroll(0, dy)

    filters = None
    if cfg.block_shift and on_windows:
        gate = ShiftGate(cfg, enabled=lambda: app.enabled, window_ok=app.window_ok)
        shift_keys = {"left": keyboard.Key.shift, "right": keyboard.Key.shift_r}
        runner = ActionRunner(
            gate,
            press_key=lambda side, down: (key_ctl.press if down else key_ctl.release)(
                shift_keys[side]),
            press_right=lambda: mouse_ctl.press(mouse.Button.right),
        )
        filters = (filters_cls or Win32Filters)(gate, runner)

    def on_click(x, y, button, pressed):
        if button == mouse.Button.right:
            app.on_right_button(pressed)

    mouse_options = {"win32_event_filter": filters.mouse} if filters else {}
    listener = mouse.Listener(on_click=on_click, **mouse_options)
    listener.daemon = True

    hotkey = None
    if cfg.toggle_hotkey:
        try:
            hotkey = keyboard.HotKey(keyboard.HotKey.parse(cfg.toggle_hotkey), app.toggle)
        except (ValueError, KeyError) as exc:
            print(f"Ignoring toggle_hotkey {cfg.toggle_hotkey!r}: {exc}")

    kb_listener = None
    if hotkey is not None or filters is not None:
        def on_press(key):
            if hotkey is not None:
                hotkey.press(kb_listener.canonical(key))

        def on_release(key):
            if hotkey is not None:
                hotkey.release(kb_listener.canonical(key))

        key_options = {"win32_event_filter": filters.key} if filters else {}
        kb_listener = keyboard.Listener(on_press=on_press, on_release=on_release, **key_options)
        kb_listener.daemon = True

    if filters is not None:
        filters.suppress_mouse = listener.suppress_event
        filters.suppress_key = kb_listener.suppress_event

    listener.start()
    if kb_listener is not None:
        kb_listener.start()
    listener.wait()
    if kb_listener is not None:
        kb_listener.wait()
    return listener, kb_listener, filters, hotkey


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--config", type=Path, default=None, help="settings file to use")
    args = ap.parse_args(argv)

    try:
        sys.stdout.reconfigure(line_buffering=True)
    except (AttributeError, ValueError):
        pass
    print(APP)
    print("=" * len(APP))
    if already_running():
        print("It is already running in another window. Close this one.")
        return 1

    try:
        from pynput import keyboard, mouse  # noqa: F401
    except Exception as exc:  # noqa: BLE001 - pynput raises several error types
        print(f"Cannot listen to the mouse here: {exc}")
        return 1

    cfg, note = load_config(args.config or default_config_path())
    print(note)

    app = ScrollAfterAim(cfg, scroll=None)
    mouse_listener, kb_listener, filters, hotkey = start_listeners(cfg, app)

    where = f"windows whose title contains '{cfg.window_title}'" if cfg.window_title else "any window"
    if cfg.window_title and foreground_window_title() is None:
        where = "any window (window filtering only works on Windows)"
    print()
    print(f"Running in {where}.")
    if cfg.notches > 0:
        print(f"- Hold right-click for at least {cfg.min_hold_ms} ms and let go -> "
              f"scrolls {cfg.direction} {cfg.notches}x after {cfg.delay_ms} ms.")
    if filters is not None:
        print("- While right-click is held, Shift is blocked"
              + (" (and pressed again afterwards if you still hold it)." if cfg.resume_shift
                 else "."))
    elif cfg.block_shift:
        print("- Shift blocking only works on Windows, so it is off here.")
    if hotkey is not None:
        print(f"- {cfg.toggle_hotkey} pauses / resumes.")
    print("Close this window (or press Ctrl+C) to stop.")
    print()

    try:
        while mouse_listener.is_alive():
            mouse_listener.join(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        mouse_listener.stop()
        if kb_listener is not None:
            kb_listener.stop()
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
