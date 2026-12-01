"""Global hotkeys and the "dynamic" crosshair spread.

Input is read with ``pynput`` (optional). Listener callbacks run on pynput's
own threads and only emit Qt signals, which Qt delivers on the GUI thread.
Nothing that is typed or clicked is stored or logged.
"""

from __future__ import annotations

import time

from PySide6.QtCore import QElapsedTimer, QObject, Qt, QTimer, Signal

from .camera import MOUSE_TRIGGERS
from .settings import DynamicSettings, HotkeySettings


def pynput_status() -> tuple[bool, str]:
    """``(available, reason)`` for the optional global-input backend."""
    try:
        from pynput import keyboard, mouse  # noqa: F401
    except Exception as exc:  # noqa: BLE001 - pynput raises various errors
        return False, str(exc).splitlines()[0] if str(exc) else type(exc).__name__
    return True, ""


def validate_hotkey(combo: str) -> str | None:
    """Return an error message, or ``None`` if ``combo`` is usable."""
    combo = combo.strip()
    if not combo:
        return None  # empty = disabled
    ok, reason = pynput_status()
    if not ok:
        return None  # cannot check without the backend; it is disabled anyway
    from pynput import keyboard

    try:
        keyboard.HotKey.parse(combo)
    except (ValueError, KeyError) as exc:
        return f"Invalid hotkey {combo!r}: {exc}"
    return None


def key_name(key) -> str:
    """Normalised name of a pynput key (see :mod:`crosshair_overlay.camera`)."""
    from pynput import keyboard

    from .camera import normalize_trigger

    if isinstance(key, keyboard.KeyCode):
        if key.char and key.char.isprintable():
            return key.char.lower()
        vk = key.vk
        # With Ctrl held some platforms report a control character instead of
        # the letter; fall back to the virtual key code for letters / digits.
        if vk is not None and (0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A or 0x61 <= vk <= 0x7A):
            return chr(vk).lower()
        return f"vk{vk}" if vk is not None else ""
    return normalize_trigger(getattr(key, "name", "") or "")


def mouse_button_name(button) -> str:
    name = getattr(button, "name", "") or ""
    return {
        "middle": "mouse_middle",
        "x1": "mouse_x1", "button8": "mouse_x1",
        "x2": "mouse_x2", "button9": "mouse_x2",
    }.get(name, "")


WHEEL_DEBOUNCE_MS = 250  # one wheel "flick" sends several notches


class InputHooks(QObject):
    """Owns the pynput keyboard and mouse listeners."""

    hotkey = Signal(str)  # action name
    firing = Signal(bool)
    aiming = Signal(bool)
    moving = Signal(bool)
    game_input = Signal(str)  # a game control the camera tracker listens for

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._kb = None
        self._mouse = None
        self._hotkeys: list = []
        self._move_keys: set[str] = set()
        self._held_move: set[str] = set()
        self._triggers: set[str] = set()
        self._held_triggers: set[str] = set()
        self._last_wheel: dict[str, float] = {}
        self.errors: list[str] = []

    def configure(self, hotkeys: HotkeySettings, dynamic: DynamicSettings,
                  triggers: set[str] | None = None, need_aim: bool = False) -> None:
        """(Re)start listeners for ``hotkeys``, the dynamic spread and the
        camera-tracking ``triggers`` (``need_aim``: report the right button)."""
        self.stop()
        self.errors = []
        triggers = set(triggers or ())
        ok, reason = pynput_status()
        if not ok:
            if hotkeys.enabled or dynamic.enabled or triggers or need_aim:
                self.errors.append(f"Global input is unavailable: {reason}")
            return
        from pynput import keyboard, mouse

        self._hotkeys = []
        if hotkeys.enabled:
            for action, combo in hotkeys.bindings().items():
                combo = combo.strip()
                if not combo:
                    continue
                try:
                    keys = keyboard.HotKey.parse(combo)
                except (ValueError, KeyError) as exc:
                    self.errors.append(f"Hotkey {combo!r} ignored: {exc}")
                    continue
                self._hotkeys.append(
                    keyboard.HotKey(keys, lambda a=action: self.hotkey.emit(a))
                )

        self._move_keys = set()
        if dynamic.enabled and dynamic.move_spread > 0:
            self._move_keys = {
                k.strip().lower() for k in dynamic.movement_keys.split(",") if k.strip()
            }
        self._held_move = set()
        self._triggers = triggers
        self._held_triggers = set()
        self._last_wheel = {}
        key_triggers = {t for t in triggers if t not in MOUSE_TRIGGERS}
        mouse_triggers = triggers & set(MOUSE_TRIGGERS)

        if self._hotkeys or self._move_keys or key_triggers:
            listener = keyboard.Listener(on_press=self._on_press, on_release=self._on_release)
            listener.daemon = True
            self._kb = listener
            listener.start()

        want_mouse = (
            (dynamic.enabled and (dynamic.fire_spread > 0 or dynamic.hide_while_aiming))
            or need_aim or bool(mouse_triggers)
        )
        if want_mouse:
            ml = mouse.Listener(on_click=self._on_click, on_scroll=self._on_scroll)
            ml.daemon = True
            self._mouse = ml
            ml.start()

    def stop(self) -> None:
        for listener in (self._kb, self._mouse):
            if listener is not None:
                try:
                    listener.stop()
                except Exception:  # noqa: BLE001
                    pass
        self._kb = self._mouse = None

    # -- listener callbacks (pynput threads) ------------------------------

    def _trigger_down(self, name: str) -> None:
        # Holding a key auto-repeats the press event; only the first counts.
        if name in self._triggers and name not in self._held_triggers:
            self._held_triggers.add(name)
            self.game_input.emit(name)

    def _on_press(self, key) -> None:
        kb = self._kb
        if kb is None:
            return
        canonical = kb.canonical(key)
        for hk in self._hotkeys:
            hk.press(canonical)
        name = key_name(key)
        self._trigger_down(name)
        if name in self._move_keys and name not in self._held_move:
            was_moving = bool(self._held_move)
            self._held_move.add(name)
            if not was_moving:
                self.moving.emit(True)

    def _on_release(self, key) -> None:
        kb = self._kb
        if kb is None:
            return
        canonical = kb.canonical(key)
        for hk in self._hotkeys:
            hk.release(canonical)
        name = key_name(key)
        self._held_triggers.discard(name)
        if name in self._held_move:
            self._held_move.discard(name)
            if not self._held_move:
                self.moving.emit(False)

    def _on_click(self, x, y, button, pressed) -> None:
        from pynput import mouse

        if button == mouse.Button.left:
            self.firing.emit(bool(pressed))
        elif button == mouse.Button.right:
            self.aiming.emit(bool(pressed))
        else:
            name = mouse_button_name(button)
            if not name:
                return
            if pressed:
                self._trigger_down(name)
            else:
                self._held_triggers.discard(name)

    def _on_scroll(self, x, y, dx, dy) -> None:
        if not dy:
            return
        name = "wheel_up" if dy > 0 else "wheel_down"
        if name not in self._triggers:
            return
        now = time.monotonic()
        if now - self._last_wheel.get(name, -1e9) < WHEEL_DEBOUNCE_MS / 1000.0:
            self._last_wheel[name] = now
            return
        self._last_wheel[name] = now
        self.game_input.emit(name)


