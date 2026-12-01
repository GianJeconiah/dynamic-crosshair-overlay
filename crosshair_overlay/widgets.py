"""Reusable widgets for the editor window."""

from __future__ import annotations

import math
import sys

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QIcon,
    QImage,
    QKeyEvent,
    QKeySequence,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .model import Crosshair, Layer
from .render import render_image

# --------------------------------------------------------------------------
# Value controls
# --------------------------------------------------------------------------


class ValueEdit(QWidget):
    """Slider + spin box for a number."""

    valueChanged = Signal(float)

    def __init__(self, minimum: float, maximum: float, step: float = 1.0,
                 decimals: int = 0, value: float = 0.0, parent: QWidget | None = None):
        super().__init__(parent)
        self._min, self._max, self._step = minimum, maximum, step if step > 0 else 1.0
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, max(1, round((maximum - minimum) / self._step)))
        self.slider.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.spin = QDoubleSpinBox()
        self.spin.setRange(minimum, maximum)
        self.spin.setSingleStep(step)
        self.spin.setDecimals(decimals)
        self.spin.setFixedWidth(82)
        self.spin.setAlignment(Qt.AlignmentFlag.AlignRight)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.slider, 1)
        lay.addWidget(self.spin)
        self.setValue(value)
        self.slider.valueChanged.connect(self._from_slider)
        self.spin.valueChanged.connect(self._from_spin)

    def value(self) -> float:
        return self.spin.value()

    def setValue(self, v: float) -> None:  # noqa: N802 - Qt naming
        self.spin.blockSignals(True)
        self.slider.blockSignals(True)
        self.spin.setValue(v)
        self.slider.setValue(round((v - self._min) / self._step))
        self.spin.blockSignals(False)
        self.slider.blockSignals(False)

    def _from_slider(self, i: int) -> None:
        v = self._min + i * self._step
        self.spin.blockSignals(True)
        self.spin.setValue(v)
        self.spin.blockSignals(False)
        self.valueChanged.emit(self.spin.value())

    def _from_spin(self, v: float) -> None:
        self.slider.blockSignals(True)
        self.slider.setValue(round((v - self._min) / self._step))
        self.slider.blockSignals(False)
        self.valueChanged.emit(v)


class ColorButton(QToolButton):
    """Shows a colour swatch and opens a colour picker on click."""

    colorChanged = Signal(str)

    def __init__(self, color: str = "#00ff00", parent: QWidget | None = None):
        super().__init__(parent)
        self._color = color
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.setIconSize(QSize(28, 16))
        self.setMinimumWidth(120)
        self.clicked.connect(self._pick)
        self._refresh()

    def color(self) -> str:
        return self._color

    def setColor(self, color: str) -> None:  # noqa: N802
        self._color = color
        self._refresh()

    def _refresh(self) -> None:
        pm = QPixmap(28, 16)
        pm.fill(QColor(self._color))
        p = QPainter(pm)
        p.setPen(QColor(0, 0, 0, 160))
        p.drawRect(0, 0, 27, 15)
        p.end()
        self.setIcon(QIcon(pm))
        self.setText(self._color.upper())

    def _pick(self) -> None:
        c = QColorDialog.getColor(QColor(self._color), self, "Choose colour")
        if c.isValid():
            self._color = c.name()
            self._refresh()
            self.colorChanged.emit(self._color)


# --------------------------------------------------------------------------
# Hotkey recorder
# --------------------------------------------------------------------------

