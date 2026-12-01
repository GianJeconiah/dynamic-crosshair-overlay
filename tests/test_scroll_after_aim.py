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
    assert sent == [] and logs[-1].startswith("PAUSED")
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


def test_old_settings_file_gets_new_settings_appended(tmp_path):
    path = tmp_path / "scroll_after_aim.ini"
    path.write_text("[settings]\nnotches = 6\nwindow_title = Roblox\n", encoding="utf-8")
    cfg, note = saa.load_config(path)
    text = path.read_text(encoding="utf-8")
    assert "block_shift_while_aiming = yes" in text and "Added new settings" in note
    assert text.count("notches =") == 1  # the user's own value is kept, not duplicated
    assert cfg.block_shift and cfg.resume_shift and cfg.notches == 6
    path.write_text(text.replace("block_shift_while_aiming = yes", "block_shift_while_aiming = no"),
                    encoding="utf-8")
    cfg, note = saa.load_config(path)
    assert cfg.block_shift is False and "Added" not in note


# ---------------------------------------------------------------- Shift blocking


class Suppressed(Exception):
    """Stands in for pynput's SuppressException."""


class Ev:
    def __init__(self, vk=0, flags=0):
        self.vkCode, self.flags = vk, flags


def raise_suppressed():
    raise Suppressed()


class Rig:
    """Win32Filters + gate + runner wired to recorders instead of Windows."""

    def __init__(self, sleep=lambda s: None, **cfg):
        self.cfg = saa.Config(**cfg)
        self.enabled = True
        self.window = True
        self.sent = []
        self.gate = saa.ShiftGate(self.cfg, enabled=lambda: self.enabled,
                                  window_ok=lambda: self.window)
        self.runner = saa.ActionRunner(
            self.gate, press_key=lambda side, down: self.sent.append(("shift", side, down)),
            press_right=lambda: self.sent.append(("right", True)), sleep=sleep)
        self.f = saa.Win32Filters(self.gate, self.runner)
        self.f.suppress_mouse = raise_suppressed
        self.f.suppress_key = raise_suppressed

    def _feed(self, fn, msg, ev):
        try:
            fn(msg, ev)
        except Suppressed:
            return "blocked"
        return "passed"

    def shift(self, down, side="left", injected=False):
        vk = saa.VK_RSHIFT if side == "right" else saa.VK_LSHIFT
        msg = saa.WM_KEYDOWN if down else saa.WM_KEYUP
        flags = saa.LLKHF_INJECTED if injected else 0
        return self._feed(self.f.key, msg, Ev(vk, flags))

    def right(self, down, injected=False):
        msg = saa.WM_RBUTTONDOWN if down else saa.WM_RBUTTONUP
        flags = saa.LLMHF_INJECTED if injected else 0
        return self._feed(self.f.mouse, msg, Ev(flags=flags))

    def settle(self):
        self.runner.wait_idle()


def test_sprinting_then_aiming():
    r = Rig()
    assert r.shift(True) == "passed"          # sprinting
    assert r.right(True) == "blocked"         # held back until Shift is let go
    r.settle()
    assert r.sent == [("shift", "left", False), ("right", True)]
    assert r.shift(True) == "blocked"         # Shift auto-repeat while aiming
    assert r.right(False) == "passed"         # stop aiming
    r.settle()
    assert r.sent[-1] == ("shift", "left", True)  # still holding Shift: sprint again
    assert r.shift(False) == "passed"


def test_shift_pressed_while_aiming_is_ignored():
    r = Rig()
    assert r.right(True) == "passed"          # not sprinting: right-click goes straight through
    assert r.shift(True) == "blocked"
    assert r.shift(False) == "passed"         # releases are never blocked
    assert r.right(False) == "passed"
    r.settle()
    assert r.sent == []                       # Shift not held any more: nothing to resume
    assert r.shift(True) == "passed"          # not aiming: Shift works normally


def test_no_resume_when_turned_off():
    r = Rig(resume_shift=False)
    r.shift(True)
    r.right(True)
    r.right(False)
    r.settle()
    assert ("shift", "left", True) not in r.sent


def test_right_released_before_the_delayed_press_went_out():
    import threading

    gate_open = threading.Event()
    r = Rig(sleep=lambda s: gate_open.wait(2))  # the lead time lasts until we say so
    r.shift(True)
    assert r.right(True) == "blocked"
    assert r.right(False) == "blocked"        # game never saw the press, so hide the release
    gate_open.set()
    r.settle()
    assert ("right", True) not in r.sent       # and the delayed press is cancelled
    assert r.sent[0] == ("shift", "left", False)


def test_injected_events_pass_untouched():
    r = Rig()
    r.shift(True)
    r.right(True)
    r.settle()
    # Our own re-sent right press and any injected Shift must not be blocked or counted.
    assert r.right(True, injected=True) == "passed"
    assert r.shift(True, injected=True) == "passed"
    assert r.gate.aiming


def test_both_shift_keys():
    r = Rig()
    r.shift(True, "left")
    r.shift(True, "right")
    r.right(True)
    r.settle()
    assert ("shift", "left", False) in r.sent and ("shift", "right", False) in r.sent


@pytest.mark.parametrize("setup", ["block_off", "paused", "other_window"])
def test_does_nothing_when_off(setup):
    r = Rig(block_shift=(setup != "block_off"))
    if setup == "paused":
        r.enabled = False
    if setup == "other_window":
        r.window = False
    r.shift(True)
    assert r.right(True) == "passed"
    assert r.shift(True) == "passed"
    assert r.right(False) == "passed"
    r.settle()
    assert r.sent == []


def test_filters_never_raise_on_errors():
    r = Rig()

    def broken(*a):
        raise RuntimeError("bug")

    r.gate.on_right = broken
    r.gate.on_shift = broken
    assert r.right(True) == "passed"
    assert r.shift(True) == "passed"
    assert r.f.key(saa.WM_KEYDOWN, Ev(0x41)) is None  # other keys are ignored
