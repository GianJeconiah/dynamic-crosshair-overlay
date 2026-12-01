"""Small input helpers that send input to the game.

Currently one: scroll the mouse wheel after the right mouse button is
released, e.g. so the game's camera zooms back out to third person after
aiming down sights.
"""

from __future__ import annotations

import time
from typing import Callable

from PySide6.QtCore import QObject, QTimer, Signal

from . import platform_utils
from .settings import AimScrollSettings

NOTCH_INTERVAL_MS = 15  # gap between wheel notches so games count each one


def _pynput_scroll(dy: int) -> None:
    from pynput.mouse import Controller

    Controller().scroll(0, dy)


class AimReleaseScroller(QObject):
    """Sends wheel notches after the right mouse button is let go."""

    scrolled = Signal(int)  # notches sent (negative = down)

    def __init__(self, parent: QObject | None = None,
                 scroll: Callable[[int], None] = _pynput_scroll,
                 window_title: Callable[[], str | None] = platform_utils.foreground_window_title):
        super().__init__(parent)
        self.settings = AimScrollSettings()
        self._scroll = scroll
        self._window_title = window_title
        self._pressed_at: float | None = None
        self._remaining = 0
        self._step = -1
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._send_one)

    def configure(self, settings: AimScrollSettings) -> None:
        self.settings = settings
        if not settings.enabled:
            self._pressed_at = None
            self._remaining = 0
            self._timer.stop()

    def window_matches(self) -> bool:
        wanted = self.settings.window_title.strip().lower()
        if not wanted:
            return True
        title = self._window_title()
        if title is None:  # unknown on this platform: do not block
            return True
        return wanted in title.lower()

    def on_right_button(self, held: bool) -> None:
        s = self.settings
        if not s.enabled:
            return
        if held:
            self._pressed_at = time.monotonic()
            self._remaining = 0  # a new aim cancels a scroll still in progress
            self._timer.stop()
            return
        pressed_at, self._pressed_at = self._pressed_at, None
        if pressed_at is None:
            return
        held_ms = (time.monotonic() - pressed_at) * 1000.0
        if held_ms < s.min_hold_ms or s.notches <= 0 or not self.window_matches():
            return
        self._remaining = s.notches
        self._step = 1 if s.direction == "up" else -1
        self._timer.start(max(0, s.delay_ms))

    def _send_one(self) -> None:
        if self._remaining <= 0:
            return
        try:
            self._scroll(self._step)
        except Exception:  # noqa: BLE001 - backend unavailable; nothing to do
            self._remaining = 0
            return
        self._remaining -= 1
        self.scrolled.emit(self._step)
        if self._remaining > 0:
            self._timer.start(NOTCH_INTERVAL_MS)