_SPECIAL_KEYS = {
    Qt.Key.Key_Space: "<space>", Qt.Key.Key_Tab: "<tab>", Qt.Key.Key_Escape: "<esc>",
    Qt.Key.Key_Backspace: "<backspace>", Qt.Key.Key_Return: "<enter>",
    Qt.Key.Key_Enter: "<enter>", Qt.Key.Key_Insert: "<insert>", Qt.Key.Key_Delete: "<delete>",
    Qt.Key.Key_Home: "<home>", Qt.Key.Key_End: "<end>", Qt.Key.Key_PageUp: "<page_up>",
    Qt.Key.Key_PageDown: "<page_down>", Qt.Key.Key_Up: "<up>", Qt.Key.Key_Down: "<down>",
    Qt.Key.Key_Left: "<left>", Qt.Key.Key_Right: "<right>", Qt.Key.Key_Pause: "<pause>",
    Qt.Key.Key_ScrollLock: "<scroll_lock>", Qt.Key.Key_NumLock: "<num_lock>",
    Qt.Key.Key_CapsLock: "<caps_lock>", Qt.Key.Key_Print: "<print_screen>",
    Qt.Key.Key_Menu: "<menu>",
}
_MODIFIER_KEYS = {
    Qt.Key.Key_Control, Qt.Key.Key_Shift, Qt.Key.Key_Alt, Qt.Key.Key_Meta,
    Qt.Key.Key_AltGr, Qt.Key.Key_Super_L, Qt.Key.Key_Super_R,
}


def key_event_to_hotkey(event: QKeyEvent) -> str | None:
    """Convert a key press into pynput hotkey syntax, e.g. ``<ctrl>+<alt>+x``."""
    key = event.key()
    if key in _MODIFIER_KEYS or key == Qt.Key.Key_unknown:
        return None
    mods = event.modifiers()
    parts: list[str] = []
    ctrl, meta = Qt.KeyboardModifier.ControlModifier, Qt.KeyboardModifier.MetaModifier
    if sys.platform == "darwin":  # Qt maps Command to Control on macOS
        ctrl, meta = meta, ctrl
    if mods & ctrl:
        parts.append("<ctrl>")
    if mods & Qt.KeyboardModifier.AltModifier:
        parts.append("<alt>")
    if mods & Qt.KeyboardModifier.ShiftModifier:
        parts.append("<shift>")
    if mods & meta:
        parts.append("<cmd>")
    if Qt.Key.Key_F1 <= key <= Qt.Key.Key_F24:
        parts.append(f"<f{key - Qt.Key.Key_F1 + 1}>")
    elif key in _SPECIAL_KEYS:
        parts.append(_SPECIAL_KEYS[key])
    else:
        text = QKeySequence(key).toString().lower()
        if len(text) != 1:
            return None
        if text == "+":
            return None  # '+' is the separator in the hotkey syntax
        parts.append(text)
    return "+".join(parts)


def pretty_hotkey(combo: str) -> str:
    """``<ctrl>+<alt>+x`` -> ``Ctrl + Alt + X``."""
    names = {"cmd": "Cmd" if sys.platform == "darwin" else "Win", "esc": "Esc",
             "page_up": "PgUp", "page_down": "PgDn", "print_screen": "PrtSc"}
    parts = []
    for part in combo.split("+"):
        part = part.strip()
        if not part:
            continue
        if part.startswith("<") and part.endswith(">"):
            key = part[1:-1]
            part = names.get(key) or key.replace("_", " ").title()
        else:
            part = part.upper()
        parts.append(part)
    return " + ".join(parts)


