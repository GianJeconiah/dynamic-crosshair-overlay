import base64

import pytest
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRect
from PySide6.QtGui import QColor, QImage

from crosshair_overlay.model import LAYER_TYPES, Crosshair, Layer
from crosshair_overlay.overlay import compute_geometry
from crosshair_overlay.presets import builtin_presets
from crosshair_overlay.render import crosshair_bounds, render_image, snap_span

SIZE = 41
C = SIZE // 2  # index of the centre pixel


def alpha(img: QImage, x: int, y: int) -> int:
    return img.pixelColor(x, y).alpha()


def rgb(img: QImage, x: int, y: int) -> tuple[int, int, int]:
    c = img.pixelColor(x, y)
    return c.red(), c.green(), c.blue()


def opaque_pixels(img: QImage) -> set[tuple[int, int]]:
    return {(x, y) for y in range(img.height()) for x in range(img.width()) if alpha(img, x, y) > 0}


@pytest.fixture(autouse=True)
def _app(qapp):
    yield


@pytest.mark.parametrize("a,b,expected", [
    (-0.5, 0.5, (-0.5, 0.5)),   # 1 px centred on the origin pixel
    (-1.5, 1.5, (-1.5, 1.5)),   # 3 px
    (-1.0, 1.0, (-0.5, 1.5)),   # 2 px cannot be centred: biased right/down
    (3.0, 9.0, (3.5, 9.5)),     # arm to the right ...
    (-9.0, -3.0, (-9.5, -3.5)), # ... mirrors exactly to the left
    (3.0, 8.0, (3.5, 8.5)),
    (-8.0, -3.0, (-8.5, -3.5)),
])
def test_snap_span(a, b, expected):
    assert snap_span(a, b) == expected


def test_classic_cross_pixels():
    xh = Crosshair(layers=[Layer("cross", params={
        "length": 6, "thickness": 2, "gap": 3, "color": "#00ff00",
        "outline": True, "outline_thickness": 1})])
    img = render_image(xh, SIZE, SIZE)
    assert alpha(img, C, C) == 0  # gap in the middle
    for x in (C + 4, C + 9, C - 4, C - 9):  # arms are mirrored around the centre
        assert rgb(img, x, C) == (0, 255, 0), x
    for x in (C + 3, C + 10, C - 3, C - 10):  # 1 px black outline
        assert rgb(img, x, C) == (0, 0, 0) and alpha(img, x, C) == 255, x
    for x in (C + 2, C + 11, C - 2, C - 11):
        assert alpha(img, x, C) == 0, x
    # vertical arms
    assert rgb(img, C, C + 4) == (0, 255, 0)
    assert rgb(img, C, C - 4) == (0, 255, 0)


@pytest.mark.parametrize("thickness", [1, 3, 5])
def test_odd_thickness_cross_is_perfectly_symmetric(thickness):
    xh = Crosshair(layers=[Layer("cross", params={
        "length": 7, "thickness": thickness, "gap": 2})])
    img = render_image(xh, SIZE, SIZE)
    px = opaque_pixels(img)
    assert px
    assert px == {(2 * C - x, y) for x, y in px}
    assert px == {(x, 2 * C - y) for x, y in px}
    assert px == {(y, x) for x, y in px}


def test_disabled_arms_and_layers():
    xh = Crosshair(layers=[Layer("cross", params={"top": False, "outline": False})])
    img = render_image(xh, SIZE, SIZE)
    assert alpha(img, C, C - 5) == 0
    assert alpha(img, C, C + 5) > 0
    xh.layers[0].enabled = False
    assert not opaque_pixels(render_image(xh, SIZE, SIZE))


def test_spread_moves_dynamic_layers_only():
    xh = Crosshair(layers=[Layer("cross", params={
        "length": 4, "thickness": 1, "gap": 2, "outline": False})])
    base = render_image(xh, SIZE, SIZE)
    spread = render_image(xh, SIZE, SIZE, spread=5)
    assert alpha(base, C + 3, C) > 0 and alpha(spread, C + 3, C) == 0
    assert alpha(spread, C + 8, C) > 0
    xh.layers[0].set("dynamic", False)
    assert render_image(xh, SIZE, SIZE, spread=5) == base


def test_global_scale():
    xh = Crosshair(layers=[Layer("dot", params={"size": 2, "outline": False, "shape": "square"})])
    assert len(opaque_pixels(render_image(xh, SIZE, SIZE))) == 4
    xh.scale = 2.0
    assert len(opaque_pixels(render_image(xh, SIZE, SIZE))) == 16


