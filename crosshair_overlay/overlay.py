"""The transparent, click-through, always-on-top crosshair window."""

from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRect, Qt, QTimer
from PySide6.QtGui import QGuiApplication, QImage, QPainter, QScreen
from PySide6.QtWidgets import QWidget

from . import platform_utils
from .model import Crosshair
from .render import crosshair_extent, render_image
from .settings import OverlaySettings


@dataclass(frozen=True)
class OverlayGeometry:
    window: QRect  # logical (device independent) window rectangle
    origin: QPointF  # crosshair centre inside the window, in physical pixels
    image_width: int  # physical pixels
    image_height: int
    dpr: float


def _align_step(dpr: float) -> int:
    """Smallest logical step that is a whole number of physical pixels."""
    for m in range(1, 9):
        if abs(m * dpr - round(m * dpr)) < 1e-3:
            return m
    return 1


def compute_geometry(
    screen_rect: QRect, dpr: float, extent: float, offset_x: int = 0, offset_y: int = 0
) -> OverlayGeometry:
    """Place a window so the crosshair centre lands on the centre pixel of
    the screen (plus ``offset``), in *physical* pixels, whatever the DPI."""
    dpr = dpr if dpr > 0 else 1.0
    phys_w = round(screen_rect.width() * dpr)
    phys_h = round(screen_rect.height() * dpr)
    cx = phys_w // 2 + int(offset_x)  # index of the centre pixel
    cy = phys_h // 2 + int(offset_y)
    half = int(math.ceil(max(extent, 1.0))) + 4  # small safety margin
    m = _align_step(dpr)

    lx = math.floor((cx - half) / dpr / m) * m
    ly = math.floor((cy - half) / dpr / m) * m
    lw = math.ceil(((cx + half + 1) / dpr - lx) / m) * m
    lh = math.ceil(((cy + half + 1) / dpr - ly) / m) * m

    origin = QPointF(cx + 0.5 - lx * dpr, cy + 0.5 - ly * dpr)
    window = QRect(screen_rect.x() + lx, screen_rect.y() + ly, lw, lh)
    return OverlayGeometry(window, origin, round(lw * dpr), round(lh * dpr), dpr)


class OverlayWindow(QWidget):
    def __init__(self) -> None:
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.NoDropShadowWindowHint
        )
        super().__init__(None, flags)
        self.setWindowTitle("Crosshair overlay")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self._xh = Crosshair()
        self._settings = OverlaySettings()
        self._max_spread = 0.0
        self._spread = 0.0
        self._suppressed = False  # e.g. hidden while aiming down sights
        self._mode_offset = (0, 0)  # extra offset for third-person camera modes
        self._geometry: OverlayGeometry | None = None
        self._image = QImage()

        self._top_timer = QTimer(self)
        self._top_timer.setInterval(2000)
        self._top_timer.timeout.connect(lambda: platform_utils.keep_on_top(self))

        app = QGuiApplication.instance()
        app.screenAdded.connect(lambda *_: self._relayout())
        app.screenRemoved.connect(lambda *_: self._relayout())
        app.primaryScreenChanged.connect(lambda *_: self._relayout())
        self._watched_screens: set[int] = set()

    # -- public API -------------------------------------------------------

    def configure(self, xh: Crosshair, settings: OverlaySettings, max_spread: float = 0.0) -> None:
        self._xh = xh
        self._settings = settings
        self._max_spread = max(0.0, max_spread)
        self._relayout()
        self._apply_visibility()

    def set_spread(self, spread: float) -> None:
        if abs(spread - self._spread) < 1e-3:
            return
        self._spread = spread
        self._rerender()

    def set_mode_offset(self, dx: int, dy: int) -> None:
        """Extra shift (physical pixels) on top of the configured offset."""
        if (dx, dy) != self._mode_offset:
            self._mode_offset = (int(dx), int(dy))
            self._relayout()

    def set_suppressed(self, suppressed: bool) -> None:
        if suppressed != self._suppressed:
            self._suppressed = suppressed
            self._apply_visibility()

    def target_screen(self) -> QScreen:
        screens = QGuiApplication.screens()
        idx = self._settings.screen
        if 0 <= idx < len(screens):
            return screens[idx]
        return QGuiApplication.primaryScreen()

    @property
    def geometry_info(self) -> OverlayGeometry | None:
        return self._geometry

    # -- internals --------------------------------------------------------

    def _apply_visibility(self) -> None:
        want = self._settings.visible and not self._suppressed
        if want and not self.isVisible():
            self.show()
            platform_utils.prepare_overlay_window(self)
            platform_utils.keep_on_top(self)
        elif not want and self.isVisible():
            self.hide()
        if want and self._settings.keep_on_top:
            self._top_timer.start()
        else:
            self._top_timer.stop()

    def _relayout(self) -> None:
        screen = self.target_screen()
        if screen is None:
            return
        if id(screen) not in self._watched_screens:
            self._watched_screens.add(id(screen))
            screen.geometryChanged.connect(lambda *_: self._relayout())
        extent = max(
            crosshair_extent(self._xh, 0.0),
            crosshair_extent(self._xh, self._max_spread),
        )
        geo = compute_geometry(
            screen.geometry(), screen.devicePixelRatio(), extent,
            self._settings.offset_x + self._mode_offset[0],
            self._settings.offset_y + self._mode_offset[1],
        )
        self._geometry = geo
        if self.screen() is not screen:
            self.setScreen(screen)
        if self.geometry() != geo.window:
            self.setGeometry(geo.window)
        self._rerender()

    def _rerender(self) -> None:
        geo = self._geometry
        if geo is None:
            return
        img = render_image(self._xh, geo.image_width, geo.image_height, self._spread, geo.origin)
        img.setDevicePixelRatio(geo.dpr)
        self._image = img
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        p = QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        p.fillRect(self.rect(), Qt.GlobalColor.transparent)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        if not self._image.isNull():
            p.drawImage(QPointF(0, 0), self._image)
        p.end()
