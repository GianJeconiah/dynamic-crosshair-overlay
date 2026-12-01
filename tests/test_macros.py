import pytest
from PySide6.QtTest import QTest

from crosshair_overlay.macros import AimReleaseScroller
from crosshair_overlay.settings import AimScrollSettings


@pytest.fixture
def scroller(qapp):
    sent = []
    title = {"value": "Roblox"}
    s = AimReleaseScroller(scroll=sent.append, window_title=lambda: title["value"])
    s.configure(AimScrollSettings(enabled=True, notches=1, min_hold_ms=100, delay_ms=0,
                                  window_title="Roblox"))
    s.sent, s.title = sent, title
    return s


def hold_and_release(s, hold_ms):
    s.on_right_button(True)
    QTest.qWait(hold_ms)
    s.on_right_button(False)
    QTest.qWait(80)


def test_scrolls_down_after_a_hold(scroller):
    hold_and_release(scroller, 150)
    assert scroller.sent == [-1]


def test_quick_click_is_ignored(scroller):
    hold_and_release(scroller, 10)
    assert scroller.sent == []


def test_several_notches_and_direction(scroller):
    scroller.settings.notches = 3
    scroller.settings.direction = "up"
    hold_and_release(scroller, 150)
    QTest.qWait(80)
    assert scroller.sent == [1, 1, 1]


def test_only_in_the_chosen_window(scroller):
    scroller.title["value"] = "Some browser - Chrome"
    hold_and_release(scroller, 150)
    assert scroller.sent == []
    scroller.title["value"] = "roblox"  # case-insensitive
    hold_and_release(scroller, 150)
    assert scroller.sent == [-1]
    scroller.settings.window_title = ""  # empty = any window
    scroller.title["value"] = "Notepad"
    hold_and_release(scroller, 150)
    assert scroller.sent == [-1, -1]


def test_unknown_window_does_not_block(scroller):
    scroller.title["value"] = None  # platform can't tell
    hold_and_release(scroller, 150)
    assert scroller.sent == [-1]


def test_disabled_and_release_without_press(scroller):
    scroller.on_right_button(False)  # release we never saw the press of
    QTest.qWait(50)
    assert scroller.sent == []
    scroller.settings.enabled = False
    hold_and_release(scroller, 150)
    assert scroller.sent == []


def test_delay_before_scrolling(scroller):
    scroller.settings.delay_ms = 200
    scroller.on_right_button(True)
    QTest.qWait(150)
    scroller.on_right_button(False)
    QTest.qWait(60)
    assert scroller.sent == []
    QTest.qWait(250)
    assert scroller.sent == [-1]
