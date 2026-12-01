"""Turns a :class:`~crosshair_overlay.model.Crosshair` into pixels.

Everything is drawn around an *origin* that sits on the centre of a pixel.
With "pixel snap" on, rectangles (cross arms, square dots, boxes, pixel art)
are aligned to whole pixels so 1 px lines stay razor sharp and arms are
mirrored exactly around the centre pixel.
"""

from __future__ import annotations

import base64
import math
from functools import lru_cache
from typing import Any

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QImage,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPolygonF,
    QTransform,
)

from .model import LAYER_TYPES, Crosshair, Layer, layer_params

_EPS = 1e-6


# --------------------------------------------------------------------------
# Pixel snapping
# --------------------------------------------------------------------------


def _round_away(x: float) -> float:
    """Round to the nearest integer, ties away from zero."""
    return math.copysign(math.floor(abs(x) + 0.5), x)


def snap_span(a: float, b: float) -> tuple[float, float]:
    """Snap the 1-D span ``[a, b]`` (relative to a pixel-centre origin).

    The result has a whole-pixel width and edges on pixel boundaries
    (half-integers relative to the origin). Ties are resolved away from the
    origin so that mirrored spans stay mirrored.
    """
    if b < a:
        a, b = b, a
    w = max(1, math.floor((b - a) + 0.5))
    c = (a + b) / 2.0
    if w % 2:  # odd width: centred on a pixel centre (an integer)
        cs = _round_away(c)
    else:  # even width: centred on a pixel edge (a half-integer)
        if abs(c - round(c)) < _EPS and c < 0:
            cs = round(c) - 0.5
        else:
            cs = math.floor(c + _EPS) + 0.5
    return cs - w / 2.0, cs + w / 2.0


def _add_rect(path: QPainterPath, x0: float, y0: float, x1: float, y1: float, snap: bool) -> None:
    if snap:
        x0, x1 = snap_span(x0, x1)
        y0, y1 = snap_span(y0, y1)
    if x1 - x0 <= 0 or y1 - y0 <= 0:
        return
    path.addRect(QRectF(x0, y0, x1 - x0, y1 - y0))


def _is_quarter_turn(deg: float) -> bool:
    r = deg % 90.0
    return r < _EPS or 90.0 - r < _EPS


def _stroke(path: QPainterPath, width: float, join=Qt.PenJoinStyle.MiterJoin,
            cap=Qt.PenCapStyle.FlatCap) -> QPainterPath:
    s = QPainterPathStroker()
    s.setWidth(max(width, 0.01))
    s.setJoinStyle(join)
    s.setCapStyle(cap)
    s.setMiterLimit(4.0)
    out = s.createStroke(path)
    out.setFillRule(Qt.FillRule.WindingFill)
    return out


def _new_path() -> QPainterPath:
    p = QPainterPath()
    p.setFillRule(Qt.FillRule.WindingFill)
    return p


# --------------------------------------------------------------------------
# Shape builders. Each returns a fill path centred on (0, 0).
# --------------------------------------------------------------------------


def _build_cross(v: dict[str, Any], snap: bool) -> QPainterPath:
    path = _new_path()
    length, t, gap, taper = v["length"], v["thickness"], v["gap"], v["taper"]
    if length <= 0:
        return path
    if snap:
        t = max(1.0, float(_round_away(t)))
    arms = [("right", 0), ("bottom", 90), ("left", 180), ("top", 270)]
    if taper <= 0:
        h = t / 2.0
        boxes = {
            "right": (gap, -h, gap + length, h),
            "left": (-gap - length, -h, -gap, h),
            "bottom": (-h, gap, h, gap + length),
            "top": (-h, -gap - length, h, -gap),
        }
        for name, _ in arms:
            if v[name]:
                _add_rect(path, *boxes[name], snap)
        return path
    # Tapered arms: build the right arm once and rotate it so every arm has
    # the same winding direction (keeps overlaps filled).
    end_t = t * (1.0 - taper)
    arm = QPolygonF([
        QPointF(gap, -t / 2.0),
        QPointF(gap + length, -end_t / 2.0),
        QPointF(gap + length, end_t / 2.0),
        QPointF(gap, t / 2.0),
    ])
    for name, angle in arms:
        if v[name]:
            path.addPolygon(QTransform().rotate(angle).map(arm))
            path.closeSubpath()
    return path


