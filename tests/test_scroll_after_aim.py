"""Tests for the standalone scroll_after_aim.py tool (no Qt needed)."""

import pytest

import scroll_after_aim as saa


def make(**cfg):
    sent, logs, title = [], [], {"value": "Roblox"}
    cfg = {"notches": 1, **cfg}  # most tests use a single notch to keep things short
    app = saa.ScrollAfterAim(saa.Config(**cfg), scroll=sent.append,
                             window_title=lambda: title["value"], log=logs.append,
                             sleep=lambda s: None)
    return app, sent, logs, title


def click(app, hold_ms, start=100.0):
    app.on_right_button(True, now=start)
    t = app.on_right_button(False, now=start + hold_ms / 1000.0)
    if t is not None:
        t.join(2)
    return t


def test_scrolls_down_six_times_by_default():
    assert saa.Config().notches == 6
    app, sent, logs, _ = make(notches=saa.Config().notches)
    click(app, 400)
    assert sent == [-1] * 6
    assert logs and "scrolled down 6x" in logs[-1]


def test_quick_click_ignored():
    app, sent, _, _ = make(min_hold_ms=150)
    assert click(app, 100) is None
    assert sent == []


def test_notches_and_direction():
    app, sent, _, _ = make(notches=3, direction="up")
    click(app, 400)
    assert sent == [1, 1, 1]


def test_window_filter():
    app, sent, _, title = make()
    title["value"] = "YouTube - Google Chrome"
    click(app, 400)
    assert sent == []
    title["value"] = "ROBLOX"
    click(app, 400)
    assert sent == [-1]
    title["value"] = None  # platform cannot tell -> allowed
    click(app, 400)
    assert sent == [-1, -1]


def test_empty_window_filter_means_any_window():
    app, sent, _, title = make(window_title="")
    title["value"] = "Notepad"
    click(app, 400)
    assert sent == [-1]


def test_pause_toggle():
    app, sent, logs, _ = make()
    app.toggle()
    click(app, 400)
    assert sent == [] and logs[-1] == "Scrolling PAUSED"
    app.toggle()
    click(app, 400)
    assert sent == [-1]


def test_release_without_press_does_nothing():
    app, sent, _, _ = make()
    assert app.on_right_button(False, now=5.0) is None
    assert sent == []


def test_new_press_cancels_remaining_notches():
    sent = []
    holder = {}

    def sleep(_s):
        # Simulate right-click being pressed again while scrolling is under way.
        if len(sent) == 1 and "pressed" not in holder:
            holder["pressed"] = True
            holder["app"].on_right_button(True, now=200.0)

    app = saa.ScrollAfterAim(saa.Config(notches=5, delay_ms=0), scroll=sent.append,
                             window_title=lambda: "Roblox", log=lambda m: None, sleep=sleep)
    holder["app"] = app
    click(app, 400)
    assert sent == [-1]


def test_config_file_created_and_read(tmp_path):
    path = tmp_path / "scroll_after_aim.ini"
    cfg, note = saa.load_config(path)
    assert path.exists() and "Created" in note
    assert cfg == saa.Config()
    path.write_text(path.read_text().replace("notches = 6", "notches = 3")
                    .replace("direction = down", "direction = up")
                    .replace("window_title = Roblox", "window_title ="), encoding="utf-8")
    cfg, _ = saa.load_config(path)
    assert (cfg.notches, cfg.direction, cfg.window_title) == (3, "up", "")


@pytest.mark.parametrize("text,expected", [
    ("[settings]\nnotches = abc\n", 6),     # garbage -> default
    ("[settings]\nnotches = 99\n", 30),     # clamped
    ("no section at all", 6),
])
def test_bad_config_values(tmp_path, text, expected):
    path = tmp_path / "s.ini"
    path.write_text(text, encoding="utf-8")
    cfg, _ = saa.load_config(path)
    assert cfg.notches == expected