class SpreadController(QObject):
    """Animates the spread value towards a target based on input state."""

    spread_changed = Signal(float)
    aiming_changed = Signal(bool)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.settings = DynamicSettings()
        self._firing = False
        self._moving = False
        self._aiming = False
        self._pulse_ms = 0
        self._spread = 0.0
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(8)
        self._timer.timeout.connect(self._tick)
        self._clock = QElapsedTimer()

    @property
    def spread(self) -> float:
        return self._spread

    def max_spread(self) -> float:
        s = self.settings
        return max(s.fire_spread, s.move_spread, 0.0)

    def configure(self, settings: DynamicSettings) -> None:
        self.settings = settings
        if not settings.enabled:
            self._firing = self._moving = False
            self.set_aiming(False)
        self._kick()

    def set_firing(self, on: bool) -> None:
        self._firing = on
        self._kick()

    def set_moving(self, on: bool) -> None:
        self._moving = on
        self._kick()

    def set_aiming(self, on: bool) -> None:
        on = on and self.settings.enabled and self.settings.hide_while_aiming
        if on != self._aiming:
            self._aiming = on
            self.aiming_changed.emit(on)

    def pulse(self, ms: int = 450) -> None:
        """Simulate a short burst of fire (used by the "Test" button)."""
        self._pulse_ms = ms
        self._kick()

    def _target(self) -> float:
        s = self.settings
        t = s.fire_spread if self._pulse_ms > 0 else 0.0
        if s.enabled:
            if self._firing:
                t = max(t, s.fire_spread)
            if self._moving:
                t = max(t, s.move_spread)
        return t

    def _kick(self) -> None:
        if not self._timer.isActive():
            self._clock.start()
            self._timer.start()

    def _tick(self) -> None:
        dt_ms = self._clock.restart()
        dt = min(dt_ms, 100) / 1000.0
        if self._pulse_ms > 0:
            self._pulse_ms = max(0, self._pulse_ms - dt_ms)
        target = self._target()
        s = self.settings
        cur = self._spread
        if cur < target:
            cur = min(target, cur + max(s.expand_speed, 1.0) * dt)
        elif cur > target:
            cur = max(target, cur - max(s.recover_speed, 1.0) * dt)
        if abs(cur - self._spread) > 1e-6:
            self._spread = cur
            self.spread_changed.emit(cur)
        if abs(cur - target) < 1e-6 and self._pulse_ms <= 0:
            self._timer.stop()