def _build_dot(v: dict[str, Any], snap: bool) -> QPainterPath:
    path = _new_path()
    s = v["size"]
    shape = v["shape"]
    if shape == "square":
        _add_rect(path, -s / 2.0, -s / 2.0, s / 2.0, s / 2.0, snap)
    elif shape == "circle":
        path.addEllipse(QPointF(0, 0), s / 2.0, s / 2.0)
    else:  # diamond
        r = s / 2.0
        path.addPolygon(QPolygonF([QPointF(0, -r), QPointF(r, 0), QPointF(0, r), QPointF(-r, 0)]))
        path.closeSubpath()
    return path


def _build_circle(v: dict[str, Any], snap: bool) -> QPainterPath:
    r, t = max(v["radius"], 0.0), v["thickness"]
    if v["filled"]:
        path = _new_path()
        if r > 0:
            path.addEllipse(QPointF(0, 0), r, r)
        return path
    if r <= 0:
        return _new_path()
    rect = QRectF(-r, -r, 2 * r, 2 * r)
    arcs = QPainterPath()
    n = v["segments"]
    if n <= 0:
        arcs.addEllipse(rect)
    else:
        step = 360.0 / n
        span = max(step - v["segment_gap"], 0.5)
        for i in range(n):
            start = 90.0 + i * step - span / 2.0
            arcs.arcMoveTo(rect, start)
            arcs.arcTo(rect, start, span)
    return _stroke(arcs, t)


def _build_box(v: dict[str, Any], snap: bool) -> QPainterPath:
    path = _new_path()
    w, h, t = max(v["width"], 1.0), max(v["height"], 1.0), v["thickness"]
    style, radius = v["style"], v["corner_radius"]
    if radius > 0 and style != "corners":
        rr = _new_path()
        rr.addRoundedRect(QRectF(-w / 2.0, -h / 2.0, w, h), radius, radius)
        return rr if style == "filled" else _stroke(rr, t)
    x0, x1 = (snap_span(-w / 2.0, w / 2.0) if snap else (-w / 2.0, w / 2.0))
    y0, y1 = (snap_span(-h / 2.0, h / 2.0) if snap else (-h / 2.0, h / 2.0))
    if snap:
        t = max(1.0, float(_round_away(t)))
    t = min(t, (x1 - x0) / 2.0, (y1 - y0) / 2.0) if style != "filled" else t
    if style == "filled":
        path.addRect(QRectF(x0, y0, x1 - x0, y1 - y0))
        return path
    if style == "outline":
        rects = [
            (x0, y0, x1, y0 + t),  # top
            (x0, y1 - t, x1, y1),  # bottom
            (x0, y0 + t, x0 + t, y1 - t),  # left
            (x1 - t, y0 + t, x1, y1 - t),  # right
        ]
    else:  # corners / brackets
        c = v["corner_length"]
        if snap:
            c = max(1.0, float(_round_away(c)))
        cx = min(c, (x1 - x0) / 2.0)
        cy = min(c, (y1 - y0) / 2.0)
        rects = [
            (x0, y0, x0 + cx, y0 + t), (x0, y0 + t, x0 + t, y0 + cy),  # top-left
            (x1 - cx, y0, x1, y0 + t), (x1 - t, y0 + t, x1, y0 + cy),  # top-right
            (x0, y1 - t, x0 + cx, y1), (x0, y1 - cy, x0 + t, y1 - t),  # bottom-left
            (x1 - cx, y1 - t, x1, y1), (x1 - t, y1 - cy, x1, y1 - t),  # bottom-right
        ]
    for x_a, y_a, x_b, y_b in rects:
        if x_b - x_a > 0 and y_b - y_a > 0:
            path.addRect(QRectF(x_a, y_a, x_b - x_a, y_b - y_a))
    return path


def _build_polygon(v: dict[str, Any], snap: bool) -> QPainterPath:
    n, r = v["sides"], max(v["radius"], 0.5)
    pts = [
        QPointF(r * math.cos(math.radians(-90 + i * 360.0 / n)),
                r * math.sin(math.radians(-90 + i * 360.0 / n)))
        for i in range(n)
    ]
    poly = _new_path()
    poly.addPolygon(QPolygonF(pts))
    poly.closeSubpath()
    return poly if v["filled"] else _stroke(poly, v["thickness"])


