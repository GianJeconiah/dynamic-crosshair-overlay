"""Application settings and saved presets (stored as JSON)."""

from __future__ import annotations

import json
import os
import sys
import tempfile
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any

from .model import Crosshair
from .presets import default_crosshair

APP_NAME = "DynamicCrosshairOverlay"
SETTINGS_FILE = "settings.json"


@dataclass
class OverlaySettings:
    visible: bool = True
    screen: int = -1  # -1 = primary screen
    offset_x: int = 0
    offset_y: int = 0
    keep_on_top: bool = True  # periodically re-assert top-most (helps with some games)


@dataclass
class DynamicSettings:
    enabled: bool = False
    fire_spread: float = 6.0  # pixels added while the left mouse button is held
    move_spread: float = 4.0  # pixels added while a movement key is held
    expand_speed: float = 60.0  # pixels per second
    recover_speed: float = 40.0  # pixels per second
    movement_keys: str = "w,a,s,d"
    hide_while_aiming: bool = False  # hide while the right mouse button is held


@dataclass
class HotkeySettings:
    enabled: bool = True
    toggle: str = "<ctrl>+<alt>+x"
    next_preset: str = "<ctrl>+<alt>+n"
    prev_preset: str = "<ctrl>+<alt>+b"
    editor: str = "<ctrl>+<alt>+o"

    def bindings(self) -> dict[str, str]:
        return {
            "toggle": self.toggle,
            "next_preset": self.next_preset,
            "prev_preset": self.prev_preset,
            "editor": self.editor,
        }


def _load_dc(cls, data: Any):
    """Build a dataclass from a dict, ignoring unknown keys and bad types."""
    obj = cls()
    if not isinstance(data, dict):
        return obj
    for f in fields(cls):
        if f.name in data:
            default = getattr(obj, f.name)
            try:
                value = type(default)(data[f.name])
            except (TypeError, ValueError):
                continue
            setattr(obj, f.name, value)
    return obj


@dataclass
class AppSettings:
    crosshair: Crosshair = field(default_factory=default_crosshair)
    user_presets: list[Crosshair] = field(default_factory=list)
    overlay: OverlaySettings = field(default_factory=OverlaySettings)
    dynamic: DynamicSettings = field(default_factory=DynamicSettings)
    hotkeys: HotkeySettings = field(default_factory=HotkeySettings)
    start_in_tray: bool = False
    first_close_hint_shown: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": 1,
            "crosshair": self.crosshair.to_dict(),
            "user_presets": [p.to_dict() for p in self.user_presets],
            "overlay": asdict(self.overlay),
            "dynamic": asdict(self.dynamic),
            "hotkeys": asdict(self.hotkeys),
            "start_in_tray": self.start_in_tray,
            "first_close_hint_shown": self.first_close_hint_shown,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "AppSettings":
        s = cls()
        if not isinstance(d, dict):
            return s
        if isinstance(d.get("crosshair"), dict):
            s.crosshair = Crosshair.from_dict(d["crosshair"])
        s.user_presets = [
            Crosshair.from_dict(p) for p in d.get("user_presets", []) if isinstance(p, dict)
        ]
        s.overlay = _load_dc(OverlaySettings, d.get("overlay"))
        s.dynamic = _load_dc(DynamicSettings, d.get("dynamic"))
        s.hotkeys = _load_dc(HotkeySettings, d.get("hotkeys"))
        s.start_in_tray = bool(d.get("start_in_tray", False))
        s.first_close_hint_shown = bool(d.get("first_close_hint_shown", False))
        return s


def default_config_dir() -> Path:
    """Per-user config folder. A ``portable`` file next to the app keeps
    settings beside the executable instead."""
    exe_dir = Path(sys.executable if getattr(sys, "frozen", False) else sys.argv[0]).resolve().parent
    if (exe_dir / "portable").exists() or (exe_dir / "portable.txt").exists():
        return exe_dir
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / APP_NAME


class SettingsStore:
    def __init__(self, config_dir: Path | None = None):
        self.dir = Path(config_dir) if config_dir else default_config_dir()
        self.path = self.dir / SETTINGS_FILE

    def load(self) -> AppSettings:
        try:
            with open(self.path, encoding="utf-8") as fh:
                return AppSettings.from_dict(json.load(fh))
        except FileNotFoundError:
            return AppSettings()
        except (OSError, ValueError):
            # Corrupt file: keep a copy so the user does not lose it silently.
            try:
                self.path.replace(self.path.with_suffix(".broken.json"))
            except OSError:
                pass
            return AppSettings()

    def save(self, settings: AppSettings) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        data = json.dumps(settings.to_dict(), indent=2)
        # Write atomically so a crash mid-save cannot corrupt the file.
        fd, tmp = tempfile.mkstemp(dir=self.dir, prefix=".settings-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(data)
            os.replace(tmp, self.path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
