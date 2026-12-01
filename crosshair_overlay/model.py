"""Data model for crosshairs.

A crosshair is a stack of *layers*. Every layer has a shape type (cross, dot,
circle, box, polygon, chevron, pixel art or image) plus a set of parameters.
The parameter schema for each shape type lives here so the editor can build
its property form automatically and so saved files stay forward compatible:
unknown keys are dropped and missing keys fall back to their defaults.
"""

from __future__ import annotations

import base64
import copy
import json
import zlib
from dataclasses import dataclass, field
from typing import Any

SCHEMA_VERSION = 1
SHARE_PREFIX = "DXH1:"


# --------------------------------------------------------------------------
# Parameter schema
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Param:
    """Describes one editable value of a layer.

    ``kind`` is one of ``float``, ``int``, ``bool``, ``choice``, ``color``,
    ``pixels`` or ``image``. ``length`` marks values measured in screen pixels
    that are multiplied by the crosshair's global scale when rendering.
    """

    key: str
    label: str
    kind: str
    default: Any
    min: float = 0.0
    max: float = 100.0
    step: float = 1.0
    decimals: int = 0
    choices: tuple[str, ...] = ()
    length: bool = False
    group: str = "Shape"
    tooltip: str = ""

    def coerce(self, value: Any) -> Any:
        """Return ``value`` converted to this parameter's type and range."""
        try:
            if self.kind == "float":
                v = float(value)
                return min(max(v, self.min), self.max)
            if self.kind == "int":
                v = int(round(float(value)))
                return int(min(max(v, self.min), self.max))
            if self.kind == "bool":
                return bool(value)
            if self.kind == "choice":
                return value if value in self.choices else self.default
            if self.kind == "color":
                return normalize_color(value)
            if self.kind == "pixels":
                return [[int(x), int(y)] for x, y in value]
            if self.kind == "image":
                return str(value or "")
        except (TypeError, ValueError):
            pass
        return copy.deepcopy(self.default)


def normalize_color(value: Any) -> str:
    """Return a ``#rrggbb`` string, raising ``ValueError`` for garbage."""
    s = str(value).strip().lower()
    if not s.startswith("#"):
        s = "#" + s
    if len(s) == 4:  # #rgb shorthand
        s = "#" + "".join(c * 2 for c in s[1:])
    if len(s) == 9:  # #rrggbbaa -> drop alpha, opacity is a separate param
        s = s[:7]
    if len(s) != 7 or any(c not in "0123456789abcdef" for c in s[1:]):
        raise ValueError(f"not a colour: {value!r}")
    return s


COMMON_PARAMS: tuple[Param, ...] = (
    Param("color", "Colour", "color", "#00ff00", group="Appearance"),
    Param("opacity", "Opacity", "float", 1.0, 0.0, 1.0, 0.05, 2, group="Appearance"),
    Param("outline", "Outline", "bool", True, group="Outline"),
    Param("outline_color", "Outline colour", "color", "#000000", group="Outline"),
    Param("outline_thickness", "Outline width", "float", 1.0, 0.0, 10.0, 0.5, 1,
          length=True, group="Outline"),
    Param("offset_x", "Offset X", "float", 0.0, -300.0, 300.0, 1.0, 0, length=True,
          group="Transform", tooltip="Move this layer away from the centre (pixels)"),
    Param("offset_y", "Offset Y", "float", 0.0, -300.0, 300.0, 1.0, 0, length=True,
          group="Transform"),
    Param("rotation", "Rotation", "float", 0.0, -180.0, 180.0, 1.0, 0, group="Transform",
          tooltip="Degrees. 45 turns a + into an X"),
    Param("dynamic", "Reacts to spread", "bool", True, group="Transform",
          tooltip="Grow with dynamic spread (firing / moving)"),
)


@dataclass(frozen=True)
class LayerType:
    id: str
    label: str
    params: tuple[Param, ...]
    # (param key, multiplier) pairs that grow when the crosshair spreads.
    spread: tuple[tuple[str, float], ...] = ()
    # Whether the common outline parameters apply to this type.
    supports_outline: bool = True


LAYER_TYPES: dict[str, LayerType] = {}


def _register(t: LayerType) -> None:
    LAYER_TYPES[t.id] = t