def _build_chevron(v: dict[str, Any], snap: bool) -> QPainterPath:
    w, h, g = v["width"], v["height"], v["gap"]
    line = QPainterPath()
    line.moveTo(-w / 2.0, g + h)
    line.lineTo(0, g)
    line.lineTo(w / 2.0, g + h)
    return _stroke(line, v["thickness"])


def _build_pixels(v: dict[str, Any], snap: bool) -> QPainterPath:
    path = _new_path()
    n, p = v["grid"], v["pixel_size"]
    if snap:
        p = max(1.0, float(_round_away(p)))
        left, _ = snap_span(-n * p / 2.0, n * p / 2.0)
        top = left
    else:
        left = top = -n * p / 2.0
    for x, y in v["pixels"]:
        if 0 <= x < n and 0 <= y < n:
            path.addRect(QRectF(left + x * p, top + y * p, p, p))
    return path


_BUILDERS = {
    "cross": _build_cross,
    "dot": _build_dot,
    "circle": _build_circle,
    "box": _build_box,
    "polygon": _build_polygon,
    "chevron": _build_chevron,
    "pixels": _build_pixels,
}


# --------------------------------------------------------------------------
# Layer resolution
# --------------------------------------------------------------------------


def resolved_params(layer: Layer, scale: float, spread: float) -> dict[str, Any]:
    """Layer parameters with dynamic spread and global scale applied."""
    vals = dict(layer.params)
    if spread and vals.get("dynamic", True):
        for key, mult in LAYER_TYPES[layer.type].spread:
            vals[key] = vals[key] + spread * mult
    for p in layer_params(layer.type):
        if p.length:
            vals[p.key] = vals[p.key] * scale
    return vals


@lru_cache(maxsize=32)
def decode_image(data: str) -> QImage:
    """Decode a base64 PNG (as stored in image layers)."""
    img = QImage()
    if data:
        try:
            img.loadFromData(QByteArray(base64.b64decode(data)))
        except (ValueError, TypeError):
            return QImage()
    return img.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied) if not img.isNull() else img


class _Resolved:
    """A layer reduced to drawable geometry."""

    __slots__ = ("layer", "v", "snap", "transform", "path", "outline", "image", "image_rect")

    def __init__(self, layer: Layer, xh: Crosshair, spread: float):
        self.layer = layer
        self.v = v = resolved_params(layer, xh.scale, spread)
        rot = v["rotation"]
        self.snap = xh.pixel_snap and _is_quarter_turn(rot)
        ox, oy = v["offset_x"], v["offset_y"]
        if xh.pixel_snap:
            ox, oy = float(_round_away(ox)), float(_round_away(oy))
        self.transform = QTransform().translate(ox, oy).rotate(rot)
        self.path: QPainterPath | None = None
        self.outline: QPainterPath | None = None
        self.image: QImage | None = None
        self.image_rect = QRectF()

        if layer.type == "image":
            img = decode_image(v["image"])
            if not img.isNull():
                s = v["scale"] * xh.scale
                w, h = img.width() * s, img.height() * s
                x0, x1, y0, y1 = -w / 2.0, w / 2.0, -h / 2.0, h / 2.0
                if self.snap:
                    x0, x1 = snap_span(x0, x1)
                    y0, y1 = snap_span(y0, y1)
                self.image = img
                self.image_rect = QRectF(x0, y0, x1 - x0, y1 - y0)
            return

        self.path = _BUILDERS[layer.type](v, self.snap)
        if self.path.isEmpty():
            self.path = None
            return
        ow = v.get("outline_thickness", 0.0)
        if v.get("outline") and ow > 0:
            if self.snap:
                ow = max(1.0, float(_round_away(ow)))
            self.outline = _stroke(self.path, 2.0 * ow)

    def bounds(self) -> QRectF:
        """Bounding box relative to the origin (after offset/rotation)."""
        if self.image is not None:
            return self.transform.mapRect(self.image_rect)
        if self.path is None:
            return QRectF()
        r = self.path.boundingRect()
        if self.outline is not None:
            r = r.united(self.outline.boundingRect())
        return self.transform.mapRect(r)


