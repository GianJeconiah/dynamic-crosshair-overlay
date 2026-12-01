"""Runs the Shift blocking on real Windows low-level hooks (Windows CI only).

Input is sent with SendInput and tagged, and a test filter treats tagged
events as "physical" (real people's input). The program's own re-sent
events are untagged, exactly as in real use. The result is read back with
GetAsyncKeyState, which only changes for input that was not blocked by a
hook, i.e. what a game would see.
"""

import sys
import time

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="needs Windows hooks")

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    import scroll_after_aim as saa

    MAGIC = 0x5A17
    VK_RBUTTON, VK_LSHIFT = 0x02, 0xA0
    ULONG_PTR = ctypes.c_size_t

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                    ("dwExtraInfo", ULONG_PTR)]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD),
                    ("wParamH", wintypes.WORD)]

    class _INPUTUNION(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
    user32.SendInput.restype = wintypes.UINT
    user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    user32.GetAsyncKeyState.restype = ctypes.c_short
    user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
    user32.MapVirtualKeyW.restype = wintypes.UINT

    def _send(inp) -> None:
        sent = user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
        if sent != 1:
            pytest.skip(f"SendInput is not allowed here (error {ctypes.get_last_error()})")

    def send_shift(down: bool) -> None:
        ki = KEYBDINPUT(wVk=VK_LSHIFT, wScan=user32.MapVirtualKeyW(VK_LSHIFT, 0),
                        dwFlags=0 if down else 0x0002, time=0, dwExtraInfo=MAGIC)
        _send(INPUT(type=1, u=_INPUTUNION(ki=ki)))

    def send_right(down: bool) -> None:
        mi = MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=0x0008 if down else 0x0010,
                        time=0, dwExtraInfo=MAGIC)
        _send(INPUT(type=0, u=_INPUTUNION(mi=mi)))

    def is_down(vk: int) -> bool:
        return bool(user32.GetAsyncKeyState(vk) & 0x8000)

    class TaggedFilters(saa.Win32Filters):
        @staticmethod
        def is_physical_mouse(data) -> bool:
            return (getattr(data, "dwExtraInfo", 0) or 0) == MAGIC

        @staticmethod
        def is_physical_key(data) -> bool:
            return (getattr(data, "dwExtraInfo", 0) or 0) == MAGIC


def wait_until(cond, timeout=1.5) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.01)
    return cond()


def stays(cond, duration=0.15) -> bool:
    end = time.monotonic() + duration
    while time.monotonic() < end:
        if not cond():
            return False
        time.sleep(0.01)
    return True


@pytest.fixture
def hooks():
    cfg = saa.Config(notches=0, window_title="", toggle_hotkey="", shift_lead_ms=30)
    app = saa.ScrollAfterAim(cfg, scroll=lambda dy: None)
    mouse_listener, kb_listener, filters, _ = saa.start_listeners(
        cfg, app, filters_cls=TaggedFilters)
    assert filters is not None and kb_listener is not None
    yield app
    for fn in (lambda: send_right(False), lambda: send_shift(False)):
        try:
            fn()
        except BaseException:  # noqa: BLE001 - best-effort cleanup
            pass
    mouse_listener.stop()
    kb_listener.stop()


def test_sprinting_then_aiming(hooks):
    send_shift(True)
    if not wait_until(lambda: is_down(VK_LSHIFT)):
        pytest.skip("this machine does not deliver synthetic input")
    send_right(True)
    # Shift is let go, then the right press reaches the system.
    assert wait_until(lambda: is_down(VK_RBUTTON) and not is_down(VK_LSHIFT))
    send_shift(True)  # Shift auto-repeat while aiming
    assert stays(lambda: not is_down(VK_LSHIFT))
    send_right(False)
    # Still holding Shift after aiming: it is pressed again.
    assert wait_until(lambda: not is_down(VK_RBUTTON) and is_down(VK_LSHIFT))
    send_shift(False)
    assert wait_until(lambda: not is_down(VK_LSHIFT))


def test_shift_pressed_while_aiming(hooks):
    send_right(True)
    if not wait_until(lambda: is_down(VK_RBUTTON)):
        pytest.skip("this machine does not deliver synthetic input")
    send_shift(True)
    assert stays(lambda: not is_down(VK_LSHIFT))  # blocked
    send_shift(False)
    send_right(False)
    assert wait_until(lambda: not is_down(VK_RBUTTON))
    assert stays(lambda: not is_down(VK_LSHIFT))  # nothing to resume
    send_shift(True)  # not aiming any more: Shift works normally
    assert wait_until(lambda: is_down(VK_LSHIFT))
    send_shift(False)