_register(LayerType(
    "cross", "Cross / lines",
    (
        Param("length", "Arm length", "float", 6.0, 0.0, 200.0, 1.0, 0, length=True),
        Param("thickness", "Thickness", "float", 2.0, 0.5, 50.0, 0.5, 1, length=True),
        Param("gap", "Centre gap", "float", 3.0, -50.0, 200.0, 1.0, 0, length=True,
              tooltip="Distance from the centre to where each arm starts"),
        Param("top", "Top arm", "bool", True),
        Param("bottom", "Bottom arm", "bool", True),
        Param("left", "Left arm", "bool", True),
        Param("right", "Right arm", "bool", True),
        Param("taper", "Taper", "float", 0.0, 0.0, 1.0, 0.05, 2,
              tooltip="0 = straight arms, 1 = arms that narrow to a point"),
    ),
    spread=(("gap", 1.0),),
))

_register(LayerType(
    "dot", "Centre dot",
    (
        Param("size", "Size", "float", 2.0, 0.5, 100.0, 0.5, 1, length=True),
        Param("shape", "Shape", "choice", "square", choices=("square", "circle", "diamond")),
    ),
))

_register(LayerType(
    "circle", "Circle / ring",
    (
        Param("radius", "Radius", "float", 10.0, 0.5, 300.0, 0.5, 1, length=True),
        Param("thickness", "Thickness", "float", 1.5, 0.5, 50.0, 0.5, 1, length=True),
        Param("filled", "Filled", "bool", False),
        Param("segments", "Segments", "int", 0, 0, 24, 1,
              tooltip="0 = solid ring, otherwise split the ring into arcs"),
        Param("segment_gap", "Segment gap (°)", "float", 20.0, 0.0, 180.0, 1.0, 0),
    ),
    spread=(("radius", 1.0),),
))

_register(LayerType(
    "box", "Square / brackets",
    (
        Param("width", "Width", "float", 16.0, 1.0, 400.0, 1.0, 0, length=True),
        Param("height", "Height", "float", 16.0, 1.0, 400.0, 1.0, 0, length=True),
        Param("thickness", "Thickness", "float", 1.0, 0.5, 50.0, 0.5, 1, length=True),
        Param("style", "Style", "choice", "outline", choices=("outline", "corners", "filled")),
        Param("corner_length", "Corner length", "float", 4.0, 1.0, 200.0, 1.0, 0, length=True,
              tooltip="Used by the 'corners' style"),
        Param("corner_radius", "Rounding", "float", 0.0, 0.0, 200.0, 0.5, 1, length=True),
    ),
    spread=(("width", 2.0), ("height", 2.0)),
))

_register(LayerType(
    "polygon", "Polygon / triangle",
    (
        Param("sides", "Sides", "int", 3, 3, 12, 1),
        Param("radius", "Radius", "float", 8.0, 1.0, 300.0, 0.5, 1, length=True),
        Param("thickness", "Thickness", "float", 1.5, 0.5, 50.0, 0.5, 1, length=True),
        Param("filled", "Filled", "bool", False),
    ),
    spread=(("radius", 1.0),),
))

_register(LayerType(
    "chevron", "Chevron / arrow",
    (
        Param("width", "Width", "float", 12.0, 1.0, 300.0, 1.0, 0, length=True),
        Param("height", "Height", "float", 6.0, 0.0, 300.0, 1.0, 0, length=True),
        Param("thickness", "Thickness", "float", 2.0, 0.5, 50.0, 0.5, 1, length=True),
        Param("gap", "Distance from centre", "float", 4.0, -100.0, 300.0, 1.0, 0, length=True),
    ),
    spread=(("gap", 1.0),),
))

_register(LayerType(
    "pixels", "Pixel art (draw your own)",
    (
        Param("grid", "Grid size", "int", 15, 3, 63, 2,
              tooltip="Odd sizes keep a single pixel exactly in the centre"),
        Param("pixel_size", "Pixel size", "float", 1.0, 0.5, 20.0, 0.5, 1, length=True,
              tooltip="How many screen pixels each grid cell covers"),
        Param("pixels", "Pixels", "pixels", []),
    ),
))

_register(LayerType(
    "image", "Image (PNG)",
    (
        Param("image", "Image", "image", ""),
        Param("scale", "Image scale", "float", 1.0, 0.05, 10.0, 0.05, 2),
    ),
    supports_outline=False,
))


def layer_params(type_id: str) -> tuple[Param, ...]:
    """All parameters (common first, then shape specific) for ``type_id``."""
    t = LAYER_TYPES[type_id]
    common = COMMON_PARAMS
    if not t.supports_outline:
        common = tuple(p for p in common if p.group != "Outline")
    return common + t.params


def param_map(type_id: str) -> dict[str, Param]:
    return {p.key: p for p in layer_params(type_id)}


# --------------------------------------------------------------------------
# Layers and crosshairs
# --------------------------------------------------------------------------


