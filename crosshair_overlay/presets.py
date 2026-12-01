"""Built-in crosshair presets. Users can copy and change any of them."""

from __future__ import annotations

from .model import Crosshair, Layer, pixels_from_ascii


def _xh(name: str, *layers: Layer, **kw) -> Crosshair:
    return Crosshair(name=name, layers=list(layers), **kw)


def _pixel_layer(name: str, art: list[str], color: str, **params) -> Layer:
    grid, pixels = pixels_from_ascii(art)
    return Layer("pixels", name=name, params={"grid": grid, "pixels": pixels, "color": color, **params})


_HEART = [
    ".##...##.",
    "####.####",
    "#########",
    "#########",
    ".#######.",
    "..#####..",
    "...###...",
    "....#....",
]

_PLUS_FRAME = [
    "...###...",
    "...#.#...",
    "...#.#...",
    "####.####",
    "#.......#",
    "####.####",
    "...#.#...",
    "...#.#...",
    "...###...",
]


def builtin_presets() -> list[Crosshair]:
    return [
        _xh("Classic Green",
            Layer("cross", params={"length": 6, "thickness": 2, "gap": 3, "color": "#00ff00"})),
        _xh("Cross + Dot",
            Layer("cross", params={"length": 5, "thickness": 1, "gap": 3, "color": "#00ffff"}),
            Layer("dot", params={"size": 1, "color": "#00ffff"})),
        _xh("Simple Dot",
            Layer("dot", params={"size": 4, "shape": "circle", "color": "#ff2d55"})),
        _xh("T-Shape",
            Layer("cross", params={"length": 7, "thickness": 2, "gap": 2, "top": False,
                                   "color": "#ffff00"})),
        _xh("X Cross",
            Layer("cross", params={"length": 7, "thickness": 2, "gap": 3, "rotation": 45,
                                   "color": "#ffffff"})),
        _xh("Circle Dot",
            Layer("circle", params={"radius": 12, "thickness": 1.5, "color": "#00ff88"}),
            Layer("dot", params={"size": 3, "shape": "circle", "color": "#00ff88"})),
        _xh("Segmented Ring",
            Layer("circle", params={"radius": 14, "thickness": 2, "segments": 4,
                                    "segment_gap": 40, "rotation": 45, "color": "#ff9f0a"}),
            Layer("dot", params={"size": 2, "color": "#ff9f0a"})),
        _xh("Chevron",
            Layer("chevron", params={"width": 14, "height": 7, "thickness": 2, "gap": 2,
                                     "color": "#ff3b30"})),
        _xh("Brackets",
            Layer("box", params={"width": 24, "height": 24, "thickness": 2, "style": "corners",
                                 "corner_length": 6, "color": "#5ac8fa"}),
            Layer("dot", params={"size": 2, "color": "#5ac8fa"})),
        _xh("Triangle",
            Layer("polygon", params={"sides": 3, "radius": 9, "thickness": 1.5,
                                     "color": "#bf5af2"}),
            Layer("dot", params={"size": 2, "color": "#bf5af2"})),
        _xh("Sniper",
            Layer("cross", params={"length": 40, "thickness": 1, "gap": 8, "outline": False,
                                   "color": "#000000", "taper": 0.0}),
            Layer("circle", params={"radius": 48, "thickness": 1, "outline": False,
                                    "color": "#000000", "dynamic": False}),
            Layer("dot", params={"size": 2, "color": "#ff0000", "outline": False})),
        _xh("Dynamic Spread",
            Layer("cross", params={"length": 6, "thickness": 2, "gap": 4, "color": "#00ff00"}),
            Layer("circle", params={"radius": 16, "thickness": 1, "segments": 4,
                                    "segment_gap": 50, "rotation": 45, "color": "#00ff00",
                                    "opacity": 0.6})),
        _xh("Pixel Heart",
            _pixel_layer("Heart", _HEART, "#ff4d8d")),
        _xh("Pixel Frame",
            _pixel_layer("Frame", _PLUS_FRAME, "#ffffff", outline_color="#000000")),
    ]


DEFAULT_PRESET = "Classic Green"


def default_crosshair() -> Crosshair:
    for xh in builtin_presets():
        if xh.name == DEFAULT_PRESET:
            return xh
    return builtin_presets()[0]
