"""Third-person camera modes.

In first person, shots go to the screen centre. In many third-person games
the bullet leaves the gun barrel instead, which sits beside the camera, so
it lands to one side of the centre, and the side flips when the camera
swaps shoulders. This module keeps track of which camera the game is in
(by listening to the same keys the game uses) and tells the overlay how
far to move the crosshair.

Game control names are lower-case: a character (``v``), a key name
(``caps_lock``, ``tab``, ``shift``) or a mouse input (``mouse_middle``,
``mouse_x1``, ``mouse_x2``, ``wheel_up``, ``wheel_down``).
"""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from .settings import CameraSettings

MODES = ("first", "third_right", "third_left")
MODE_LABELS = {
    "first": "First person",
    "third_right": "Third person – character on the left",
    "third_left": "Third person – character on the right",
}
MOUSE_TRIGGERS = ("mouse_middle", "mouse_x1", "mouse_x2", "wheel_up", "wheel_down")

_PRETTY = {
    "mouse_middle": "Middle mouse button",
    "mouse_x1": "Mouse back button",
    "mouse_x2": "Mouse forward button",
    "wheel_up": "Mouse wheel up",
    "wheel_down": "Mouse wheel down",
    "caps_lock": "Caps Lock",
    "page_up": "Page Up",
    "page_down": "Page Down",
}


def normalize_trigger(name: str) -> str:
    """``<Caps_Lock>`` -> ``caps_lock``; left/right modifier variants merge."""
    n = (name or "").strip()
    if n.startswith("<") and n.endswith(">"):
        n = n[1:-1]
    n = n if len(n) == 1 else n.lower()
    for mod in ("shift", "ctrl", "alt", "cmd"):
        if n in (f"{mod}_l", f"{mod}_r"):
            return mod
    if n == "alt_gr":
        return "alt"
    return n.lower()


def pretty_trigger(name: str) -> str:
    n = normalize_trigger(name)
    if not n:
        return ""
    if n in _PRETTY:
        return _PRETTY[n]
    if len(n) == 1:
        return n.upper()
    return n.replace("_", " ").title()


def other_shoulder(mode: str) -> str:
    return "third_left" if mode == "third_right" else "third_right"


class CameraModeController(QObject):
    """Tracks the game's camera mode and the crosshair offset that goes with it."""

    mode_changed = Signal(str)  # effective mode
    offset_changed = Signal(int, int)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.settings = CameraSettings()
        self._mode = "third_right"
        self._last_third = "third_right"
        self._aiming = False
        self._emitted: tuple[str, tuple[int, int]] | None = None

    # -- configuration ------------------------------------------------------

    def configure(self, settings: CameraSettings, reset_mode: bool = False) -> None:
        self.settings = settings
        if reset_mode:
            start = settings.start_mode if settings.start_mode in MODES else "third_right"
            self._mode = start
            self._last_third = start if start != "first" else "third_right"
        self._emit()

    # -- state ------------------------------------------------------------------

    @property
    def mode(self) -> str:
        """The camera mode the game is in (ignoring aiming)."""
        return self._mode

    @property
    def effective_mode(self) -> str:
        if self._aiming and self.settings.aim_first_person:
            return "first"
        return self._mode

    def offset_for(self, mode: str) -> tuple[int, int]:
        s = self.settings
        if not s.enabled or mode == "first":
            return 0, 0
        if mode == "third_right":
            return s.right_x, s.right_y
        if s.mirror_left:
            return -s.right_x, s.right_y
        return s.left_x, s.left_y

    def offset(self) -> tuple[int, int]:
        return self.offset_for(self.effective_mode)

    # -- actions ------------------------------------------------------------------

    def set_mode(self, mode: str) -> None:
        if mode not in MODES:
            return
        self._mode = mode
        if mode != "first":
            self._last_third = mode
        self.settings.start_mode = mode
        self._emit()

    def toggle_view(self) -> None:
        self.set_mode(self._last_third if self._mode == "first" else "first")

    def swap_shoulder(self) -> None:
        if self._mode == "first":
            # Most games remember the shoulder for when you go back to third person.
            self._last_third = other_shoulder(self._last_third)
        else:
            self.set_mode(other_shoulder(self._mode))

    def cycle(self) -> None:
        self.set_mode(MODES[(MODES.index(self._mode) + 1) % len(MODES)])

    def set_aiming(self, held: bool) -> None:
        self._aiming = bool(held)
        self._emit()

    def on_trigger(self, name: str) -> None:
        """A game control was pressed (keyboard key or mouse input)."""
        s = self.settings
        if not s.enabled:
            return
        n = normalize_trigger(name)
        if not n:
            return
        if n == normalize_trigger(s.key_toggle_view):
            self.toggle_view()
        elif n == normalize_trigger(s.key_swap_shoulder):
            self.swap_shoulder()
        elif n == normalize_trigger(s.key_first):
            self.set_mode("first")
        elif n == normalize_trigger(s.key_third):
            self.set_mode(self._last_third)

    def nudge(self, dx: int, dy: int) -> bool:
        """Move the aim point of the current third-person mode by a few pixels.

        Returns False when there is no third-person offset to change (first
        person, or the feature is off); the caller then moves the whole
        overlay instead.
        """
        s = self.settings
        mode = self.effective_mode
        if not s.enabled or mode == "first":
            return False
        if mode == "third_right":
            s.right_x += dx
            s.right_y += dy
        elif s.mirror_left:
            s.right_x -= dx  # the left view mirrors the right one
            s.right_y += dy
        else:
            s.left_x += dx
            s.left_y += dy
        self._emit()
        return True

    def triggers(self) -> set[str]:
        s = self.settings
        if not s.enabled:
            return set()
        names = (s.key_toggle_view, s.key_swap_shoulder, s.key_first, s.key_third)
        return {normalize_trigger(n) for n in names if normalize_trigger(n)}

    # -- internals ------------------------------------------------------------------

    def _emit(self) -> None:
        state = (self.effective_mode, self.offset())
        if state == self._emitted:
            return
        old = self._emitted
        self._emitted = state
        if old is None or old[0] != state[0]:
            self.mode_changed.emit(state[0])
        if old is None or old[1] != state[1]:
            self.offset_changed.emit(*state[1])