@dataclass
class Layer:
    type: str
    name: str = ""
    enabled: bool = True
    params: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.type not in LAYER_TYPES:
            raise ValueError(f"unknown layer type: {self.type!r}")
        if not self.name:
            self.name = LAYER_TYPES[self.type].label.split(" (")[0]
        merged: dict[str, Any] = {}
        for p in layer_params(self.type):
            if p.key in self.params:
                merged[p.key] = p.coerce(self.params[p.key])
            else:
                merged[p.key] = copy.deepcopy(p.default)
        if self.type == "pixels" and merged["grid"] % 2 == 0:
            merged["grid"] += 1
        self.params = merged

    def __getitem__(self, key: str) -> Any:
        return self.params[key]

    def set(self, key: str, value: Any) -> None:
        p = param_map(self.type)[key]
        self.params[key] = p.coerce(value)
        if key == "grid" and self.params["grid"] % 2 == 0:
            self.params["grid"] += 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.type,
            "name": self.name,
            "enabled": self.enabled,
            "params": copy.deepcopy(self.params),
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Layer":
        return cls(
            type=str(d["type"]),
            name=str(d.get("name", "")),
            enabled=bool(d.get("enabled", True)),
            params=dict(d.get("params", {})),
        )

    def copy(self) -> "Layer":
        return Layer.from_dict(self.to_dict())


@dataclass
class Crosshair:
    name: str = "Untitled"
    layers: list[Layer] = field(default_factory=list)
    scale: float = 1.0
    opacity: float = 1.0
    antialias: bool = True
    pixel_snap: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": SCHEMA_VERSION,
            "name": self.name,
            "scale": self.scale,
            "opacity": self.opacity,
            "antialias": self.antialias,
            "pixel_snap": self.pixel_snap,
            "layers": [layer.to_dict() for layer in self.layers],
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Crosshair":
        layers = []
        for ld in d.get("layers", []):
            try:
                layers.append(Layer.from_dict(ld))
            except (KeyError, ValueError, TypeError):
                continue  # skip layers from a newer version we do not understand
        return cls(
            name=str(d.get("name", "Untitled")),
            layers=layers,
            scale=min(max(float(d.get("scale", 1.0)), 0.1), 10.0),
            opacity=min(max(float(d.get("opacity", 1.0)), 0.0), 1.0),
            antialias=bool(d.get("antialias", True)),
            pixel_snap=bool(d.get("pixel_snap", True)),
        )

    def copy(self) -> "Crosshair":
        return Crosshair.from_dict(self.to_dict())

    # -- share codes ------------------------------------------------------

    def to_share_code(self) -> str:
        """Compact text code that can be pasted into chat and imported."""
        raw = json.dumps(self.to_dict(), separators=(",", ":")).encode("utf-8")
        packed = base64.urlsafe_b64encode(zlib.compress(raw, 9)).decode("ascii")
        return SHARE_PREFIX + packed.rstrip("=")

    @classmethod
    def from_share_code(cls, code: str) -> "Crosshair":
        code = "".join(code.split())  # tolerate line breaks / spaces
        if not code.startswith(SHARE_PREFIX):
            raise ValueError("Not a crosshair code (it should start with %s)" % SHARE_PREFIX)
        body = code[len(SHARE_PREFIX):]
        body += "=" * (-len(body) % 4)
        try:
            raw = zlib.decompress(base64.urlsafe_b64decode(body.encode("ascii")))
            data = json.loads(raw.decode("utf-8"))
        except Exception as exc:  # noqa: BLE001 - any decode failure means a bad code
            raise ValueError("The crosshair code is damaged or incomplete") from exc
        if not isinstance(data, dict):
            raise ValueError("The crosshair code is damaged or incomplete")
        return cls.from_dict(data)


# --------------------------------------------------------------------------
# Pixel art helpers
# --------------------------------------------------------------------------


def pixels_from_ascii(rows: list[str]) -> tuple[int, list[list[int]]]:
    """Turn ASCII art (``#`` = on) into ``(grid, pixels)``.

    The art is centred in the smallest odd square grid that fits it.
    """
    h = len(rows)
    w = max((len(r) for r in rows), default=0)
    grid = max(w, h, 3)
    if grid % 2 == 0:
        grid += 1
    ox = (grid - w) // 2
    oy = (grid - h) // 2
    pixels = [
        [x + ox, y + oy]
        for y, row in enumerate(rows)
        for x, ch in enumerate(row)
        if ch not in " .-_"
    ]
    return grid, pixels
