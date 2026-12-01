import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest

from crosshair_overlay.camera import CameraModeController, normalize_trigger, pretty_trigger
from crosshair_overlay.dynamic import InputHooks
from crosshair_overlay.settings import AppSettings, CameraSettings, SettingsStore


@pytest.fixture
def cam(qapp):
    c = CameraModeController()
    c.configure(CameraSettings(enabled=True, right_x=-45, right_y=25,
                               key_toggle_view="v", key_swap_shoulder="<caps_lock>",
                               key_first="wheel_up", key_third="wheel_down"),
                reset_mode=True)
    return c


def test_offsets_per_mode(cam):
    assert cam.mode == "third_right"
    assert cam.offset() == (-45, 25)
    cam.set_mode("third_left")
    assert cam.offset() == (45, 25)  # mirrored
    cam.settings.mirror_left = False
    cam.settings.left_x, cam.settings.left_y = 60, 10
    assert cam.offset_for("third_left") == (60, 10)
    cam.set_mode("first")
    assert cam.offset() == (0, 0)


def test_disabled_means_centre(cam):
    cam.settings.enabled = False
    assert cam.offset_for("third_right") == (0, 0)
    cam.on_trigger("v")
    assert cam.mode == "third_right"  # triggers ignored while off


def test_toggle_remembers_shoulder(cam):
    cam.on_trigger("caps_lock")  # swap -> left
    assert cam.mode == "third_left"
    cam.on_trigger("V")  # to first person
    assert cam.mode == "first"
    cam.on_trigger("v")  # back to the same shoulder
    assert cam.mode == "third_left"
    cam.on_trigger("v")
    cam.on_trigger("<Caps_Lock>")  # swapping while in first person is remembered
    assert cam.mode == "first"
    cam.on_trigger("wheel_down")
    assert cam.mode == "third_right"
    cam.on_trigger("wheel_up")
    assert cam.mode == "first"


def test_aiming_forces_first_person(cam):
    cam.set_aiming(True)
    assert cam.effective_mode == "third_right"  # option off
    cam.settings.aim_first_person = True
    cam.set_aiming(True)
    assert cam.effective_mode == "first" and cam.offset() == (0, 0)
    cam.set_aiming(False)
    assert cam.offset() == (-45, 25)


def test_nudge_calibrates_current_mode(cam):
    assert cam.nudge(-2, 1)
    assert (cam.settings.right_x, cam.settings.right_y) == (-47, 26)
    cam.set_mode("third_left")  # mirrored: moving right on screen = less negative right_x
    assert cam.nudge(3, 0)
    assert cam.offset() == (50, 26)
    assert cam.settings.right_x == -50
    cam.set_mode("first")
    assert not cam.nudge(1, 0)  # nothing to calibrate in first person


def test_signals_only_on_change(cam):
    seen = []
    cam.offset_changed.connect(lambda x, y: seen.append((x, y)))
    cam.set_mode("third_right")
    assert seen == []
    cam.set_mode("third_left")
    assert seen == [(45, 25)]


def test_mode_is_remembered(cam):
    cam.set_mode("third_left")
    assert cam.settings.start_mode == "third_left"
    again = CameraModeController()
    again.configure(cam.settings, reset_mode=True)
    assert again.mode == "third_left"


def test_trigger_names():
    assert normalize_trigger("<Caps_Lock>") == "caps_lock"
    assert normalize_trigger("shift_r") == "shift"
    assert normalize_trigger("V") == "v"
    assert normalize_trigger("") == ""
    assert pretty_trigger("wheel_up") == "Mouse wheel up"
    assert pretty_trigger("q") == "Q"


def test_triggers_fire_once_per_press(qapp):
    hooks = InputHooks()
    hooks._triggers = {"v", "wheel_up"}
    got = []
    hooks.game_input.connect(got.append)
    hooks._trigger_down("v")
    hooks._trigger_down("v")  # key auto-repeat while held
    assert got == ["v"]
    hooks._held_triggers.discard("v")  # released
    hooks._trigger_down("v")
    hooks._trigger_down("x")  # not bound
    assert got == ["v", "v"]
    for _ in range(5):  # one flick of the wheel = several notches
        hooks._on_scroll(0, 0, 0, 1)
    assert got.count("wheel_up") == 1


def test_camera_settings_persist(tmp_path):
    store = SettingsStore(tmp_path)
    s = AppSettings()
    s.camera.enabled = True
    s.camera.right_x = -30
    s.camera.key_swap_shoulder = "mouse_x1"
    s.hotkeys.nudge_left = "<f6>"
    store.save(s)
    loaded = store.load()
    assert loaded.camera == s.camera
    assert loaded.hotkeys.nudge_left == "<f6>"


def test_game_key_capture(qapp):
    from crosshair_overlay.widgets import GameKeyEdit, key_event_to_game_key

    def ev(key):
        return QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier)

    assert key_event_to_game_key(ev(Qt.Key.Key_V)) == "v"
    assert key_event_to_game_key(ev(Qt.Key.Key_CapsLock)) == "caps_lock"
    assert key_event_to_game_key(ev(Qt.Key.Key_F5)) == "f5"
    assert key_event_to_game_key(ev(Qt.Key.Key_Shift)) == "shift"

    edit = GameKeyEdit()
    got = []
    edit.keyChanged.connect(got.append)
    edit.setChecked(True)
    QTest.keyClick(edit, Qt.Key.Key_Q)
    assert edit.key() == "q" and not edit.isChecked()
    edit.setChecked(True)
    QTest.mouseClick(edit, Qt.MouseButton.MiddleButton)
    assert edit.key() == "mouse_middle"
    assert got == ["q", "mouse_middle"]