def test_translucent_layer_hides_its_outline():
    xh = Crosshair(layers=[Layer("dot", params={
        "size": 5, "shape": "square", "color": "#00ff00", "opacity": 0.5,
        "outline": True, "outline_color": "#ff0000"})])
    img = render_image(xh, SIZE, SIZE)
    c = img.pixelColor(C, C)
    assert 120 <= c.alpha() <= 135
    assert (c.red(), c.green()) == (0, 255)  # no red outline showing through


def test_global_opacity():
    xh = Crosshair(layers=[Layer("dot", params={"size": 3, "outline": False})], opacity=0.5)
    assert 120 <= alpha(render_image(xh, SIZE, SIZE), C, C) <= 135


def test_offset_and_rotation():
    xh = Crosshair(layers=[Layer("dot", params={"size": 1, "outline": False,
                                                 "offset_x": 5, "offset_y": -3})])
    assert opaque_pixels(render_image(xh, SIZE, SIZE)) == {(C + 5, C - 3)}
    plus = Crosshair(layers=[Layer("cross", params={"length": 6, "thickness": 1, "gap": 2,
                                                    "outline": False})])
    x_shape = plus.copy()
    x_shape.layers[0].set("rotation", 45)
    img = render_image(x_shape, SIZE, SIZE)
    assert alpha(img, C + 5, C + 5) > 0 and alpha(img, C + 6, C) == 0


def test_pixel_art_layer():
    xh = Crosshair(layers=[Layer("pixels", params={
        "grid": 5, "pixels": [[2, 2], [0, 0], [4, 4]], "outline": False})])
    assert opaque_pixels(render_image(xh, SIZE, SIZE)) == {(C, C), (C - 2, C - 2), (C + 2, C + 2)}


def _png_b64(img: QImage) -> str:
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    buf.close()
    return base64.b64encode(bytes(ba)).decode()


def test_image_layer():
    src = QImage(3, 3, QImage.Format.Format_ARGB32)
    src.fill(QColor("#ff0000"))
    xh = Crosshair(layers=[Layer("image", params={"image": _png_b64(src)})])
    px = opaque_pixels(render_image(xh, SIZE, SIZE))
    assert px == {(x, y) for x in range(C - 1, C + 2) for y in range(C - 1, C + 2)}


@pytest.mark.parametrize("type_id", list(LAYER_TYPES))
def test_every_layer_type_renders_within_bounds(type_id):
    params = {"pixels": [[7, 7], [6, 7]]} if type_id == "pixels" else {}
    xh = Crosshair(layers=[Layer(type_id, params=params)])
    if type_id == "image":
        assert not opaque_pixels(render_image(xh, SIZE, SIZE))  # no image loaded yet
        return
    _check_bounds(xh)


@pytest.mark.parametrize("xh", builtin_presets(), ids=lambda x: x.name)
def test_presets_render_within_bounds(xh):
    _check_bounds(xh)
    _check_bounds(xh, spread=8)


def _check_bounds(xh, spread=0.0):
    size = 161
    img = render_image(xh, size, size, spread)
    px = opaque_pixels(img)
    assert px, "nothing was drawn"
    b = crosshair_bounds(xh, spread).translated(size // 2 + 0.5, size // 2 + 0.5)
    for x, y in px:
        assert b.left() - 1 <= x and x + 1 <= b.right() + 1, (x, y, b)
        assert b.top() - 1 <= y and y + 1 <= b.bottom() + 1, (x, y, b)


@pytest.mark.parametrize("w,h,dpr", [
    (1920, 1080, 1.0), (1280, 720, 1.5), (1536, 864, 1.25), (1280, 800, 2.0),
    (2560, 1440, 1.0), (1707, 960, 1.5),
])
@pytest.mark.parametrize("offset", [(0, 0), (3, -7)])
def test_overlay_geometry_hits_the_centre_pixel(w, h, dpr, offset):
    screen = QRect(100, 50, w, h)
    geo = compute_geometry(screen, dpr, extent=20, offset_x=offset[0], offset_y=offset[1])
    # Window top-left must land on a whole physical pixel ...
    phys_left = (geo.window.x() - screen.x()) * dpr
    phys_top = (geo.window.y() - screen.y()) * dpr
    assert abs(phys_left - round(phys_left)) < 1e-6
    assert abs(phys_top - round(phys_top)) < 1e-6
    # ... and the crosshair origin must be the centre of the screen's middle pixel.
    assert phys_left + geo.origin.x() == round(w * dpr) // 2 + offset[0] + 0.5
    assert phys_top + geo.origin.y() == round(h * dpr) // 2 + offset[1] + 0.5
    # The whole crosshair fits inside the window image.
    assert geo.origin.x() - 20 >= 0 and geo.origin.x() + 20 <= geo.image_width
    assert geo.origin.y() - 20 >= 0 and geo.origin.y() + 20 <= geo.image_height
