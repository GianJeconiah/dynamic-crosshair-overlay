import pytest

from crosshair_overlay.model import (
    LAYER_TYPES,
    Crosshair,
    Layer,
    layer_params,
    normalize_color,
    pixels_from_ascii,
)
from crosshair_overlay.presets import builtin_presets


def test_layer_fills_defaults_and_coerces():
    layer = Layer("cross", params={"length": "12", "gap": 9999, "color": "F00", "bogus": 1})
    assert layer["length"] == 12.0
    assert layer["gap"] == 200.0  # clamped to max
    assert layer["color"] == "#ff0000"
    assert "bogus" not in layer.params
    assert layer["thickness"] == 2.0  # default


def test_every_type_has_complete_defaults():
    for type_id in LAYER_TYPES:
        layer = Layer(type_id)
        assert set(layer.params) == {p.key for p in layer_params(type_id)}


def test_unknown_layer_type_rejected():
    with pytest.raises(ValueError):
        Layer("spaceship")


def test_pixel_grid_is_always_odd():
    layer = Layer("pixels", params={"grid": 10})
    assert layer["grid"] == 11
    layer.set("grid", 20)
    assert layer["grid"] == 21


def test_crosshair_round_trip():
    for xh in builtin_presets():
        again = Crosshair.from_dict(xh.to_dict())
        assert again.to_dict() == xh.to_dict()


def test_from_dict_skips_unknown_layers():
    d = Crosshair(layers=[Layer("dot")]).to_dict()
    d["layers"].append({"type": "from-the-future", "params": {}})
    xh = Crosshair.from_dict(d)
    assert [layer.type for layer in xh.layers] == ["dot"]


def test_share_code_round_trip():
    xh = builtin_presets()[-1]
    code = xh.to_share_code()
    assert code.startswith("DXH1:")
    # Pasting through chat apps can add line breaks / spaces.
    mangled = code[:20] + "\n  " + code[20:]
    assert Crosshair.from_share_code(mangled).to_dict() == xh.to_dict()


@pytest.mark.parametrize("bad", ["", "hello", "DXH1:", "DXH1:not-base64!!", "DXH1:AAAA"])
def test_bad_share_codes(bad):
    with pytest.raises(ValueError):
        Crosshair.from_share_code(bad)


def test_normalize_color():
    assert normalize_color("#ABC") == "#aabbcc"
    assert normalize_color("00ff00") == "#00ff00"
    assert normalize_color("#11223344") == "#112233"
    with pytest.raises(ValueError):
        normalize_color("green")


def test_pixels_from_ascii_centres_art():
    grid, pixels = pixels_from_ascii(["#"])
    assert grid == 3
    assert pixels == [[1, 1]]
    grid, pixels = pixels_from_ascii(["##"])
    assert grid == 3 and sorted(pixels) == [[0, 1], [1, 1]]


def test_preset_names_unique():
    names = [p.name for p in builtin_presets()]
    assert len(names) == len(set(names))