def _resolve(xh: Crosshair, spread: float) -> list[_Resolved]:
    return [_Resolved(layer, xh, spread) for layer in xh.layers if layer.enabled]


# --------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------


def crosshair_bounds(xh: Crosshair, spread: float = 0.0) -> QRectF:
    """Bounding rectangle of the drawn crosshair, relative to the origin."""
    r = QRectF()
    for item in _resolve(xh, spread):
        b = item.bounds()
        if not b.isEmpty():
            r = b if r.isEmpty() else r.united(b)
    return r


def crosshair_extent(xh: Crosshair, spread: float = 0.0) -> float:
    """Largest distance (in pixels) the crosshair reaches from its centre."""
    r = crosshair_bounds(xh, spread)
    if r.isEmpty():
        return 0.0
    return max(abs(r.left()), abs(r.right()), abs(r.top()), abs(r.bottom()))


def default_origin(width: int, height: int) -> QPointF:
    """Centre of the middle pixel of a ``width`` x ``height`` image."""
    return QPointF(width // 2 + 0.5, height // 2 + 0.5)


def paint_crosshair(target: QImage, xh: Crosshair, origin: QPointF, spread: float = 0.0) -> None:
    """Draw ``xh`` onto ``target`` (ARGB32 premultiplied) around ``origin``."""
    items = _resolve(xh, spread)
    if not items:
        return
    painter = QPainter(target)
    try:
        for item in items:
            _paint_item(painter, target, item, xh, origin)
    finally:
        painter.end()


def _paint_item(painter: QPainter, target: QImage, item: _Resolved, xh: Crosshair, origin: QPointF) -> None:
    v = item.v
    opacity = max(0.0, min(1.0, v["opacity"]))
    if opacity <= 0:
        return
    xf = item.transform * QTransform.fromTranslate(origin.x(), origin.y())

    if item.image is not None:
        painter.save()
        painter.setOpacity(opacity)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, xh.antialias)
        painter.setTransform(xf)
        painter.drawImage(item.image_rect, item.image)
        painter.restore()
        return
    if item.path is None:
        return

    color = QColor(v["color"])
    outline_color = QColor(v.get("outline_color", "#000000"))

    if item.outline is not None and opacity < 1.0:
        # Draw outline + fill at full strength into a scratch buffer first so
        # the outline does not show through a translucent fill.
        buf = QImage(target.size(), QImage.Format.Format_ARGB32_Premultiplied)
        buf.fill(0)
        bp = QPainter(buf)
        bp.setRenderHint(QPainter.RenderHint.Antialiasing, xh.antialias)
        bp.setTransform(xf)
        bp.fillPath(item.outline, outline_color)
        bp.fillPath(item.path, color)
        bp.end()
        painter.save()
        painter.setOpacity(opacity)
        painter.drawImage(0, 0, buf)
        painter.restore()
        return

    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, xh.antialias)
    painter.setOpacity(opacity)
    painter.setTransform(xf)
    if item.outline is not None:
        painter.fillPath(item.outline, outline_color)
    painter.fillPath(item.path, color)
    painter.restore()


def render_image(
    xh: Crosshair,
    width: int,
    height: int,
    spread: float = 0.0,
    origin: QPointF | None = None,
    background: QColor | None = None,
) -> QImage:
    """Render ``xh`` into a new image. Global opacity is applied."""
    width, height = max(1, int(width)), max(1, int(height))
    origin = origin if origin is not None else default_origin(width, height)
    canvas = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    canvas.fill(0)
    paint_crosshair(canvas, xh, origin, spread)

    global_opacity = max(0.0, min(1.0, xh.opacity))
    if background is None and global_opacity >= 1.0:
        return canvas
    out = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(background if background is not None else QColor(0, 0, 0, 0))
    p = QPainter(out)
    p.setOpacity(global_opacity)
    p.drawImage(0, 0, canvas)
    p.end()
    return out


def render_icon_image(xh: Crosshair, size: int = 64) -> QImage:
    """Render a crosshair scaled to fit a square icon of ``size`` pixels."""
    extent = crosshair_extent(xh)
    if extent <= 0:
        return render_image(xh, size, size)
    icon_xh = xh.copy()
    icon_xh.scale = max(0.1, min(10.0, xh.scale * (size / 2.0 - 2) / extent))
    icon_xh.antialias = True
    return render_image(icon_xh, size, size)
