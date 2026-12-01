"""Smoke tests that drive the real editor window offscreen."""

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest

from crosshair_overlay import widgets
from crosshair_overlay.model import LAYER_TYPES, Crosshair
from crosshair_overlay.settings import SettingsStore


@pytest.fixture
def ctl(qapp, tmp_path, monkeypatch):
    from crosshair_overlay.app import Controller

    monkeypatch.setattr(widgets.PixelEditorDialog, "exec", lambda self: 0)
    monkeypatch.setattr("crosshair_overlay.editor.QFileDialog.getOpenFileName",
                        lambda *a, **k: ("", ""))
    store = SettingsStore(tmp_path)
    c = Controller(store, store.load(), enable_hooks=False)
    c.show_editor()
    yield c
    c.hooks.stop()
    c.editor.hide()
    c.overlay.hide()


def test_add_every_layer_type(ctl):
    ed = ctl.editor
    start = len(ctl.settings.crosshair.layers)
    for type_id in LAYER_TYPES:
        ed._add_layer(type_id)
    assert len(ctl.settings.crosshair.layers) == start + len(LAYER_TYPES)
    assert ed.layer_list.count() == len(ctl.settings.crosshair.layers)
    ed._move_layer(-1)
    ed._duplicate_layer()
    ed._delete_layer()
    assert ed._dirty


def test_form_edits_update_crosshair_and_overlay(ctl):
    ed = ctl.editor
    ctl.load_preset("Classic Green")
    layer = ctl.settings.crosshair.layers[0]
    w = ed.layer_form._widgets["gap"]
    w.setValue(10)
    w.valueChanged.emit(10.0)
    assert layer["gap"] == 10
    assert ctl.overlay.geometry_info is not None
    ed.layer_form._widgets["top"].setChecked(False)
    assert layer["top"] is False


def test_presets_save_cycle_delete(ctl, tmp_path):
    ctl.load_preset("Classic Green")
    xh = ctl.settings.crosshair.copy()
    xh.name = "My Cross"
    ctl.save_user_preset(xh)
    assert ctl.has_user_preset("My Cross")
    ctl.save_now()
    assert "My Cross" in (tmp_path / "settings.json").read_text()
    ctl.load_preset("My Cross")
    ctl.cycle_preset(+1)
    assert ctl.settings.crosshair.name != "My Cross"
    ctl.delete_user_preset("My Cross")
    assert not ctl.has_user_preset("My Cross")


def test_visibility_toggle(ctl):
    ctl.set_visible(False)
    assert not ctl.overlay.isVisible()
    assert not ctl.editor.show_btn.isChecked()
    ctl.toggle_visible()
    assert ctl.overlay.isVisible()


def test_share_code_import_replaces_crosshair(ctl):
    xh = Crosshair.from_share_code(ctl.settings.crosshair.to_share_code())
    xh.name = "Shared"
    ctl.editor._dirty = False
    ctl.editor._replace_crosshair(xh)
    assert ctl.settings.crosshair.name == "Shared"
    assert ctl.editor.name_edit.text() == "Shared"


def test_spread_animates(ctl):
    d = ctl.settings.dynamic
    d.enabled = True
    d.fire_spread = 6
    d.expand_speed = 2000
    d.recover_speed = 2000
    ctl.dynamic_settings_changed()
    ctl.spread.set_firing(True)
    QTest.qWait(120)
    assert ctl.spread.spread == pytest.approx(6)
    ctl.spread.set_firing(False)
    QTest.qWait(120)
    assert ctl.spread.spread == pytest.approx(0)


def test_pixel_canvas_symmetry(qapp):
    assert widgets.symmetric_cells(0, 1, 5, ("x", "y")) == {(0, 1), (4, 1), (0, 3), (4, 3)}
    assert widgets.symmetric_cells(0, 1, 5, ("x", "y", "d")) >= {(1, 0), (3, 4)}
    assert widgets.symmetric_cells(2, 2, 5, ("x", "y", "d")) == {(2, 2)}


def test_hotkey_capture(qapp):
    ev = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_X,
                   Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)
    assert widgets.key_event_to_hotkey(ev) == "<ctrl>+<alt>+x"
    ev = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_F8, Qt.KeyboardModifier.NoModifier)
    assert widgets.key_event_to_hotkey(ev) == "<f8>"
    ev = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Control, Qt.KeyboardModifier.ControlModifier)
    assert widgets.key_event_to_hotkey(ev) is None
    assert widgets.pretty_hotkey("<ctrl>+<alt>+x") == "Ctrl + Alt + X"


def test_camera_mode_moves_overlay(ctl):
    base = ctl.overlay.geometry_info
    cam = ctl.settings.camera
    cam.enabled = True
    cam.right_x, cam.right_y = -45, 25
    ctl.camera_settings_changed()
    ctl.set_camera_mode("third_right")
    moved = ctl.overlay.geometry_info
    # The crosshair centre (window position + origin) moved by exactly the offset.
    dx = (moved.window.x() * moved.dpr + moved.origin.x()) - (base.window.x() * base.dpr + base.origin.x())
    dy = (moved.window.y() * moved.dpr + moved.origin.y()) - (base.window.y() * base.dpr + base.origin.y())
    assert (dx, dy) == (-45, 25)
    ctl.set_camera_mode("third_left")
    assert ctl.camera.offset() == (45, 25)
    assert ctl.editor.cam_mode_buttons["third_left"].isChecked()
    ctl.set_camera_mode("first")
    assert ctl.overlay.geometry_info == base


def test_nudge_hotkeys_calibrate_and_update_editor(ctl):
    cam = ctl.settings.camera
    cam.enabled = True
    cam.right_x, cam.right_y = -45, 25
    ctl.camera_settings_changed()
    ctl.set_camera_mode("third_right")
    ctl._on_hotkey("nudge_left")
    ctl._on_hotkey("nudge_down")
    assert (cam.right_x, cam.right_y) == (-46, 26)
    assert ctl.editor.cam_right_x.value() == -46
    ctl.set_camera_mode("first")  # in first person the whole overlay moves
    ctl._on_hotkey("nudge_right")
    assert ctl.settings.overlay.offset_x == 1
    assert ctl.editor.off_x.value() == 1
    ctl._on_hotkey("camera_cycle")
    assert ctl.camera.mode == "third_right"


def test_camera_tab_edits_settings(ctl):
    ed = ctl.editor
    ed.cam_enabled.setChecked(True)
    ed.cam_right_x.setValue(-60)
    assert ctl.settings.camera.enabled and ctl.settings.camera.right_x == -60
    assert ed.cam_left_x.value() == 60 and not ed.cam_left_x.isEnabled()
    ed.cam_mirror.setChecked(False)
    assert ed.cam_left_x.isEnabled()
    ed.cam_left_x.setValue(70)
    assert ctl.camera.offset_for("third_left") == (70, 25)


def test_aim_scroll_toggle_hotkey_and_editor(ctl):
    ed = ctl.editor
    assert not ctl.settings.aim_scroll.enabled
    ctl._on_hotkey("aim_scroll_toggle")
    assert ctl.settings.aim_scroll.enabled
    assert ed.as_enabled.isChecked() and ed.as_notches.isEnabled()
    ed.as_notches.setValue(3)
    ed.as_direction.setCurrentIndex(ed.as_direction.findData("up"))
    assert ctl.settings.aim_scroll.notches == 3
    assert ctl.settings.aim_scroll.direction == "up"
    assert ctl.aim_scroll.settings is ctl.settings.aim_scroll
    ed.as_enabled.setChecked(False)
    assert not ctl.settings.aim_scroll.enabled