class HotkeyEdit(QPushButton):
    """Click, then press a key combination to record it."""

    hotkeyChanged = Signal(str)

    def __init__(self, hotkey: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self._hotkey = hotkey
        self._recording = False
        self.setCheckable(True)
        self.setMinimumWidth(180)
        self.toggled.connect(self._set_recording)
        self._refresh()

    def hotkey(self) -> str:
        return self._hotkey

    def setHotkey(self, hk: str) -> None:  # noqa: N802
        self._hotkey = hk
        self._refresh()

    def _refresh(self) -> None:
        if self._recording:
            self.setText("Press keys… (Esc = cancel, Del = clear)")
        else:
            self.setText(pretty_hotkey(self._hotkey) or "(none)")
            self.setToolTip(self._hotkey)

    def _set_recording(self, on: bool) -> None:
        self._recording = on
        if on:
            self.setFocus()
        self._refresh()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if not self._recording:
            super().keyPressEvent(event)
            return
        no_mods = not (event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier)
        if event.key() == Qt.Key.Key_Escape and no_mods:
            self.setChecked(False)
            return
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and no_mods:
            self._hotkey = ""
            self.setChecked(False)
            self.hotkeyChanged.emit("")
            return
        hk = key_event_to_hotkey(event)
        if hk:
            self._hotkey = hk
            self.setChecked(False)
            self.hotkeyChanged.emit(hk)

    def focusOutEvent(self, event) -> None:  # noqa: N802
        if self._recording:
            self.setChecked(False)
        super().focusOutEvent(event)


def key_event_to_game_key(event: QKeyEvent) -> str | None:
    """A single key (no combination) as a game-control name, e.g. ``v`` or ``caps_lock``."""
    key = event.key()
    ctrl, meta = Qt.Key.Key_Control, Qt.Key.Key_Meta
    if sys.platform == "darwin":
        ctrl, meta = meta, ctrl
    modifiers = {ctrl: "ctrl", meta: "cmd", Qt.Key.Key_Shift: "shift",
                 Qt.Key.Key_Alt: "alt", Qt.Key.Key_AltGr: "alt"}
    if key in modifiers:
        return modifiers[key]
    if Qt.Key.Key_F1 <= key <= Qt.Key.Key_F24:
        return f"f{key - Qt.Key.Key_F1 + 1}"
    if key in _SPECIAL_KEYS:
        return _SPECIAL_KEYS[key].strip("<>")
    text = QKeySequence(key).toString().lower()
    return text if len(text) == 1 else None


class GameKeyEdit(QPushButton):
    """Records one game control: a key, an extra mouse button or the wheel."""

    keyChanged = Signal(str)

    def __init__(self, key: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self._key = key
        self._recording = False
        self.setCheckable(True)
        self.setMinimumWidth(150)
        self.toggled.connect(self._set_recording)
        self._refresh()

    def minimumSizeHint(self):  # noqa: N802 - let long "recording" text be cut off
        hint = super().minimumSizeHint()
        hint.setWidth(150)
        return hint

    def key(self) -> str:
        return self._key

    def setKey(self, key: str) -> None:  # noqa: N802
        self._key = key
        self._refresh()

    def _refresh(self) -> None:
        from .camera import pretty_trigger

        if self._recording:
            self.setText("Press a key / mouse button / scroll…")
        else:
            self.setText(pretty_trigger(self._key) or "(not set)")

    def _set_recording(self, on: bool) -> None:
        self._recording = on
        if on:
            self.setFocus()
        self._refresh()

    def _finish(self, key: str) -> None:
        self._key = key
        self.setChecked(False)
        self.keyChanged.emit(key)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if not self._recording:
            super().keyPressEvent(event)
            return
        if event.key() == Qt.Key.Key_Escape:
            self.setChecked(False)
        elif event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self._finish("")
        else:
            name = key_event_to_game_key(event)
            if name:
                self._finish(name)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self._recording:
            name = {
                Qt.MouseButton.MiddleButton: "mouse_middle",
                Qt.MouseButton.BackButton: "mouse_x1",
                Qt.MouseButton.ForwardButton: "mouse_x2",
            }.get(event.button())
            if name:
                self._finish(name)
                return
            if event.button() == Qt.MouseButton.RightButton:
                return  # right button = aiming; use the dedicated checkbox
        super().mousePressEvent(event)

    def wheelEvent(self, event) -> None:  # noqa: N802
        if self._recording and event.angleDelta().y():
            self._finish("wheel_up" if event.angleDelta().y() > 0 else "wheel_down")
            return
        super().wheelEvent(event)

    def focusOutEvent(self, event) -> None:  # noqa: N802
        if self._recording:
            self.setChecked(False)
        super().focusOutEvent(event)


# --------------------------------------------------------------------------
# Preview
# --------------------------------------------------------------------------

BACKGROUNDS = ("Scene", "Dark", "Light", "Checker", "Sky")


def paint_background(p: QPainter, rect: QRect, kind: str) -> None:
    if kind == "Dark":
        p.fillRect(rect, QColor("#1b1d23"))
    elif kind == "Light":
        p.fillRect(rect, QColor("#e9eaee"))
    elif kind == "Checker":
        s = 16
        p.fillRect(rect, QColor("#9a9a9a"))
        dark = QColor("#6b6b6b")
        for y in range(rect.top() - rect.top() % s, rect.bottom() + 1, s):
            for x in range(rect.left() - rect.left() % s, rect.right() + 1, s):
                if (x // s + y // s) % 2:
                    p.fillRect(x, y, s, s, dark)
    elif kind == "Sky":
        g = QLinearGradient(0, rect.top(), 0, rect.bottom())
        g.setColorAt(0, QColor("#7fb6ea"))
        g.setColorAt(1, QColor("#dcecf9"))
        p.fillRect(rect, QBrush(g))
    else:  # "Scene": a rough game-like backdrop to judge contrast
        horizon = rect.top() + int(rect.height() * 0.55)
        sky = QLinearGradient(0, rect.top(), 0, horizon)
        sky.setColorAt(0, QColor("#6d9fd0"))
        sky.setColorAt(1, QColor("#c9dbe8"))
        p.fillRect(QRect(rect.left(), rect.top(), rect.width(), horizon - rect.top()), QBrush(sky))
        ground = QLinearGradient(0, horizon, 0, rect.bottom())
        ground.setColorAt(0, QColor("#8a7a5c"))
        ground.setColorAt(1, QColor("#4e4636"))
        p.fillRect(QRect(rect.left(), horizon, rect.width(), rect.bottom() - horizon + 1), QBrush(ground))
        cx = rect.center().x()
        w = rect.width()
        blocks = [(-0.48, 0.18, 0.30, "#5d6470"), (-0.22, 0.10, 0.18, "#7c838f"),
                  (0.06, 0.16, 0.26, "#4a515c"), (0.30, 0.20, 0.14, "#8d949e")]
        for fx, fw, fh, col in blocks:
            bw, bh = int(w * fw), int(rect.height() * fh)
            p.fillRect(QRect(cx + int(w * fx), horizon - bh, bw, bh), QColor(col))
        p.fillRect(QRect(cx - int(w * 0.05), horizon - int(rect.height() * 0.07),
                         int(w * 0.1), int(rect.height() * 0.07)), QColor("#2f3338"))


class PreviewWidget(QWidget):
    """Shows the crosshair magnified, pixel for pixel."""

    zoomChanged = Signal(int)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._xh = Crosshair()
        self._zoom = 4
        self._spread = 0.0
        self._background = BACKGROUNDS[0]
        self._grid = True
        self.setMinimumSize(280, 280)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_crosshair(self, xh: Crosshair) -> None:
        self._xh = xh
        self.update()

    def set_zoom(self, z: int) -> None:
        z = max(1, min(16, int(z)))
        if z != self._zoom:
            self._zoom = z
            self.zoomChanged.emit(z)
            self.update()

    def zoom(self) -> int:
        return self._zoom

    def set_spread(self, s: float) -> None:
        if abs(s - self._spread) > 1e-6:
            self._spread = s
            self.update()

    def set_background(self, kind: str) -> None:
        self._background = kind
        self.update()

    def set_grid(self, on: bool) -> None:
        self._grid = on
        self.update()

    def wheelEvent(self, event) -> None:  # noqa: N802
        step = 1 if event.angleDelta().y() > 0 else -1
        self.set_zoom(self._zoom + step)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        r = self.rect()
        paint_background(p, r, self._background)
        z = self._zoom
        # Render at 1:1 just enough pixels to cover the widget, then magnify
        # with nearest-neighbour so every screen pixel is visible as a block.
        cells_w = r.width() // z + 3
        cells_h = r.height() // z + 3
        cells_w += 1 - cells_w % 2  # odd, so there is a true centre pixel
        cells_h += 1 - cells_h % 2
        img = render_image(self._xh, cells_w, cells_h, self._spread)
        cx, cy = r.width() / 2.0, r.height() / 2.0
        ox = math.floor(cx - (cells_w // 2 + 0.5) * z)
        oy = math.floor(cy - (cells_h // 2 + 0.5) * z)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        p.drawImage(QRectF(ox, oy, cells_w * z, cells_h * z), img)
        if self._grid and z >= 6:
            p.setPen(QPen(QColor(0, 0, 0, 40), 1))
            for i in range(cells_w + 1):
                x = ox + i * z
                p.drawLine(x, 0, x, r.height())
            for j in range(cells_h + 1):
                y = oy + j * z
                p.drawLine(0, y, r.width(), y)
        p.setPen(QColor(255, 255, 255, 200))
        p.drawText(r.adjusted(8, 4, -8, -4), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom,
                   f"{z}x zoom · scroll to zoom")
        p.end()


# --------------------------------------------------------------------------
# Pixel art editor
# --------------------------------------------------------------------------

SYMMETRY_MODES = {
    "None": (),
    "Mirror left / right": ("x",),
    "Mirror top / bottom": ("y",),
    "4-way": ("x", "y"),
    "8-way (+ diagonals)": ("x", "y", "d"),
}


def symmetric_cells(x: int, y: int, n: int, mode: tuple[str, ...]) -> set[tuple[int, int]]:
    cells = {(x, y)}
    if "d" in mode:
        cells |= {(cy, cx) for cx, cy in cells}
    if "x" in mode:
        cells |= {(n - 1 - cx, cy) for cx, cy in cells}
    if "y" in mode:
        cells |= {(cx, n - 1 - cy) for cx, cy in cells}
    return {(cx, cy) for cx, cy in cells if 0 <= cx < n and 0 <= cy < n}


class PixelCanvas(QWidget):
    changed = Signal()

    def __init__(self, grid: int, pixels: set[tuple[int, int]], color: str,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.grid = grid
        self.pixels = set(pixels)
        self.color = QColor(color)
        self.symmetry: tuple[str, ...] = ("x", "y")
        self._paint_mode: bool | None = None  # True = draw, False = erase
        self.setMinimumSize(360, 360)
        self.setMouseTracking(True)
        self._hover: tuple[int, int] | None = None

    def _geometry(self) -> tuple[float, float, float]:
        side = min(self.width(), self.height()) - 2
        cell = side / self.grid
        ox = (self.width() - cell * self.grid) / 2.0
        oy = (self.height() - cell * self.grid) / 2.0
        return cell, ox, oy

    def _cell_at(self, pos: QPointF) -> tuple[int, int] | None:
        cell, ox, oy = self._geometry()
        x = math.floor((pos.x() - ox) / cell)
        y = math.floor((pos.y() - oy) / cell)
        if 0 <= x < self.grid and 0 <= y < self.grid:
            return x, y
        return None

    def _apply(self, pos: QPointF) -> None:
        c = self._cell_at(pos)
        if c is None or self._paint_mode is None:
            return
        cells = symmetric_cells(c[0], c[1], self.grid, self.symmetry)
        before = len(self.pixels)
        if self._paint_mode:
            new = cells - self.pixels
            self.pixels |= cells
            changed = bool(new)
        else:
            self.pixels -= cells
            changed = len(self.pixels) != before
        if changed:
            self.update()
            self.changed.emit()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._paint_mode = True
        elif event.button() == Qt.MouseButton.RightButton:
            self._paint_mode = False
        self._apply(event.position())

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        self._hover = self._cell_at(event.position())
        self._apply(event.position())
        self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._paint_mode = None

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = None
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.fillRect(self.rect(), self.palette().window())
        cell, ox, oy = self._geometry()
        n = self.grid
        board = QRectF(ox, oy, cell * n, cell * n)
        p.fillRect(board, QColor("#2a2d34"))
        c = n // 2
        p.fillRect(QRectF(ox + c * cell, oy, cell, cell * n), QColor("#30343c"))
        p.fillRect(QRectF(ox, oy + c * cell, cell * n, cell), QColor("#30343c"))
        for x, y in self.pixels:
            if 0 <= x < n and 0 <= y < n:
                p.fillRect(QRectF(ox + x * cell, oy + y * cell, cell, cell), self.color)
        if self._hover is not None:
            p.setPen(Qt.PenStyle.NoPen)
            for hx, hy in symmetric_cells(*self._hover, n, self.symmetry):
                p.fillRect(QRectF(ox + hx * cell, oy + hy * cell, cell, cell), QColor(255, 255, 255, 50))
        p.setPen(QPen(QColor(255, 255, 255, 28), 1))
        for i in range(n + 1):
            p.drawLine(QPointF(ox + i * cell, oy), QPointF(ox + i * cell, oy + n * cell))
            p.drawLine(QPointF(ox, oy + i * cell), QPointF(ox + n * cell, oy + i * cell))
        p.setPen(QPen(QColor("#ff9f0a"), 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(QRectF(ox + c * cell, oy + c * cell, cell, cell))
        p.end()


class PixelEditorDialog(QDialog):
    """Draw a crosshair pixel by pixel. Changes are previewed live."""

    def __init__(self, layer: Layer, on_change, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Draw your crosshair")
        self._layer = layer
        self._on_change = on_change
        self._original = (layer["grid"], [list(px) for px in layer["pixels"]])

        pixels = {(x, y) for x, y in layer["pixels"]}
        self.canvas = PixelCanvas(layer["grid"], pixels, layer["color"])
        self.canvas.changed.connect(self._push)

        self.grid_spin = QSpinBox()
        self.grid_spin.setRange(3, 63)
        self.grid_spin.setSingleStep(2)
        self.grid_spin.setValue(layer["grid"])
        self.grid_spin.valueChanged.connect(self._resize_grid)

        self.symmetry = QComboBox()
        self.symmetry.addItems(list(SYMMETRY_MODES))
        self.symmetry.setCurrentText("4-way")
        self.symmetry.currentTextChanged.connect(
            lambda t: setattr(self.canvas, "symmetry", SYMMETRY_MODES[t]))

        clear_btn = QPushButton("Clear")
        clear_btn.clicked.connect(self._clear)
        invert_btn = QPushButton("Invert")
        invert_btn.clicked.connect(self._invert)

        shift = QHBoxLayout()
        shift.addWidget(QLabel("Move:"))
        for label, dx, dy in (("◀", -1, 0), ("▲", 0, -1), ("▼", 0, 1), ("▶", 1, 0)):
            b = QToolButton()
            b.setText(label)
            b.clicked.connect(lambda _=False, dx=dx, dy=dy: self._shift(dx, dy))
            shift.addWidget(b)
        shift.addStretch(1)

        top = QHBoxLayout()
        top.addWidget(QLabel("Grid:"))
        top.addWidget(self.grid_spin)
        top.addSpacing(12)
        top.addWidget(QLabel("Symmetry:"))
        top.addWidget(self.symmetry)
        top.addStretch(1)
        top.addWidget(clear_btn)
        top.addWidget(invert_btn)

        hint = QLabel("Left-click / drag to draw · right-click to erase · "
                      "the orange square is the exact centre of the screen")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: palette(placeholder-text);")

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                   | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addLayout(shift)
        lay.addWidget(self.canvas, 1)
        lay.addWidget(hint)
        lay.addWidget(buttons)
        self.resize(520, 600)

    def _push(self) -> None:
        self._layer.set("grid", self.canvas.grid)
        self._layer.set("pixels", sorted([list(px) for px in self.canvas.pixels]))
        self._on_change()

    def _resize_grid(self, n: int) -> None:
        if n % 2 == 0:
            n += 1
            self.grid_spin.blockSignals(True)
            self.grid_spin.setValue(n)
            self.grid_spin.blockSignals(False)
        d = (n - self.canvas.grid) // 2
        self.canvas.pixels = {
            (x + d, y + d) for x, y in self.canvas.pixels if 0 <= x + d < n and 0 <= y + d < n
        }
        self.canvas.grid = n
        self.canvas.update()
        self._push()

    def _clear(self) -> None:
        self.canvas.pixels.clear()
        self.canvas.update()
        self._push()

    def _invert(self) -> None:
        n = self.canvas.grid
        self.canvas.pixels = {(x, y) for x in range(n) for y in range(n)} - self.canvas.pixels
        self.canvas.update()
        self._push()

    def _shift(self, dx: int, dy: int) -> None:
        n = self.canvas.grid
        self.canvas.pixels = {
            (x + dx, y + dy) for x, y in self.canvas.pixels
            if 0 <= x + dx < n and 0 <= y + dy < n
        }
        self.canvas.update()
        self._push()

    def reject(self) -> None:
        grid, pixels = self._original
        self._layer.set("grid", grid)
        self._layer.set("pixels", pixels)
        self._on_change()
        super().reject()


# --------------------------------------------------------------------------
# Icons
# --------------------------------------------------------------------------


def app_icon_image(size: int = 256) -> QImage:
    """The application icon: a green crosshair on a dark rounded square."""
    img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(0)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    m = size * 0.06
    bg = QRectF(m, m, size - 2 * m, size - 2 * m)
    grad = QLinearGradient(0, 0, 0, size)
    grad.setColorAt(0, QColor("#2b2f3a"))
    grad.setColorAt(1, QColor("#14161c"))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(grad))
    p.drawRoundedRect(bg, size * 0.2, size * 0.2)
    c = size / 2.0
    t = size * 0.075
    gap = size * 0.1
    length = size * 0.2
    green, outline = QColor("#39ff6a"), QColor("#06120a")
    for col, grow in ((outline, size * 0.025), (green, 0.0)):
        p.setBrush(col)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            if dx:
                x0 = c + dx * gap if dx > 0 else c - gap - length
                r = QRectF(x0 - grow, c - t / 2 - grow, length + 2 * grow, t + 2 * grow)
            else:
                y0 = c + dy * gap if dy > 0 else c - gap - length
                r = QRectF(c - t / 2 - grow, y0 - grow, t + 2 * grow, length + 2 * grow)
            p.drawRect(r)
        p.drawEllipse(QPointF(c, c), t * 0.6 + grow, t * 0.6 + grow)
    p.end()
    return img


def app_icon() -> QIcon:
    icon = QIcon()
    for s in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(QPixmap.fromImage(app_icon_image(s)))
    return icon


def layer_thumbnail(layer: Layer, size: int = 28) -> QIcon:
    """A small icon of one layer (scaled to fit) for the layer list."""
    from .render import render_icon_image

    tmp = Crosshair(layers=[layer.copy()])
    tmp.layers[0].enabled = True
    tmp.layers[0].params["offset_x"] = 0.0
    tmp.layers[0].params["offset_y"] = 0.0
    img = render_icon_image(tmp, size)
    bg = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    bg.fill(QColor("#3a3f4a"))
    p = QPainter(bg)
    p.drawImage(0, 0, img)
    p.end()
    return QIcon(QPixmap.fromImage(bg))
